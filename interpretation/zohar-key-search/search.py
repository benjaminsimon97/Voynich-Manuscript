"""Can one fixed key turn Voynich writing into the language of the Zohar?

Test 1 (entropy bound). If every written sign always stands for the same letter,
even with several signs sharing a letter, the plaintext cannot carry more
information per pair of adjacent signs than the ciphertext does.

Test 2 (key search). Learn a one-to-one key on half of the pages by simulated
annealing, then score it on the other half. "in order" keeps the letters of a
word where they are; "anagram" lets them be rearranged freely inside each word,
as Hauer and Kondrak (2016) proposed. Texts with known answers go through the
same procedure, so a failure on the Voynich can be compared with a success.

The controls include texts by other authors than the ones the model was trained on,
because the Voynich need not be a copy of any known book.

    sh interpretation/zohar-key-search/fetch.sh /tmp/zohar-corpus
    python interpretation/zohar-key-search/search.py --corpus /tmp/zohar-corpus --output /tmp/zohar-key-search
"""
import argparse
import csv
import json
import math
import random
import re
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "text-analysis/boundaries"))
import ivtff  # noqa: E402

SEED = 20261228
HEBREW = "אבגדהוזחטיכלמנסעפצקרשת"
FINALS = str.maketrans("ךםןףץ", "כמנפצ")
UNITS = {"EVA characters": re.compile(r"[a-z]"),
         "benches and i-strokes joined": re.compile(r"c[tkpf]h|ch|sh|i+[nrlm]?|[a-z]")}
JOINED = UNITS["benches and i-strokes joined"]
N = 22
CONTROLS = ROOT / "inputs/languages/controls"


# ---------- texts: a text is a list of words, a word is a tuple of signs ----------
def sefaria(corpus, *names):
    out = []
    for name in names:
        data = json.loads((corpus / f"{name}.json").read_text(encoding="utf-8"))["versions"][0]["text"]
        stack, parts = [data], []
        while stack:
            item = stack.pop()
            stack.extend(reversed(item)) if isinstance(item, list) else parts.append(item)
        out += hebrew(re.sub(r"<[^>]+>", " ", " ".join(parts)))
    return out


def hebrew(text):
    text = re.sub("[\u0591-\u05c7]", "", text)
    text = re.sub(r"\([^()]*\)|\[[^\[\]]*\]", " ", text)      # variants and verse references
    text = re.sub(r"""["'״׳]""", "", text).translate(FINALS)
    return [tuple(w) for w in re.findall(f"[{HEBREW}]+", text)]


def voynich(pattern, keep=lambda p: True, edition="ZL"):
    return [[tuple(pattern.findall(t.text)) for locus in page.loci if locus.kind.startswith("P")
             for t in locus.tokens if t.clean] for page in ivtff.load(edition) if keep(page)]


def eva_file(name, pattern):
    text = (CONTROLS / name).read_text(encoding="utf-8")
    return [tuple(pattern.findall(w)) for w in re.findall(r"[a-z]+", text)]


def latin():
    lines = (ROOT / "inputs/latin/sections.jsonl").read_text(encoding="utf-8").splitlines()
    return [tuple(w.replace("j", "i").replace("v", "u")) for line in lines
            for w in re.findall(r"[a-z]+", json.loads(line)["words"])]


# ---------- test 1 ----------
def entropy(counts):
    total = sum(counts.values())
    return -sum(c / total * math.log2(c / total) for c in counts.values())


def bounds(words, size):
    words = words[:size]
    stream = [c for w in words for c in w + (" ",)]
    pair, single = entropy(Counter(zip(stream, stream[1:]))), entropy(Counter(stream))
    return {"words": len(words), "signs": len(set(stream)) - 1, "h1": round(single, 2),
            "h2": round(pair - single, 2), "pair_bits": round(pair, 2),
            "word_bits": round(entropy(Counter(words)), 2),
            "bag_bits": round(entropy(Counter(tuple(sorted(w)) for w in words)), 2)}


