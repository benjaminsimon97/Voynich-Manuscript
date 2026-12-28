# Can one fixed key turn the writing into Hebrew or Aramaic?

**The search found no key of the two simplest kinds.** If each written sign stood for one letter, the Voynich would carry too little information to be ordinary Hebrew or Aramaic. If letters could also be rearranged inside each word, a search does find "Hebrew" words, about 70% of the longer ones, but it finds nearly as many in scrambled Voynich and the words do not follow one another as they do in real text. The same search recovers the key of enciphered Hebrew and Aramaic texts it has never seen. This is strong evidence against simple keys. It does not rule out Hebrew or Aramaic under a more complicated cipher. [Entropy table](entropy.csv) · [Every search](key-search.csv) · [The best keys found](keys.csv)

The Voynich need not be a copy of a known book, so the main controls are texts by other authors than the ones the model learned from.

## Test 1: is there enough information?

Suppose every sign always stands for the same letter, even with several signs sharing a letter. The plaintext then cannot hold more information per pair of neighboring signs than the ciphertext. All rows use up to 10,000 words, and spaces count as a sign.

| Text | Bits per pair of signs |
|---|---:|
| Six Hebrew and Aramaic samples: *Zohar*, Recanati, Talmud, Onkelos, Genesis, *Kuzari* | 7.38 to 7.68 |
| Latin (Alberti) | 7.28 |
| Voynich, six ways of dividing it | **5.75 to 6.22** |
| Latin under the Naibbe cipher | 6.12 |

The lowest Hebrew or Aramaic sample is more than one bit above the highest Voynich reading. A sign-for-letter key would need a Hebrew or Aramaic text unlike any of these. The Naibbe cipher, which spends several signs on one letter, does reach the Voynich range. Low values of this kind are [long established](../../research/knowledge-base/04-text-statistics.md#3-character-entropy). The comparison with these Jewish texts is new here.

## Test 2: does a search find a key?

A key is learned on half of the pages and scored on the other half. "Broad mix" is a model of *Zohar*, Recanati, Onkelos, Genesis and *Kuzari*. The table gives its scores when letters may be rearranged inside a word, which is the cipher [Hauer and Kondrak](https://aclanthology.org/Q16-1006/) proposed.

| Held-out text | Words of 4+ letters found in the model's vocabulary | Neighboring words also neighbors in the model's texts | Same, after shuffling word order | Key recovered |
|---|---:|---:|---:|---:|
| Recanati, other chapters | 89% | 30.3% | 8.4% | 100% |
| Talmud, Gittin 67b–77b (in no model) | 75% | 17.7% | 8.6% | 100% |
| **Voynich, all** | **70%** | **2.9%** | **2.9%** | unknown |
| Voynich with its signs shuffled | 59% | 2.0% | 1.9% | none exists |
| Generated text with no message | 51% | 3.3% | 3.4% | none exists |
| Latin | 32% | 1.0% | 1.1% | wrong language |

- **Isolated words prove little.** With free rearrangement, short words match a large vocabulary by accident. That is enough to make a wrong key look promising.
- **The words do not form phrases.** In real text, the true word order at least doubles the share of familiar neighbors. In the Voynich the gain is nil here and at most 1.2 times in any run with rearrangement.
- **The search does not settle on a key.** Every control run on Hebrew or Aramaic reached the same key. With rearrangement, the best Voynich runs agree on 19% to 60% of the writing.
- **Without rearrangement the result is worse.** The best key puts 13% to 15% of the longer words of the whole Voynich in the vocabulary, against 55% for the Talmud passage and 12% for shuffled Voynich.
- **The choices do not rescue it.** Currier A alone, Currier B alone, both transcriptions, both ways of joining signs, and reading in either direction give the same picture.

## What this leaves open

- A cipher that spends several signs on a letter, uses signs without meaning, or changes key along the way. A verbose cipher fits test 1.
- Heavy abbreviation, or a code in which a written word stands for a whole word.
- A text without sentences, such as lists of names. The neighbor test would miss it.
- A language outside these models, or no message at all.

The words containing one of the rarest signs are left out of test 2, at most about 4% of any text. The models use modern printed editions, not fifteenth-century manuscripts.

## Reproduce

```
sh interpretation/zohar-key-search/fetch.sh /tmp/zohar-corpus
python interpretation/zohar-key-search/search.py --corpus /tmp/zohar-corpus --output /tmp/zohar-key-search
```

The first command downloads the texts from [Sefaria](https://www.sefaria.org/) (retrieved 28 December 2026). They are not stored here because their licenses vary. The search uses a fixed seed and takes about two minutes on four cores.
