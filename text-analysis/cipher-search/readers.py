"""Ways of reading the writing: how words are cut into signs before a key is tried.

A reader is a small dict. Every cipher family in the search is one of these plus a key.

  units   what counts as one sign            UNITS below, or a plug-in from ideas/
  take    which signs carry the message      all, first, last, ends, odd, even (words)
  state   when the key changes               none, place, word2, word3, line2, sign2, sign3, hand
  order   direction of reading               ltr, rtl (whole line), flip (inside words only)
  spaces  what the written spaces are        real, ignored, free (ignored, but some signs may mean a space)
  nulls   may signs be meaningless           0 or 1
  subset  which pages                        all, A, B, herbal, stars, biological ...
  seed    0 = the plain version; other numbers vary how signs are grouped
"""
import importlib.util
import math
import random
import re
from collections import Counter
from functools import lru_cache

import texts

DEFAULT = {"units": "joined", "take": "all", "state": "none", "order": "ltr", "spaces": "real", "nulls": 0,
           "subset": "all", "seed": 0}
RARE = 5                        # a sign seen fewer times than this is left out
MOST = 600                      # and only this many different signs are kept
JOINED = re.compile(r"c[tkpf]h|ch|sh|i+[nrlm]?|[a-z]")
GROUPED = re.compile(r"qo|c[tkpf]h|ch|sh|e+|[ao]?i+[nrlm]?|[ao][rlm]|[a-z]")
PLUGINS = {}


# ---------- cutting words into signs. Each function sees the words with their counts and returns {word: [signs]} ----------
def by_pattern(pattern):
    return lambda counts, rng, arg: {w: pattern.findall(w) for w in counts}


def merged(counts, rng, arg):
    """Join the most frequent neighbouring signs, arg times over. This finds groups of signs that act as one."""
    words = {w: JOINED.findall(w) for w in counts}
    for _ in range(int(arg)):
        pairs = Counter()
        for w, s in words.items():
            for p in zip(s, s[1:]):
                pairs[p] += counts[w]
        if not pairs:
            break
        choice = [p for p, _ in pairs.most_common(8 if rng else 1)]
        a, b = rng.choice(choice) if rng else choice[0]
        for w, s in words.items():
            if a in s:
                out, i = [], 0
                while i < len(s):
                    if i + 1 < len(s) and s[i] == a and s[i + 1] == b:
                        out.append(a + b)
                        i += 2
                    else:
                        out.append(s[i])
                        i += 1
                words[w] = out
    return words


def halves(counts, rng, arg):
    """Each word is a beginning plus an ending. The cuts that reuse the fewest pieces are learned.

    With a number (halves:120), that many of the commonest words are kept whole. This is the
    shape of the Naibbe cipher, where a whole word is one letter and other words are two.
    """
    whole = {w for w, _ in Counter(counts).most_common(int(arg or 0))}
    if whole:
        return {**halves({w: c for w, c in counts.items() if w not in whole}, rng, ""), **{w: ["=" + w] for w in whole}}
    rng = rng or random.Random(0)
    words = {w: JOINED.findall(w) for w in counts}
    cut = {w: rng.randint(1, len(s) - 1) if len(s) > 1 else 0 for w, s in words.items()}
    for _ in range(12):
        front, back = Counter(), Counter()
        for w, i in cut.items():
            front["".join(words[w][:i])] += counts[w]
            back["".join(words[w][i:])] += counts[w]
        total, kinds_f, kinds_b = sum(counts.values()), len(front) + 1, len(back) + 1
        moved = False
        for w, s in words.items():
            def value(i):
                own = counts[w] if i == cut[w] else 0
                f, b = front["".join(s[:i])] - own, back["".join(s[i:])] - own
                return math.log((f + 0.5) / (total + kinds_f)) + math.log((b + 0.5) / (total + kinds_b))
            if len(s) > 1:
                i = max(range(1, len(s)), key=value)
                moved |= i != cut[w]
                cut[w] = i
        if not moved:
            break
    return {w: ["<" + "".join(s[:cut[w]]), "".join(s[cut[w]:]) + ">"] if cut[w] else ["=" + w] for w, s in words.items()}


