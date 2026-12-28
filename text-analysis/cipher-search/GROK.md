# Instructions for the agent running the cipher search

You are running a long, unattended search for a cipher that turns the Voynich manuscript into
Hebrew, Aramaic, Judeo-Arabic, Italian, Latin, or a mixture of them. It may run for days. Most
of what you will find is luck. Your job is to keep the search going, add good new ideas, write
down what happened, and never fool yourself or Ben.

Read this whole file before you start. Read it again whenever you are unsure.

## 1. Set up once

From the repository root:

```
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt numba
cd text-analysis/cipher-search
python search.py selftest
```

`selftest` hides real messages with known answers in Voynich-like writing and runs the full
filter on them. It must end with **"The filter WORKS"**. It takes one to two hours on four cores.
If it fails, stop and tell Ben. Do not change the filter to make it pass. Everything else
is meaningless if the filter does not work.

The language samples are already in `languages/`. Nothing needs the internet.

## 2. Run the search

```
nohup python search.py run --hours 24 > results/run.log 2>&1 &
```

Use `tmux` or `nohup` so that it survives a closed terminal. It saves every result the moment
it has it, so you can stop it (Ctrl-C or `kill`) and start it again at any time and nothing is
lost or repeated. Start it again whenever it stops.

On four cores the trial run managed about 400 screens an hour, fewer when it is busy with full
examinations. The whole fixed list would take months, so it runs simplest first and a few days
already cover the plainest readers in every language. More cores help in proportion: use
`--workers` equal to the number of cores.

The search works through a fixed list from simplest to most complicated. Every item is a
*reader* (how the writing is cut into signs: one letter, groups of letters, half-words, whole
words; which signs count; whether the key changes) and a *language*. The list holds about
640,000 items, and after it the search keeps making random new readers forever.

Each item gets a quick **screen**. The screen learns a key on half the pages and measures how
well it predicts the other half. It does the same, with the same effort, on:

- **fakes**: Voynich-like text that was made up by chance and has no message, and
- a **plant**: a real text in that language by an author the models never saw, hidden in the
  manuscript's own signs.

The result is **progress**: 0 means no better than the fakes, 1 means as good as a real hidden
message. "blind" means the plant itself could not be found, so the reader cannot see a message
of that kind and the result tells you nothing. "unusable" means the reader throws away too much
of the writing.

Any screen at 0.25 or more goes automatically to the full **examination**, and its neighbours
(the same idea changed in one way, and the language mixtures that contain its language) are
screened next. This is how the search "goes broad" when it sees a pattern.

## 3. Check in every few hours

```
python search.py status
```

Then add a dated entry to `results/LOG.md`: how many screens ran, the best progress so far
per language, any examinations and their verdicts, errors, and what you changed. Write the
failures down as carefully as the successes. A week of honest failures is a real result.

Commit `results/` and your notes now and then so that nothing is lost.

## 4. First jobs, before or alongside the search

The self-test reports one **blind spot** (marked `gap`), and the kit has one thin place. Both
are weaknesses of the kit, not of the manuscript, and fixing them is the most useful work you
can do early:

1. **Half-word ciphers with flat tables** (`pairs-judeo-arabic`). The key search gets stuck
   short of the true key. You may improve the search moves in `anneal()` in `engine.py`, or
   add smarter starting keys. You may not change how keys are scored (`stream_bits`,
   `channel_bits`, `Model`).
2. **Thin Latin and Italian samples.** The Naibbe cipher of Latin passed only after more Latin
   was added: with charters alone, Judeo-Arabic scored nearly as well as Latin. Italian has
   only 14,000 words. Add more medieval prose through `languages/fetch.py`, but never Pliny's
   *Natural History* (the hidden Naibbe text) or the files used for the `test-` samples.

After either change, raise `VERSION` in `search.py`, run the full `selftest` again, and record
the before and after in `results/LOG.md`. A change counts only if every case that should pass
still passes and every case that should fail still fails.

## 5. Add new ideas

You are encouraged to add cipher ideas. Put each in a new file in `ideas/` (see
`ideas/README.md` and `ideas/example.py`). Good ideas are ones a scribe of the early 1400s
could have used. Some to consider:

- signs that stand for Hebrew letter *values* (gematria): hundreds, tens and units in fixed
  places in a word