# ---------- test 2 ----------
class Model:
    """Trigram model and unordered-word model of a training text."""

    def __init__(self, words):
        index = {c: i for i, c in enumerate(HEBREW)}
        coded = [[index[c] for c in w] for w in words]
        stream = [N]
        for w in coded:
            stream += w + [N]
        s = np.array(stream)
        tri = np.zeros((N + 1,) * 3)
        np.add.at(tri, (s[:-2], s[1:-1], s[2:]), 1)
        uni = np.bincount(s, minlength=N + 1) / len(s)
        bi = tri.sum(0)
        p2 = (bi + 5 * uni) / (bi.sum(1, keepdims=True) + 5)
        self.tri = np.log2((tri + 5 * p2[None]) / (tri.sum(2, keepdims=True) + 5))
        letters = np.bincount(s[s < N], minlength=N)
        self.uni = np.log2(letters / letters.sum())
        self.lengths = Counter(map(len, coded))
        self.total = len(coded)
        self.hash = np.random.default_rng(1).integers(1, 2**62, N, dtype=np.int64)
        table = Counter(tuple(sorted(w)) for w in coded)
        keys = np.array([self.hash[list(w)].sum() for w in table])
        order = np.argsort(keys)
        self.keys, self.freq = keys[order], np.array(list(table.values()), float)[order]
        self.words = set(map(tuple, coded))
        self.bags = set(table)
        self.pairs = {"in order": set(zip(map(tuple, coded), map(tuple, coded[1:])))}
        sorted_words = [tuple(sorted(w)) for w in coded]
        self.pairs["anagram"] = set(zip(sorted_words, sorted_words[1:]))

    def look(self, hashes):
        at = np.minimum(np.searchsorted(self.keys, hashes), len(self.keys) - 1)
        return np.where(self.keys[at] == hashes, self.freq[at], 0) / self.total


def code(words, alphabet):
    index = {c: i for i, c in enumerate(alphabet)}
    return [[index[c] for c in w] for w in words if w and all(c in index for c in w)]


class Scorer:
    """Bits per letter of a coded text under a key, for one reading rule."""

    def __init__(self, coded, model, rule):
        self.model, self.rule = model, rule
        self.letters = sum(map(len, coded))
        if rule == "in order":
            stream = [N]
            for w in coded:
                stream += w + [N]
            grams = Counter(zip(stream, stream[1:], stream[2:]))
            self.g = np.array(list(grams)).T
            self.c = np.array(list(grams.values()), float)
        else:
            bags = Counter(tuple(sorted(w)) for w in coded)
            self.c = np.array(list(bags.values()), float)
            self.m = np.zeros((len(bags), N), np.int64)
            self.base = np.zeros(len(bags))
            for r, bag in enumerate(bags):
                self.m[r] = np.bincount(bag, minlength=N)
                n = len(bag)
                self.base[r] = (math.log2((model.lengths[n] + 1) / (model.total + 30)) + math.log2(math.factorial(n))
                                - sum(math.log2(math.factorial(k)) for k in self.m[r]))

    def __call__(self, key):
        if self.rule == "in order":
            k = np.append(key, N)
            return self.c @ self.model.tri[k[self.g[0]], k[self.g[1]], k[self.g[2]]] / self.letters
        known = self.model.look(self.m @ self.model.hash[key])
        guess = np.exp2(self.base + self.m @ self.model.uni[key])
        return self.c @ np.log2(0.9 * known + 0.1 * guess) / self.letters


def anneal(score, rng, steps, start=0.12, end=0.002):
    key = np.array(rng.sample(range(N), N))
    now = best = score(key)
    kept = key.copy()
    for step in range(steps):
        heat = start * (end / start) ** (step / steps)
        a, b = rng.sample(range(N), 2)
        key[a], key[b] = key[b], key[a]
        new = score(key)
        if new >= now or rng.random() < math.exp((new - now) / heat):
            now = new
            if now > best:
                best, kept = now, key.copy()
        else:
            key[a], key[b] = key[b], key[a]
    return best, kept


def hits(coded, key, model, rule):
    """Share of words of four letters or more that are words of the training text."""
    long = [tuple(int(key[c]) for c in w) for w in coded if len(w) >= 4]
    if rule == "anagram":
        return sum(tuple(sorted(w)) in model.bags for w in long) / len(long)
    return sum(w in model.words for w in long) / len(long)