GALLOWS = re.compile(r"^(.*?(?:c[tkpf]h|[tkpf]|ch|sh))(.*)$")
THREE = re.compile(r"^([qoydlrs]*?)((?:c[tkpf]h|[tkpf]|ch|sh|e)+)(.*)$")


def gallows(counts, rng, arg):
    """Cut each word after its first tall letter or bench."""
    out = {}
    for w in counts:
        m = GALLOWS.match(w)
        out[w] = [p for p in ("<" + m[1], m[2] and m[2] + ">") if p] if m else ["=" + w]
    return out


def three(counts, rng, arg):
    """Prefix, core and suffix as three signs, as in a number written with hundreds, tens and units."""
    out = {}
    for w in counts:
        m = THREE.match(w)
        out[w] = [p for p in (m[1] and "<" + m[1], "|" + m[2], m[3] and m[3] + ">") if p] if m else ["=" + w]
    return out


UNITS = {"eva": by_pattern(re.compile("[a-z]")), "joined": by_pattern(JOINED), "grouped": by_pattern(GROUPED),
         "merged": merged, "halves": halves, "gallows": gallows, "three": three,
         "pairs": lambda counts, rng, arg: {w: ["".join(p) for p in _chunks(JOINED.findall(w), 2)] for w in counts},
         "word": lambda counts, rng, arg: {w: [w] for w in counts}}


def _chunks(s, n):
    return [s[i:i + n] for i in range(0, len(s), n)]


