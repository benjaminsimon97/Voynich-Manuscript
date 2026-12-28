# New cipher ideas

Put each new idea in its own file here, such as `ideas/no_q.py`. The search loads every file on
start and tries its readers before going back to the main list. Start from [`example.py`](example.py).

A file may define:

- `UNITS = {"name": function}`: a new way of cutting words into signs. The function receives
  `counts` (each distinct Voynich word with how often it occurs), `rng` (a `random.Random`, or
  `None` for the plain version) and `arg` (the text after a colon, as in `"name:12"`). It returns
  `{word: [sign, sign, ...]}` for every word in `counts`. A sign may be any string.
- `READERS = [{...}, ...]`: the readers to try first. Keys you leave out take the defaults in
  `readers.DEFAULT`.
- `LANGUAGES = [...]`: which languages to try them with. Without it, all of `readers.LANGUAGES`.

Before you let the search use a new idea, check it can see a hidden message at all:

```
python search.py examine '{"units": "name"}' hebrew --source verbose-hebrew
```

If the verdict is `blind`, the idea throws away too much and a failure on it means nothing.
Say so in `results/LOG.md` and drop or change it.