def neighbours(coded, key, model, rule, rng, window=100, shuffles=20):
    """Share of adjacent word pairs that are adjacent somewhere in the training text,
    and the same share after shuffling the word order inside windows of 100 words."""
    words = [tuple(int(key[c]) for c in w) for w in coded]
    if rule == "anagram":
        words = [tuple(sorted(w)) for w in words]
    known = model.pairs[rule]
    share = lambda ws: sum(pair in known for pair in zip(ws, ws[1:])) / (len(ws) - 1)
    mixed = []
    for _ in range(shuffles):
        out = []
        for i in range(0, len(words), window):
            part = words[i:i + window]
            rng.shuffle(part)
            out += part
        mixed.append(share(out))
    return share(words), sum(mixed) / shuffles


MODELS = {}


def job(task):
    name, model_name, rule, backward, train, test, truth, restarts, steps = task
    model = MODELS[model_name]
    alphabet = [c for c, _ in Counter(c for w in train for c in w).most_common(N)]
    alphabet += [None] * (N - len(alphabet))
    a, b = code(train, alphabet), code(test, alphabet)
    if backward:
        a, b = [w[::-1] for w in a], [w[::-1] for w in b]
    rng = random.Random(f"{SEED}{name}{model_name}{rule}{backward}")
    score = Scorer(a, model, rule)
    runs = sorted((anneal(score, rng, steps) for _ in range(restarts)), key=lambda r: -r[0])
    fit, key = runs[0]
    used = Counter(c for w in b for c in w)
    real, mixed = neighbours(b[::-1] if backward else b, key, model, rule, rng)
    right = ""
    if truth:
        right = round(sum(n for c, n in used.items() if truth.get(alphabet[c]) == HEBREW[key[c]]) / sum(used.values()), 3)
    agree = [sum(n for c, n in used.items() if r[1][c] == key[c]) / sum(used.values()) for r in runs[1:4]]
    row = {"text": name, "read_as": model_name, "rule": rule, "direction": "right to left" if backward else "left to right",
           "key_words": len(a), "held_out_words": len(b), "coverage": round(len(b) / len(test), 3),
           "fit_bits": round(-fit, 3), "held_out_bits": round(-Scorer(b, model, rule)(key), 3),
           "held_out_words_found": round(hits(b, key, model, rule), 3),
           "pairs_found": round(real, 4), "pairs_found_shuffled": round(mixed, 4),
           "true_key_recovered": right,
           "next_best_runs_agree": round(sum(agree) / len(agree), 3) if agree else ""}
    return row, {alphabet[c]: HEBREW[key[c]] for c in range(N) if alphabet[c]}


def halves(pages):
    return [w for p in pages[::2] for w in p], [w for p in pages[1::2] for w in p]


def blocks(words, size=170):
    return [words[i:i + size] for i in range(0, len(words), size)]


def encipher(words, seed):
    letters = sorted({c for w in words for c in w})
    signs = random.Random(seed).sample(range(100, 100 + len(letters)), len(letters))
    table = dict(zip(letters, signs))
    return [tuple(table[c] for c in w) for w in words], {s: c for c, s in table.items()}


def shuffle_positions(pages, seed):
    """Swap signs between words of equal length at the same position: keeps word shapes, destroys words."""
    rng = random.Random(seed)
    slots = {}
    for page in pages:
        for w in page:
            for i, c in enumerate(w):
                slots.setdefault((len(w), i), []).append(c)
    for v in slots.values():
        rng.shuffle(v)
    return [[tuple(slots[len(w), i].pop() for i in range(len(w))) for w in page] for page in pages]


