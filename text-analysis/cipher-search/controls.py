"""Test texts with a known answer, laid out on the manuscript's own pages and lines.

    verbose-<language>   every letter becomes a group of one to three Voynich signs; words stay words
    pairs-<language>     two letters become one Voynich-like word, half a word each (the shape of the
                         Naibbe cipher), so the written spaces mean nothing
    period-<language>    like verbose, but the key changes with every second word
    nulls-<language>     like verbose, with meaningless groups sprinkled in
    naibbe               Greshko's own cipher text of Latin, made with tables this program has never seen
    copying              text by a generator that copies and alters its own words; it has no message
"""
import random
import re
from collections import Counter

import readers
import texts

FILES = {"naibbe": "naibbe-pliny.txt", "copying": "self-citation-1.txt"}


def lay_out(words):
    """Fill the manuscript's lines with these words, in order."""
    out, i = [], 0
    for name, lang, section, lines, sheet in texts.voynich():
        new = []
        for line in lines:
            new.append([words[(i + j) % len(words)] for j in range(len(line))])
            i += len(line)
        out.append((name, lang, section, new, sheet))
    return out


def groups(units, seed, wanted):
    """Common sign groups of the real manuscript, to write the test ciphers with."""
    pages = texts.voynich()
    counts = Counter(x for page in readers.read(pages, {**readers.DEFAULT, "units": units, "spaces": "ignored"}) for s in page for x in s)
    pick = [x for x, _ in counts.most_common() if wanted(x)]
    return pick


def tables(alphabet, signs, copies, rng):
    signs = signs[:len(alphabet) * copies]
    rng.shuffle(signs)
    return {c: signs[i::len(alphabet)] for i, c in enumerate(alphabet)}


def make(name, seed=11):
    if name in FILES:
        text = (texts.ROOT / "inputs/languages/controls" / FILES[name]).read_text(encoding="utf-8")
        return lay_out(re.findall("[a-z]+", text))
    kind, _, language = name.partition("-")
    rng = random.Random(f"{name} {seed}")
    alphabet, words = texts.alphabet(language), texts.language_words(language, test=True)
    if kind == "pairs":
        signs = groups("halves", seed, lambda x: x[0] != "=")
        front = tables(alphabet, [x[1:] for x in signs if x[0] == "<"], 4, rng)
        back = tables(alphabet, [x[:-1] for x in signs if x[-1] == ">"], 4, rng)
        letters = "".join(words)
        out, i = [], 0
        while i < len(letters) - 1:
            out.append(rng.choice(front[letters[i]]) + rng.choice(back[letters[i + 1]]))
            i += 2
        return lay_out(out)
    signs = groups("merged:80", seed, lambda x: True)
    if kind == "period":
        keys = [tables(alphabet, signs[:], 2, random.Random(f"{name} {n}")) for n in range(2)]
    else:
        keys = [tables(alphabet, signs[:], 3, rng)]
    spare = signs[len(alphabet) * 3:][:6]
    out = []
    pages = texts.voynich()
    at = 0
    for page in pages:                                   # word position in the line decides the key
        for line in page[3]:
            for j in range(len(line)):
                table, word = keys[j % len(keys)], ""
                for c in words[at % len(words)]:
                    if kind == "nulls" and rng.random() < 0.12:
                        word += rng.choice(spare)
                    word += rng.choice(table[c])
                out.append(word)
                at += 1
    return lay_out(out)
