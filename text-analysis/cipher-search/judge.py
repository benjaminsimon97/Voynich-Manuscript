"""The lucky-hit filter. Nothing here should be loosened during a search.

Every reader is tried on three kinds of text with exactly the same effort:

  the manuscript
  fakes      Voynich-like text made up by chance, with no message
  a plant    a real message by an author the model has never seen, hidden so that its signs
             have the same number and frequencies as the manuscript's signs under this reader

"progress" says where the manuscript falls between them on pages the key was not learned from:
0 = no better than the fakes, 1 = as good as a genuine hidden message. If the plant itself
cannot be told from the fakes, the reader is "blind" and a failure on it means nothing.
"""
import random
from functools import lru_cache

import numpy as np

import readers
import texts
from engine import Coded, Model, channel_bits, solve, stream_bits

# ---------- limits fixed in advance ----------
PROGRESS = 0.5                  # on the check half, and again on the sealed pages
MIX_EXTRA = 0.1                 # a mixture of languages has more ways to be lucky
AGREE = 0.6                     # share of the plant's agreement between two separately found keys
ORDER = 0.4                     # share of the plant's loss when words (or signs) are put in random order
LEAD = 0.05                     # share of decoded letters in known words, above each language's own chance level,
                                # by which the language must beat every other language and the luckiest fake
SIGHT = 0.15                    # bits per sign by which the plant must beat the fakes, or the reader is blind
COVER = 0.6                     # least share of the writing that the reader must account for


@lru_cache(32)
def vocabulary(language):
    """Words of four letters or more that occur at least twice in the language's model texts."""
    from collections import Counter
    counts = Counter(texts.language_words(language))
    return frozenset(w for w, c in counts.items() if c >= 2 and 4 <= len(w) <= 14)


def cover(read, words, key, language):
    """Share of the decoded letters that fall inside known words of 4+ letters, in order, never rearranged.

    Spaces in the decoded text are ignored, so a key does not need to find the word breaks.
    """
    letters = texts.alphabet(language)
    text = "".join(letters[key[u]] for u in read.stream(None, words=words) if 0 <= key[u] < len(letters))
    vocab, best = vocabulary(language), [0] * (len(text) + 1)
    for i in range(1, len(text) + 1):
        b = best[i - 1]
        for n in range(4, min(14, i) + 1):
            if best[i - n] + n > b and text[i - n:i] in vocab:
                b = best[i - n] + n
        best[i] = b
    return best[-1] / max(1, len(text))


@lru_cache(64)
def model(language, spaces, backward=False):
    words = texts.language_words(language)
    return Model([w[::-1] for w in words] if backward else words, texts.alphabet(language), spaces)


@lru_cache(24)
def manuscript(source):
    """'voynich', a test text from controls.py, or 'fake N of <source>'."""
    if source == "voynich":
        return texts.voynich()
    if source.startswith("fake "):
        number, _, base = source[5:].partition(" of ")
        return texts.fake(manuscript(base), int(number))
    import controls
    return controls.make(source)


@lru_cache(64)
def reading(source, key, lock=False):
    return readers.Reading(manuscript(source), dict(key), lock)


# ---------- the planted message ----------
class Plant:
    """A real message in the test author's words, written with this reader's own signs."""

    def __init__(self, real, language, reader, seed):
        rng = random.Random(seed)
        alphabet = texts.alphabet(language)
        words = texts.language_words(language, test=True)
        if reader["spaces"] == "free":                   # the space is written with signs of its own
            alphabet, words = alphabet + " ", [w + " " for w in words]
        index = {c: i for i, c in enumerate(alphabet)}
        counts = np.bincount([x for k in "ab" for s in real.words[k] for x in s], minlength=len(real.signs)).astype(float)
        share = np.zeros(len(alphabet))
        for w in words:
            for c in w:
                share[index[c]] += 1
        share /= share.sum()
        key = np.full(real.size, -1, dtype=np.int64)
        signs = list(range(len(real.signs)))
        weight = counts / counts.sum()
        if reader["nulls"]:                              # about a tenth of the writing means nothing
            rng.shuffle(signs)
            spent = 0.0
            for u in list(signs):
                if spent + weight[u] <= 0.1:
                    spent += weight[u]
                    signs.remove(u)
            share *= 1 - spent
        # give signs to letters so that each letter's signs together are about as common as the letter
        left = share.copy()
        for u in sorted(signs, key=lambda u: -weight[u]):
            x = int(np.argmax(left + np.array([rng.random() * 1e-3 for _ in left])))
            key[u] = x
            left[x] -= weight[u]
        if real.space >= 0:
            key[real.space] = len(alphabet)
        self.key = key
        options = [[u for u in signs if key[u] == x] for x in range(len(alphabet))]
        nulls = [u for u in range(len(real.signs)) if key[u] < 0]
        null_rate = sum(weight[u] for u in nulls)
        self.words, at = {}, rng.randrange(len(words))
        for k in real.words:
            goal, out, n = sum(map(len, real.words[k])), [], 0
            while n < goal:
                s = []
                for c in words[at % len(words)]:
                    while nulls and rng.random() < null_rate:
                        s.append(rng.choices(nulls, [weight[u] for u in nulls])[0])
                    pick = options[index[c]]
                    if pick:                             # a letter too rare to own a sign is dropped
                        s.append(rng.choices(pick, [weight[u] for u in pick])[0])
                at += 1
                n += len(s)
                out.append(s)
            self.words[k] = out
        self.signs, self.size, self.space, self.coverage = real.signs, real.size, real.space, 1.0

    stream = readers.Reading.stream


