"""Voynich pages, language samples, and the made-up texts used as controls."""
import gzip
import hashlib
import random
import re
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "text-analysis/boundaries"))
import ivtff  # noqa: E402

# ---------- the manuscript ----------
# A page is (name, currier, section, lines); a line is a list of words in EVA letters.


@lru_cache(None)
def voynich(edition="ZL"):
    """Running text only. Words with an unreadable or disputed sign are left out."""
    pages = []
    for page in ivtff.load(edition):
        lines = [[t.text for t in locus.tokens if t.clean] for locus in page.loci if locus.kind.startswith("P")]
        lines = [line for line in lines if line]
        if lines:
            pages.append((page.name, page.language, page.section, lines, page.bifolio))
    return pages


@lru_cache(None)
def _parts():
    """Deal the sheets of parchment into a and b (40% of words each) and lock (20%).

    a and b are for searching and checking. lock is sealed: only the last test opens it.
    The deal is fixed by the sheets' names and sizes and evens out sections and Currier
    languages. Whole sheets stay together because their pages share vocabulary.
    """
    sheets = {}
    for _, lang, section, lines, sheet in voynich():
        group, size = sheets.get(sheet, ((lang, section), 0))
        sheets[sheet] = (group, size + sum(map(len, lines)))
    goal, out = {"a": 0.4, "b": 0.4, "lock": 0.2}, {}
    for group in sorted({g for g, _ in sheets.values()}):
        mine = sorted((s for s in sheets if sheets[s][0] == group), key=lambda s: hashlib.sha256(f"sheet {s}".encode()).hexdigest())
        have = dict.fromkeys(goal, 0)
        for s in mine:
            k = min(goal, key=lambda k: (have[k] + sheets[s][1] / 2) / goal[k])
            out[s] = k
            have[k] += sheets[s][1]
    return out


def part(sheet):
    return _parts()[sheet]


def select(pages, subset):
    if subset == "all":
        return pages
    if subset in ("A", "B"):
        return [p for p in pages if p[1] == subset]
    return [p for p in pages if p[2] == subset]


def split(pages):
    out = {"a": [], "b": [], "lock": []}
    for p in pages:
        out[part(p[4])].append(p)
    return out


# ---------- fakes: Voynich-like text that certainly has no message ----------
def fake(pages, seed, order=2):
    """New words drawn letter by letter from the real text's own habits.

    Each Currier language keeps its own habits. Line and page lengths stay the same.
    Neighbouring words are linked too, because the last two signs carry across the space.
    """
    rng = random.Random(seed)
    tables = {}
    for lang in {p[1] for p in pages}:
        table = defaultdict(Counter)
        for p in pages:
            if p[1] == lang:
                for line in p[3]:
                    s = "^" * order + " ".join(line) + " "
                    for i in range(order, len(s)):
                        table[s[i - order:i]][s[i]] += 1
        tables[lang] = {k: (list(v), list(v.values())) for k, v in table.items()}
    out = []
    for name, lang, section, lines, bif in pages:
        new = []
        for line in lines:
            context, words, word = "^" * order, [], ""
            while len(words) < len(line):
                if context not in tables[lang]:          # a context seen only at a line's end: start afresh
                    context = "^" * order
                c = rng.choices(*tables[lang][context])[0]
                if c == " ":
                    if word:
                        words.append(word)
                    word = ""
                else:
                    word += c
                context = context[1:] + c
            new.append(words)
        out.append((name, lang, section, new, bif))
    return out


