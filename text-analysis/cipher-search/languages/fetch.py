"""Rebuild the language samples in this folder from their sources.

You do not need to run this: the finished samples (*.txt.gz) are stored here.
It is kept so that anyone can see where each sample came from, or add another.

    python text-analysis/cipher-search/languages/fetch.py [name ...]

Each sample is a list of plain words. Hebrew-script samples keep the 22 consonants
and fold final letters. Latin-script samples keep a-z with j=i, v=u, w=uu, k=c.
"""
import gzip
import html
import io
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HEBREW = "אבגדהוזחטיכלמנסעפצקרשת"
FINALS = str.maketrans("ךםןףץ", "כמנפצ")
LIMIT = 60_000          # words kept per source, so that no single book dominates

GATES = ["Introduction", "First Gate, Tenth Sefirah", "Second Gate, Ninth Sefirah",
         "Third and Fourth Gates, Seventh and Eight Sefirah", "Fifth Gate, Sixth Sefirah"]
PARSHIYOT = ["Bereshit", "Noach", "Lech Lecha", "Vayera", "Toldot", "Vayetzei", "Beshalach", "Yitro", "Terumah", "Emor"]

# name -> list of sources. "sefaria" entries give a reference and the edition wanted.
SOURCES = {
    # models
    "hebrew": [("sefaria", f"Sha'arei Orah, {g}", "Shaarei Orah, grimoar") for g in GATES]
              + [("sefaria", f"Recanati on the Torah, {p}", "Recanati on the Torah") for p in PARSHIYOT]
              + [("sefaria", f"Guide for the Perplexed, Part 1.{a}-{a + 18}", "Moreh Nevuchim, translated by Ibn Tibon") for a in (1, 20, 39, 58)]
              + [("file", "inputs/languages/genesis-consonants.txt", "")],
    "aramaic": [("sefaria", "Zohar Chadash, Bereshit", "Zohar Chadash"), ("sefaria", "Zohar Chadash, Noach", "Zohar Chadash"),
                ("sefaria", "Zohar Chadash, Yitro", "Zohar Chadash"), ("sefaria", "Zohar Chadash, Lech Lecha", "Zohar Chadash"),
                ("sefaria", "Targum Jonathan on Isaiah", "Mikraot Gedolot"), ("sefaria", "Targum Jonathan on Ezekiel", "Mikraot Gedolot")],
    "judeo-arabic": [("sefaria", f"Guide for the Perplexed, Part 1.{a}-{a + 18}", "Judeo Arabic, Paris, 1856 [jrb]") for a in (1, 20, 39, 58)]
                    + [("sefaria", "Tafsir Rasag, Genesis", "Tafsir al-Torah bi-al-Arabiya, Paris, 1893")],
    "italian": [("zenodo-alto", "14718897/HTRomance-Project/medieval-italian-v1.0.5.zip", "model")],
    "latin": [("zenodo-conll", "3633614/LLCT2, version 1.2.conll", ""), ("zenodo-text", "3360392/D184MB.zip", "D184MB/226.txt"),
              ("zenodo-text", "3360392/D184MB.zip", "D184MB/231.txt"), ("zenodo-text", "3360392/D184MB.zip", "D184MB/237.txt")],
    # held out: other authors, never used in a model, only to make test ciphers
    "test-hebrew": [("file", "inputs/languages/kuzari-part-3.txt", "")],
    "test-aramaic": [("sefaria", "Gittin 67b-77b", "Wikisource Talmud Bavli")],
    "test-judeo-arabic": [("sefaria", "Kuzari 1", "Kitab al Khazari [jrb]"), ("sefaria", "Kuzari 2", "Kitab al Khazari [jrb]")],
    "test-italian": [("zenodo-alto", "14718897/HTRomance-Project/medieval-italian-v1.0.5.zip", "test")],
    "test-latin": [("jsonl", "inputs/latin/sections.jsonl", "")],
}
ITALIAN_TEST = ("bnf-it-583/", "bnf-it-70/")                      # two manuscripts kept out of the model
EXPAND = {"ꝑ": "per", "⁊": " e ", "ꝯ": "con", "ꝙ": "che", "ſ": "s", "ẜ": "ser", "ß": "ss", "ł": "l", "ç": "z", "\u0303": "n",
          "õ": "on", "ã": "an", "ẽ": "en", "ĩ": "in", "ũ": "un", "ñ": "nn"}