# ---------- measuring ----------
def rate(read, words, key, base, m):
    """Bits per sign saved on unseen text by believing the key, against knowing sign frequencies only.

    base holds the sign counts of the half the key was learned from.
    """
    text = np.asarray(read.stream(None, words=words), dtype=np.int32)
    counts = np.bincount(text, minlength=read.size).astype(float)
    p = (base + 0.5) / (base + 0.5).sum()
    plain = -(counts * np.log2(p)).sum()
    return float((plain - stream_bits(text, key, m.cost, m.k) - _held_channel(key, counts, base + 0.5, m.k)) / len(text))


def _held_channel(key, counts, base, k):
    letter = np.bincount(np.where(key < 0, k, key), weights=base, minlength=k + 1)
    bits = counts * np.log2(letter[np.where(key < 0, k, key)] / base)
    out, nulls, n = bits.sum(), counts[key < 0].sum(), counts.sum()
    if letter[k] > 0:
        q = letter[k] / letter.sum()
        out -= nulls * np.log2(q) + (n - nulls) * np.log2(1 - q)
    return out


def learn(read, half, m, reader, steps, seed, restarts, limit):
    coded = Coded(read.stream(half, limit), read.size)
    key, _ = solve(coded, m, read.space, reader["spaces"] == "free", reader["nulls"], steps, seed, restarts)
    return key, coded.counts


def steps_for(read, effort):
    return int(np.clip(effort * read.size, 15_000 * effort / 500, 400_000))


def screen(reader, language, source="voynich", fakes=(1, 2), seed=0):
    """Quick look: learn on half a, check on half b. Returns a dict with the progress."""
    tag = tuple(sorted(reader.items()))
    real = reading(source, tag)
    out = {"signs": len(real.signs), "coverage": round(real.coverage, 3)}
    if real.coverage < COVER or min(len(real.stream(k)) for k in "ab") < 1500 or len(real.signs) < 12:
        return {**out, "verdict": "unusable"}
    m = model(language, reader["spaces"] != "ignored")

    plant = Plant(real, language, reader, seed + 99)
    for effort, restarts, limit in ((500, 2, 16_000), (2000, 4, None)):      # try harder if the plant is not found
        def gain(read, s):
            key, base = learn(read, "a", m, reader, steps_for(read, effort), s, restarts, limit)
            return rate(read, read.words["b"], key, base, m)
        chance = [gain(reading(f"fake {f} of {source}", tag), seed + f) for f in fakes]
        top, floor = gain(plant, seed + 50), float(np.mean(chance))
        if top - floor >= SIGHT:
            break
    mine = gain(real, seed)
    out.update(gain=round(mine, 3), fake=round(floor, 3), fake_best=round(max(chance), 3), plant=round(top, 3))
    if top - floor < SIGHT:
        return {**out, "verdict": "blind"}
    return {**out, "progress": round((mine - floor) / (top - floor), 3), "verdict": "seen"}


def rivals(language):
    """Models a false key should fit about as well as the right one, and a true key should not."""
    plain = language.partition("/")[0].split("+")
    single = [x for x in texts.SINGLE if x not in plain]
    if set(plain) & {"hebrew", "aramaic"}:                 # these two share words, so neither is a fair rival
        single = [x for x in single if x not in ("hebrew", "aramaic")]
    if set(plain) & {"italian", "latin", "judeo-italian"}:
        single = [x for x in single if x not in ("italian", "latin", "judeo-italian")]
    return [(language, True)] + [(x, False) for x in single]


