# A long, unattended search for a cipher into Hebrew, Aramaic and their neighbours

This folder is a kit for running a search for days on end: every cipher of a family a scribe of
the early 1400s could have used, on the whole manuscript, into Hebrew, Aramaic, Judeo-Arabic,
Italian, Latin and mixtures of them. It also carries the filter that decides whether anything
it finds is more than luck. [Instructions for the agent that runs it](GROK.md)

Nothing here has found a decipherment. It is the setup for looking.

## How it works

1. **The text.** Both full transcriptions of the manuscript are already in
   [`inputs/transcriptions/`](../../inputs/transcriptions/). The search reads the running text
   of every page, 34,000 words. A picture of the pages would add nothing a search can use.
2. **Readers.** A reader says how to cut the writing into signs before a key is tried: single
   strokes, the usual groups, groups the program learns, half-words (the shape of the
   [Naibbe cipher](https://doi.org/10.1080/01611194.2025.2566408)), prefix-core-suffix, whole
   words, or only the first or last sign of each word. It also says whether the key changes
   (with the place in the word, every other word or line, or between the two scribal
   "languages"), whether the spaces are real, whether some signs mean nothing, and the
   direction. There are about 37,800 sensible readers and 17 languages and mixtures, about
   640,000 combinations, tried simplest first. After that the search keeps inventing new
   groupings.
3. **Keys.** For each reader, simulated annealing looks for the key, one letter per sign with
   several signs allowed to share a letter, that makes the text cheapest to write down under
   a four-letter language model. This covers simple swaps, Kabbalistic swaps such as atbash,
   and verbose and homophonic ciphers in one search.
4. **The filter.** Every reader is run with equal effort on fakes (Voynich-like text with no
   message) and on a real message by an unseen author hidden in the reader's own signs.
   Progress says where the manuscript falls between the two. A promising result then has to
   pass four more tests and finally a fifth of the manuscript that was sealed off from the start.
   [The tests](GROK.md#7-what-the-examination-checks)

## The self-test

`python search.py selftest` hides known messages and runs the full filter on them.

| Hidden text | Read as | Should | Result |
|---|---|---|---|
| Hebrew, each letter as one of three sign groups | Hebrew | pass | passed every test, progress 0.89 |
| Aramaic, the same with meaningless groups mixed in | Aramaic | pass | passed every test, progress 0.865 |
| Hebrew, with a key that changes every other word | Hebrew | pass | passed every test, progress 0.847 |
| Judeo-Arabic, two letters to a word in half-words, flat tables | Judeo-Arabic | pass if it can | failed (blind spot: the key search misses this key), progress 0.293 |
| Latin under Greshko's Naibbe cipher, tables unseen | Latin | pass | passed every test, progress 0.698 |
| Italian, each letter as one of three sign groups | Italian | pass | passed every test, progress 0.827 |
| Latin, each letter as one of three sign groups | Hebrew | fail | failed, progress 0.282 |
| Hebrew, the same cipher, cut into the wrong signs | Hebrew | fail | failed, progress 0.034 |
| A generator that copies its own words, no message | Latin, half-words | fail | failed, progress 0.107 |
| The same | Hebrew and Aramaic | fail | failed, progress 0.167 |
| Fake Voynich | Hebrew | fail | failed, progress -0.002 |
| Fake Voynich | Aramaic, half-words | fail | failed, progress -0.008 |

## Trial run on the manuscript

A ten-minute run on four cores (28 December 2026) made 64 screens and 2 full examinations. Both
examinations, Aramaic with meaningless signs allowed, failed all four tests. The best screen,
Aramaic read as half-words with meaningless signs (progress 0.67), had not been examined when the
run stopped, so the agent's run will examine it first. Screens are quick and noisy; only an
examination decides. At this rate the full list of about 640,000 combinations would take months
on four cores, which is why it runs simplest first and follows up promising screens at once.

## Files

| File | What it does |
|---|---|
| [`GROK.md`](GROK.md) | Instructions for the agent: setup, running, checking in, adding ideas, rules |
| [`search.py`](search.py) | The runner: `selftest`, `run`, `status`, `examine`, `show` |
| [`judge.py`](judge.py) | The filter and its limits, which are fixed |
| [`engine.py`](engine.py) | Language model, scoring and the key search |
| [`readers.py`](readers.py) | Ways of cutting the writing into signs, and the order they are tried in |
| [`texts.py`](texts.py) | The manuscript, the page split, fakes, the language samples and mixtures |
| [`controls.py`](controls.py) | Hidden messages with known answers |
| [`ideas/`](ideas/) | New cipher ideas the agent adds |
| [`languages/`](languages/) | The language samples and the script that rebuilt them |
| `results/` | Made by the search: one line of JSON per test, and the agent's log |

## Languages

| Sample | Words | Model texts | Unseen author for the hidden message |
|---|---:|---|---|
| Hebrew | 110,000 of 219,000 | Gikatilla, *Sha'arei Orah*; Recanati on the Torah; Maimonides' *Guide* in Ibn Tibbon's Hebrew; Genesis | Halevi, *Kuzari* part 3, Ibn Tibbon's Hebrew |
| Aramaic | 109,000 | *Zohar Chadash*; Targum Jonathan on Isaiah and Ezekiel | Talmud, Gittin 67b–77b |
| Judeo-Arabic | 70,000 | Maimonides' *Guide* in Arabic in Hebrew letters; Saadia's Arabic Genesis | Halevi, *Kuzari* parts 1 and 2 in the original |
| Italian | 14,000 | Medieval Italian manuscripts transcribed for HTRomance | Two other manuscripts of the same corpus |
| Judeo-Italian | the Italian sample, put into Hebrew letters by fixed rules | | |
| Latin | 92,000 | Late Latin charters (LLCT2); Cicero's speeches; Vergil; Propertius | Alberti, from [`inputs/latin/`](../../inputs/latin/) |

Mixtures switch language every few words. Variants drop vowels (`/novowels`) or cut long words to
three letters (`/cut`) to stand in for abbreviation. The samples are stored here, so the search
needs no internet. [`languages/fetch.py`](languages/fetch.py) rebuilt them from Sefaria,
Zenodo and files already in this repository on 28 December 2026. Most Sefaria editions used are
in the public domain. *Sha'arei Orah* and Recanati are listed as public domain, the Talmud
passage is CC-BY-SA (Wikisource), HTRomance is CC-BY 4.0 and LLCT2 is CC-BY 4.0. The Italian
sample is small, so Italian results are less sure than the others.

## Known limits

- The Italian and Judeo-Italian models are built from 14,000 words only.
- The key search misses some keys. On made-up ciphers it finds the key of several signs per
  letter every time, and the published Naibbe key in about half of its runs, which is why each
  examination runs it six times. It fails on a half-word cipher where every letter has
  exactly four equally used signs. The self-test reports that case as a blind spot.
- With hundreds of signs, a key into any language takes up much of the writing's pattern. On
  the Naibbe cipher, Judeo-Arabic predicted the Latin cipher text as well as Latin did. So the
  language is judged by real words in order, each language against its own chance level, and
  the Naibbe case passed that only once the Latin sample was enlarged.
- Free rearrangement of letters inside words is left out on purpose. The [earlier key
  search](https://github.com/benjaminsimon97/Voynich-Manuscript/pull/1) showed it finds "words" in anything.
- Codes in which one written word stands for a whole word from a codebook are out of reach of
  any search of this kind.