def write(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--restarts", type=int, default=10)
    parser.add_argument("--steps", type=int, default=5000)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    z, r = "Zohar,_", "Recanati_on_the_Torah,_"
    emor = sefaria(args.corpus, z + "Emor")
    recanati = sefaria(args.corpus, r + "Emor", r + "Noach", r + "Terumah")
    MODELS["Zohar (Aramaic with Hebrew)"] = Model(sefaria(args.corpus, *(z + n for n in ("Bereshit", "Terumah", "Vayera", "Yitro", "Noach"))))
    MODELS["Recanati (Hebrew)"] = Model(sefaria(args.corpus, r + "Bereshit"))
    gittin = sefaria(args.corpus, "Gittin.67b-77b")
    languages = ROOT / "inputs/languages"
    local = [hebrew((languages / f).read_text(encoding="utf-8")) for f in ("genesis-consonants.txt", "kuzari-part-3.txt")]
    MODELS["Broad mix (Aramaic and Hebrew)"] = Model(
        sefaria(args.corpus, *(z + n for n in ("Bereshit", "Terumah", "Vayera", "Yitro", "Noach")),
                r + "Bereshit", "Onkelos_Genesis", "Onkelos_Exodus") + local[0] + local[1])
    lat = latin()

    # Test 1
    size, rows = 10000, []
    flat = lambda pages: [w for p in pages for w in p]
    a_pages, b_pages = (voynich(JOINED, lambda p, x=x: p.language == x) for x in "AB")
    for name, words in [("Zohar, Emor", emor), ("Recanati", recanati), ("Talmud, Gittin 67b-77b", gittin),
                        ("Onkelos, Genesis", sefaria(args.corpus, "Onkelos_Genesis")), ("Genesis, Hebrew", local[0]),
                        ("Kuzari, part 3", local[1]), ("Latin (Alberti)", lat),
                        *((f"Voynich, all, {u}", flat(voynich(p))) for u, p in UNITS.items()),
                        *((f"Voynich, Currier A, {u}", flat(voynich(p, lambda q: q.language == "A"))) for u, p in UNITS.items()),
                        *((f"Voynich, Currier B, {u}", flat(voynich(p, lambda q: q.language == "B"))) for u, p in UNITS.items()),
                        ("Latin under the Naibbe cipher, joined", eva_file("naibbe-pliny.txt", JOINED))]:
        rows.append({"text": name, **bounds(words, size)})
    write(args.output / "entropy.csv", rows)
    for row in rows:
        print(row)

    # Test 2
    zc, zk = encipher(emor, 1)
    rc, rk = encipher(recanati, 2)
    lc, _ = encipher(lat, 3)
    gc, gk = encipher(gittin, 5)
    everything = voynich(JOINED)
    texts = {"Zohar, Emor, enciphered": (*halves(blocks(zc)), zk),
             "Recanati, enciphered": (*halves(blocks(rc)), rk),
             "Talmud Gittin, enciphered": (*halves(blocks(gc)), gk),
             "Latin, enciphered": (*halves(blocks(lc)), None),
             "Voynich, all": (*halves(everything), None),
             "Voynich, all, EVA characters": (*halves(voynich(UNITS["EVA characters"])), None),
             "Voynich, all, Takahashi": (*halves(voynich(JOINED, edition="IT")), None),
             "Voynich, Currier A": (*halves(a_pages), None),
             "Voynich, Currier B": (*halves(b_pages), None),
             "Voynich, signs shuffled": (*halves(shuffle_positions(everything, 4)), None),
             "No-message generator": (*halves(blocks(eva_file("self-citation-1.txt", JOINED))), None)}
    tasks = []
    for rule in ("in order", "anagram"):
        for name, (train, test, truth) in texts.items():
            for model_name in MODELS:
                for backward in ((False, True) if rule == "in order" and not truth else (False,)):
                    tasks.append((name, model_name, rule, backward, train, test, truth, args.restarts, args.steps))
    with Pool() as pool:
        results = pool.map(job, tasks, chunksize=1)
    write(args.output / "key-search.csv", [row for row, _ in results])
    keys = [{"text": row["text"], "read_as": row["read_as"], "rule": row["rule"], "direction": row["direction"],
             "sign": s, "letter": l} for row, key in results if row["text"].startswith("Voynich") for s, l in key.items()]
    write(args.output / "keys.csv", keys)
    for row, _ in results:
        print(*row.values(), sep=" | ")


if __name__ == "__main__":
    main()