def plugins():
    """Load ideas/*.py. Each may define UNITS = {name: function} and READERS = [dict, ...]."""
    for path in sorted((texts.HERE / "ideas").glob("*.py")):
        if path.stem in PLUGINS:
            continue
        spec = importlib.util.spec_from_file_location(f"idea_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        PLUGINS[path.stem] = module
        for name, function in getattr(module, "UNITS", {}).items():
            if name in UNITS:
                raise ValueError(f"ideas/{path.name}: the name '{name}' is already used")
            UNITS[name] = function
    return PLUGINS


# ---------- from pages to one long list of signs ----------
def read(pages, reader, learn=None):
    """Return one list of word-lists of signs per page. Grouping is learned from the pages in learn."""
    name, _, arg = reader["units"].partition(":")
    if name not in UNITS:
        plugins()
    learned = Counter(w for p in (learn or pages) for line in p[3] for w in line)
    every = Counter(w for p in pages for line in p[3] for w in line)
    counts = Counter({w: learned[w] for w in every | learned})
    rng = random.Random(reader["seed"]) if reader["seed"] else None
    table = UNITS[name](counts, rng, arg)
    take, state, order = reader["take"], reader["state"], reader["order"]
    out = []
    for page in pages:
        words = []
        for number, line in enumerate(page[3]):
            cut = [list(table[w]) for w in line]
            if take == "first":
                cut = [s[:1] for s in cut]
            elif take == "last":
                cut = [s[-1:] for s in cut]
            elif take == "ends":
                cut = [s if len(s) < 2 else [s[0], s[-1]] for s in cut]
            elif take in ("odd", "even"):
                cut = cut[take == "even"::2]
            if order != "ltr":
                cut = [s[::-1] for s in cut]
            if order == "rtl":
                cut = cut[::-1]
            if state == "place":
                cut = [[(x, "o" if len(s) == 1 else "i" if i == 0 else "f" if i == len(s) - 1 else "m")
                        for i, x in enumerate(s)] for s in cut]
            elif state.startswith("word"):
                cut = [[(x, i % int(state[4:])) for x in s] for i, s in enumerate(cut)]
            elif state.startswith("line"):
                cut = [[(x, number % int(state[4:])) for x in s] for s in cut]
            elif state.startswith("sign"):
                i, period = 0, int(state[4:])
                for s in cut:
                    for j, x in enumerate(s):
                        s[j] = (x, i % period)
                        i += 1
            elif state == "hand":
                cut = [[(x, page[1]) for x in s] for s in cut]
            words += cut
        out.append(words)
    return out


class Reading:
    """The two search halves (and, on request, the sealed part) as sign numbers under one reader."""

    def __init__(self, pages, reader, lock=False):
        parts = texts.split(texts.select(pages, reader["subset"]))
        known = parts["a"] + parts["b"]
        lists = {"a": read(parts["a"], reader, known), "b": read(parts["b"], reader, known)}
        counts = Counter(x for k in "ab" for words in lists[k] for s in words for x in s)
        kept = [x for x, c in counts.most_common(MOST) if c >= RARE]
        self.signs = kept
        self.number = {x: i for i, x in enumerate(kept)}
        self.coverage = sum(counts[x] for x in kept) / max(1, sum(counts.values()))
        self.space = len(kept) if reader["spaces"] == "real" else -1
        self.size = len(kept) + (self.space >= 0)
        if lock:                                    # grouping and sign list still come from a and b only
            lists["lock"] = read(parts["lock"], reader, known)
        # words[k] is a list of words, each a list of sign numbers
        self.words = {k: [[self.number[x] for x in s if x in self.number] for words in v for s in words] for k, v in lists.items()}

    def stream(self, k, limit=None, words=None):
        out = []
        for s in self.words[k] if words is None else words:
            out += s
            if self.space >= 0:
                out.append(self.space)
            if limit and len(out) >= limit:
                break
        return out


# ---------- the order in which readers are tried ----------
GRID = {"units": ["joined", "halves:200", "merged:20", "halves", "grouped", "eva", "merged:40", "gallows", "three", "merged:10", "merged:80", "pairs", "word"],
        "spaces": ["real", "ignored", "free"],
        "state": ["none", "place", "hand", "word2", "line2", "sign2", "word3", "sign3"],
        "order": ["ltr", "rtl", "flip"],
        "nulls": [0, 1],
        "take": ["all", "first", "last", "ends", "odd", "even"],
        "subset": ["all", "B", "A", "stars", "biological", "herbal"]}
LANGUAGES = ["hebrew", "aramaic", "hebrew+aramaic", "latin", "italian", "judeo-arabic", "judeo-italian", "hebrew+judeo-italian",
             "hebrew+aramaic+judeo-italian", "hebrew+judeo-arabic", "latin+italian", "hebrew/cut", "aramaic/cut", "hebrew/novowels", "latin/novowels",
             "italian/novowels", "latin/cut"]


def sensible(r):
    unit = r["units"].partition(":")[0]
    if unit == "word" and (r["take"] in ("first", "last", "ends") or r["spaces"] == "real" or r["order"] == "flip" or r["state"] in ("place", "sign2", "sign3")):
        return False
    if r["take"] in ("first", "last") and (r["spaces"] == "real" or r["order"] == "flip" or r["state"] in ("place", "sign2", "sign3")):
        return False                                # one sign per word: written spaces cannot be word spaces
    if unit in ("halves", "gallows", "three") and r["state"] == "place":
        return False                                # these signs already know their place
    if r["state"] == "hand" and r["subset"] != "all":
        return False
    return True


@lru_cache(None)
def grid():
    """Every sensible combination, simplest first: each step away from the plain choice costs its rank."""
    import itertools
    names = list(GRID)
    out = []
    for combo in itertools.product(*(range(len(GRID[n])) for n in names)):
        r = {**DEFAULT, **{n: GRID[n][i] for n, i in zip(names, combo)}}
        if sensible(r):
            changed = sum(i > 0 for i in combo)
            out.append((changed + 0.15 * sum(combo), len(out), r))
    return [r for _, _, r in sorted(out, key=lambda x: x[:2])]


def wander(n):
    """Reader number n of an endless list, for when the grid is finished: random groupings and random choices."""
    rng = random.Random(f"wander {n}")
    while True:
        r = {**DEFAULT, **{k: rng.choice(v[:4] if k in ("take", "state") and rng.random() < 0.6 else v) for k, v in GRID.items()}}
        r["units"] = rng.choice([f"halves:{rng.randint(0, 300)}", f"merged:{rng.randint(5, 150)}", f"merged:{rng.randint(5, 60)}"])
        r["seed"] = rng.randint(1, 10**9)
        if sensible(r):
            return r