# ---------- languages ----------
HEBREW = "אבגדהוזחטיכלמנסעפצקרשת"
LATIN = "abcdefghilmnopqrstuxyz"
# Italian written in Hebrew letters, following the usual habits of Judeo-Italian scribes:
# vowels mostly written with matres lectionis, a often left out inside words.
JIT = [("ghi", "גי"), ("ghe", "גי"), ("chi", "קי"), ("che", "קי"), ("sci", "שי"), ("sce", "שי"), ("ci", "צי"), ("ce", "צי"),
       ("gi", "גי"), ("ge", "גי"), ("gn", "ני"), ("gl", "לי"), ("qu", "קו"), ("ph", "פ"), ("th", "ט"),
       ("b", "ב"), ("c", "ק"), ("d", "ד"), ("f", "פ"), ("g", "ג"), ("h", ""), ("l", "ל"), ("m", "מ"), ("n", "נ"), ("p", "פ"),
       ("q", "ק"), ("r", "ר"), ("s", "ס"), ("t", "ט"), ("x", "ס"), ("y", "י"), ("z", "צ"), ("i", "י"), ("e", "י"), ("o", "ו"), ("u", "ו")]


def in_hebrew_letters(word):
    word = re.sub(r"(.)\1", r"\1", word)
    out = "א" if word[0] in "aeiou" else ""
    i = 0
    while i < len(word):
        if word[i] == "a":
            if i == len(word) - 1:
                out += "ה"
            i += 1
            continue
        for k, v in JIT:
            if word.startswith(k, i):
                out += v
                i += len(k)
                break
        else:
            i += 1
    return out or "א"


SINGLE = {"hebrew": HEBREW, "aramaic": HEBREW, "judeo-arabic": HEBREW, "judeo-italian": HEBREW,
          "italian": LATIN, "latin": LATIN}
SHORT = {"he": "hebrew", "ar": "aramaic", "ja": "judeo-arabic", "ji": "judeo-italian", "it": "italian", "la": "latin"}
WORDS = 110_000


@lru_cache(None)
def sample(language, test=False):
    """Words of one language. test=True gives other authors, who are in no model."""
    base = "italian" if language == "judeo-italian" else language
    path = HERE / "languages" / f"{'test-' if test else ''}{base}.txt.gz"
    words = gzip.open(path, "rt", encoding="utf-8").read().split()
    # spread the kept words over all sources of the sample
    if len(words) > WORDS:
        block = 500
        blocks = [words[i:i + block] for i in range(0, len(words), block)]
        keep = random.Random(1).sample(range(len(blocks)), WORDS // block)
        words = [w for i in sorted(keep) for w in blocks[i]]
    if language == "judeo-italian":
        words = [in_hebrew_letters(w) for w in words]
    keep = set(SINGLE[language])
    return [w for w in ("".join(c for c in w if c in keep) for w in words) if w]


def language_words(name, test=False, seed=5):
    """A language, a mix such as 'hebrew+aramaic', or a variant such as 'latin/novowels'.

    A mix switches language every few words, as a writer who quotes and borrows would.
    """
    name, _, variant = name.partition("/")
    parts = [sample(p, test) for p in name.split("+")]
    if len(parts) == 1:
        words = parts[0]
    else:
        rng, words, at = random.Random(seed), [], [0] * len(parts)
        size = min(WORDS // len(parts), max(map(len, parts)))
        while min(a - size for a in at) < 0:
            i = rng.randrange(len(parts))
            n = min(1 + int(rng.expovariate(1 / 6)), 40)
            if at[i] >= size:
                i = min(range(len(parts)), key=at.__getitem__)
            start = at[i] % len(parts[i])
            words += parts[i][start:start + n]
            at[i] += n
    return [w for w in map(VARIANTS[variant], words) if w]


def _abbreviate(w):
    """Suspension: long words are cut to their first three letters."""
    return w if len(w) <= 4 else w[:3]


VARIANTS = {"": lambda w: w,
            "novowels": lambda w: re.sub("[aeiouאוי]", "", w[1:]).join([w[0], ""]),
            "cut": _abbreviate,
            "ends": lambda w: w if len(w) < 3 else w[0] + w[-1]}


def alphabet(name):
    kinds = {SINGLE[p] for p in name.partition("/")[0].split("+")}
    if len(kinds) > 1:
        raise ValueError(f"{name}: a mix must stay in one alphabet; use judeo-italian with Hebrew-script languages")
    return kinds.pop()