def examine(reader, language, source="voynich", seed=0, fakes=6):
    """The full filter. Every line of the verdict must pass before the sealed pages are opened."""
    tag = tuple(sorted(reader.items()))
    spaces = reader["spaces"] != "ignored"
    real, m = reading(source, tag, True), model(language, spaces)
    plant = Plant(real, language, reader, seed + 199)
    restarts = 4 if real.size < 200 else 6                 # many signs: more runs miss the best key
    effort = dict(restarts=restarts, limit=30_000)

    def study(read, s):
        steps = steps_for(read, 1500)
        ka, ca = learn(read, "a", m, reader, steps, s, **effort)
        kb, cb = learn(read, "b", m, reader, steps, s + 1, **effort)
        both = ca + cb
        both[read.space if read.space >= 0 else slice(0, 0)] = 0
        return {"ka": ka, "ca": ca, "kb": kb, "cb": cb,
                "gain": (rate(read, read.words["b"], ka, ca, m) + rate(read, read.words["a"], kb, cb, m)) / 2,
                "agree": float(both[ka == kb].sum() / both.sum())}

    def order(read, r):
        """Loss when the order of words is scrambled. Real sentences lose; word lists and chance do not."""
        rng, out = random.Random(seed), []
        for half, key, base in (("b", r["ka"], r["ca"]), ("a", r["kb"], r["cb"])):
            true = rate(read, read.words[half], key, base, m)
            mixed = []
            for _ in range(5):
                w = [s for s in read.words[half] if s]
                rng.shuffle(w)
                mixed.append(rate(read, w, key, base, m))
            out.append(true - np.mean(mixed))
        return float(np.mean(out))

    chance = {}

    def baseline(name, backward, other, s):
        """Known words that a key into this language finds in fakes, where there is no message."""
        if (name, backward) not in chance:
            got = []
            for f in range(3, 5):
                fake = reading(f"fake {f} of {source}", tag, True)
                key, _ = learn(fake, "a", other, reader, steps_for(fake, 1500), s + f, 2, 30_000)
                got.append(cover(fake, fake.words["b"], key, name))
            chance[name, backward] = float(np.mean(got))
        return chance[name, backward]

    def lead(read, r, s):
        """Known words beyond chance under the language's key, against the best other language's key.

        Bits alone do not settle the language: with hundreds of signs a key into any language
        takes up much of the writing's structure. Real words in order, beyond what the same
        language finds in fakes, do settle it. Each language is measured against its own chance
        level, because short words are far denser in some vocabularies than in others.
        """
        bits, words = {}, {}
        for name, backward in rivals(language):
            other = model(name, spaces, backward)
            key, base = learn(read, "a", other, reader, steps_for(read, 1500), s, restarts, 30_000)
            label = name + (" backwards" if backward else "")
            bits[label] = round(rate(read, read.words["b"], key, base, other), 3)
            if not backward:
                words[label] = round(cover(read, read.words["b"], key, name) - baseline(name, False, other, s + 100), 3)
        own = cover(read, read.words["b"], r["ka"], language) - own_chance
        return own, own - max(words.values()), bits, words

    mine, top = study(real, seed), study(plant, seed + 10)
    luck = [study(reading(f"fake {f} of {source}", tag), seed + 20 + f) for f in range(3, 3 + fakes)]
    floor = float(np.mean([r["gain"] for r in luck]))
    span = top["gain"] - floor
    need = PROGRESS + MIX_EXTRA * ("+" in language)
    place = lambda g: (g - floor) / span if span > 0 else 0.0
    out = {"signs": len(real.signs), "coverage": round(real.coverage, 3), "gain": round(mine["gain"], 3), "fake": round(floor, 3),
           "plant": round(top["gain"], 3), "progress": round(place(mine["gain"]), 3),
           "luckiest_fake": round(max(place(r["gain"]) for r in luck), 3),
           "agree": round(mine["agree"], 3), "plant_agree": round(top["agree"], 3), "fake_agree": round(max(r["agree"] for r in luck), 3),
           "key": {str(x): int(k) for x, k in zip(real.signs, mine["ka"])}}
    if span < SIGHT:
        return {**out, "verdict": "blind", "passed": {}}
    out["order"], out["plant_order"] = round(order(real, mine), 4), round(order(plant, top), 4)
    luck_words = [cover(reading(f"fake {f} of {source}", tag, True), reading(f"fake {f} of {source}", tag, True).words["b"], r["ka"], language)
                  for f, r in zip(range(3, 3 + fakes), luck)]
    own_chance = float(np.mean(luck_words))
    out["fake_words"] = round(max(luck_words) - own_chance, 3)
    out["words"], out["lead"], out["rival_bits"], out["rival_words"] = lead(real, mine, seed + 60)
    out["plant_words"], out["plant_lead"] = (round(x, 3) for x in lead(plant, top, seed + 70)[:2])
    out["words"], out["lead"] = round(out["words"], 3), round(out["lead"], 3)
    passed = {"beats the fakes": out["progress"] >= need and out["progress"] > out["luckiest_fake"] + 0.1,
              "same key twice": out["agree"] >= AGREE * out["plant_agree"] and out["agree"] > out["fake_agree"],
              "word order matters": out["order"] > 0 and out["order"] >= ORDER * out["plant_order"],
              "right language": out["lead"] >= LEAD and out["words"] >= out["fake_words"] + LEAD}
    out["passed"] = passed
    if not all(passed.values()):
        return {**out, "verdict": "fails"}
    # last test, once: pages that no search, key or grouping has touched
    sealed = lambda read, r: rate(read, read.words["lock"], r["ka"], r["ca"], m)
    low = float(np.mean([sealed(reading(f"fake {f} of {source}", tag, True), r) for f, r in zip(range(3, 3 + fakes), luck)]))
    high = sealed(plant, top)
    out["sealed"] = round((sealed(real, mine) - low) / max(high - low, 1e-9), 3)
    passed["sealed pages"] = out["sealed"] >= need
    return {**out, "verdict": "CANDIDATE" if passed["sealed pages"] else "fails"}