HEBREW_SCRIPT = {"hebrew", "aramaic", "judeo-arabic"}


def get(url):
    for wait in (1, 3, 9, 27, 0):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return r.read()
        except OSError:
            if not wait:
                raise
            time.sleep(wait)


def flatten(item):
    if isinstance(item, list):
        return " ".join(flatten(x) for x in item)
    if isinstance(item, dict):
        return " ".join(flatten(x) for x in item.values())
    return item or ""


def raw_text(kind, ref, edition):
    if kind == "file":
        return (ROOT / ref).read_text(encoding="utf-8")
    if kind == "jsonl":
        return " ".join(json.loads(line)["words"] for line in (ROOT / ref).read_text(encoding="utf-8").splitlines())
    if kind == "sefaria":
        url = "https://www.sefaria.org/api/v3/texts/" + urllib.parse.quote(ref) + "?version=" + urllib.parse.quote(f"{'arabic' if '[jrb]' in edition else 'hebrew'}|{edition}")
        found = json.loads(get(url)).get("versions")
        if not found:
            raise SystemExit(f"Sefaria has no '{edition}' for {ref}")
        return re.sub(r"<[^>]+>|&\w+;", " ", flatten(found[0]["text"]))
    record, name = ref.split("/", 1)
    data = get(f"https://zenodo.org/api/records/{record}/files/{urllib.parse.quote(name)}/content")
    if kind == "zenodo-conll":                                  # one word per line, form in column 2
        rows = (line.split("\t") for line in data.decode("utf-8").splitlines())
        return " ".join(r[1] for r in rows if len(r) > 3)
    archive = zipfile.ZipFile(io.BytesIO(data))
    if kind == "zenodo-text":
        text = archive.read(edition).decode("utf-8", "replace")
        start, end = re.search(r"START OF TH[^\n]*\n", text), re.search(r"END OF TH", text)
        return text[start.end() if start else 0:end.start() if end else len(text)]
    lines = []                                                   # ALTO transcriptions of manuscript pages
    for name in sorted(archive.namelist()):
        if name.endswith(".xml") and "chocomufin" not in name and "METS" not in name:
            if any(m in name for m in ITALIAN_TEST) == (edition == "test"):
                lines += [html.unescape(x) for x in re.findall(r'CONTENT="([^"]*)"', archive.read(name).decode("utf-8"))]
    text = "\n".join(lines)
    text = re.sub(r"[-=¬]\n", "", text)
    for sign, letters in EXPAND.items():
        text = text.replace(sign, letters)
    return text


def hebrew_words(text):
    text = re.sub("[\u0591-\u05c7]", "", text)
    text = re.sub(r"\([^()]*\)|\[[^\[\]]*\]", " ", text)           # references and variants
    text = re.sub("""["'״׳]""", "", text).translate(FINALS)
    return re.findall(f"[{HEBREW}]+", text)


def latin_words(text):
    import unicodedata
    text = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))
    text = text.replace("æ", "ae").replace("œ", "oe").replace("’", " ").replace("'", " ")
    text = text.replace("j", "i").replace("v", "u").replace("w", "uu").replace("k", "c")
    return [w for w in re.findall(r"[a-z]+", text)]


def main():
    for name in sys.argv[1:] or SOURCES:
        script = name.removeprefix("test-")
        words = []
        for kind, ref, edition in SOURCES[name]:
            text = raw_text(kind, ref, edition)
            got = (hebrew_words if script in HEBREW_SCRIPT else latin_words)(text)[:LIMIT]
            print(f"{name:18} {len(got):7}  {ref}", flush=True)
            words += got
        with gzip.GzipFile(HERE / f"{name}.txt.gz", "wb", mtime=0) as f:
            f.write((" ".join(words) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