- the Kabbalistic letter swaps (atbash, albam, avgad) applied after another step. A plain swap
  is already covered, because the key search finds any one-for-one swap by itself
- a key that changes with the page, the section or the line
- words written backwards, or with their first letter moved to the end
- abbreviations of common words in Hebrew scribal practice
- a different transcription (`ivtff.load("IT")`) or different joins of the strokes

Before the search uses an idea, prove it can see a message:
`python search.py examine '{"units": "your-name"}' hebrew --source verbose-hebrew`. If that
is "blind", the idea cannot find a message even when there is one.

## 6. Rules you must not break

1. **Never change the filter to let something through.** That means `judge.py` and its limits,
   the scoring in `engine.py` (`Model`, `stream_bits`, `channel_bits`), the page split and the
   fakes in `texts.py`, `controls.py`, and `PROMISING` in `search.py`. Section 4 says what you
   may improve. If you think one is wrong, write why in `results/LOG.md` and ask Ben. If Ben
   agrees to a change, raise `VERSION` in `search.py`, run `selftest` again, and start new
   result files, because old and new scores cannot be compared.
2. **Never open the sealed pages yourself.** A fifth of the manuscript (the "lock" part) is
   used only by the last step of an examination. Do not read it, decode it, or look at the text
   a key gives there, until a candidate has passed everything else.
3. **Never edit or delete a line in `results/*.jsonl`.** Only the program writes there.
4. **Count everything.** When you report a result, say how many readers and languages were
   tried in all. With hundreds of thousands of tries, something always looks good by luck.
5. **Words you spot are not evidence.** Finding real Hebrew or Aramaic words in a decoding by
   eye proves nothing on its own. The examination counts words too, but against the same count
   in fakes and in other languages. The earlier test in `interpretation/zohar-key-search/` ([pull request 1](https://github.com/benjaminsimon97/Voynich-Manuscript/pull/1)) showed that
   scrambled Voynich text "contains" Hebrew words almost as often as the real one. Only the
   examination's tests count.
6. **Do not let letters be rearranged freely inside words** (anagrams). That earlier test showed
   that it finds "words" in anything. Do not add it as an idea.
7. **Mixtures need more.** A mixture of languages has more ways to be lucky. The filter already
   asks more of them. Do not try a mixture of more than three languages.
8. **Report honestly.** If a run finds nothing, say so plainly. Do not describe a progress of
   0.2 as "promising". The filter sets what counts.

## 7. What the examination checks

All of these must pass before the sealed pages are opened, each against the same tests on
six fakes and on a plant:

| Check | Why |
|---|---|
| beats the fakes | progress 0.5 or more (0.6 for a mixture), and well above the luckiest fake |
| same key twice | keys learned separately on the two halves agree, about as much as for the plant |
| word order matters | mixing up the words loses a good part of what the plant loses. Real sentences have order; word lists and chance do not |
| right language | more of the decoded text falls in real words of 4+ letters, in order, than chance gives for that language (measured on fakes), and by a margin of 5% of the letters over the best key into any other language and over the luckiest fake. Bits alone cannot do this: with hundreds of signs, a key into any language takes up much of the writing's pattern. The self-test showed it on the Naibbe cipher, where Judeo-Arabic predicted the Latin cipher text as well as Latin did |
| sealed pages | the key works just as well on pages nothing has ever touched |

## 8. If something passes

The run prints `*** A CANDIDATE ***`. Then:

1. Stop the run. Do not tune anything.
2. Run `python search.py show '<reader>' <language>` and save the output in `results/`.
3. Run the same examination again with other seeds, and on two fakes:
   `python search.py examine '<reader>' <language> --source "fake 90 of voynich"`. The fakes
   must fail.
4. Write everything in `results/LOG.md`, with how many tries came before it.
5. Tell Ben. A candidate is only a decipherment once a reader of that language can follow
   whole sentences of the decoded text, on pages that were not used to find the key.

## 9. What this search can and cannot show

It can show that a reader and a language together turn the writing into something that behaves
like a real hidden message, under tests that real hidden messages pass and chance does not.

It cannot cover every cipher. Ciphers with a key that changes in a way not in the list, codes
where one written word stands for a whole word in a codebook, heavy abbreviation, and texts
that are not language at all (lists, numbers, nonsense) can all escape it. A long run with no
candidate is evidence against the simple and medium-sized ciphers it covers, not proof that
the book has no message.
