# Search log

Newest entries at the bottom. Write one at every check-in: date and time, screens and
examinations so far, best progress per language, verdicts, errors, and what you changed.

## 2026-12-28, setup (Claude)

- `selftest`: the filter works. Five hidden messages passed every test (Hebrew, Aramaic with
  meaningless signs, Hebrew with a key that changes every other word, Latin under the Naibbe
  cipher, Italian). Six texts without a message, or read the wrong way, failed. One blind spot:
  a half-word cipher of Judeo-Arabic with flat tables, whose key the search does not find.
- While building the filter: on the Naibbe cipher, Judeo-Arabic predicted the Latin cipher text
  as well as Latin did. With hundreds of signs, bits alone do not identify the language, so the
  language test counts real words in order against each language's own chance level. The
  Naibbe case passed only after Vergil and Propertius were added to the Latin sample.
- Trial run, ten minutes, four workers: 64 screens, 2 examinations (Aramaic with meaningless
  signs, plain and grouped readers), both failed all four tests. Best unexamined screen:
  Aramaic, half-words, spaces ignored, meaningless signs allowed, progress 0.67. Screens
  allowing meaningless signs ran high for Aramaic in general; watch whether examinations
  confirm any of them or whether that is a quirk of the screen.
