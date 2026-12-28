"""The long search. Safe to stop at any time (Ctrl-C, a crash, a reboot) and start again.

    python search.py selftest                 prove the filter on texts with known answers (run this first)
    python search.py run [--hours 72] [--workers 4]
    python search.py status                   what has been tried, and the best so far
    python search.py examine '<reader json>' <language>     the full filter on one idea
    python search.py show '<reader json>' <language>        print the text a key gives, to look at by eye

Everything goes into results/ as one line of JSON per test. A line once written is never changed.
"""
import argparse
import json
import os
import random
import signal
import sys
import time
import traceback
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import judge    # noqa: E402
import readers  # noqa: E402

RESULTS = HERE / "results"
SCREENS = RESULTS / "screens.jsonl"
EXAMS = RESULTS / "examinations.jsonl"
SELFTEST = RESULTS / "selftest.jsonl"
PROMISING = 0.25                 # a screen at or above this goes on to the full filter
VERSION = 1                      # raise only when judge.py or engine.py change how scores are made


def ident(reader, language, source="voynich"):
    return json.dumps([{k: reader[k] for k in sorted(reader)}, language, source, VERSION], sort_keys=True)


def lines(path):
    if not path.exists():
        return []
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:            # a line cut short by a crash
                pass
    return out


def write(path, row):
    path.parent.mkdir(exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False, default=float) + "\n")
        f.flush()
        os.fsync(f.fileno())


def short(reader):
    return {k: v for k, v in reader.items() if v != readers.DEFAULT[k]} or {"plain": True}


# ---------- what to try next ----------
def neighbours(reader, language):
    """Ideas one step away from a promising one, including the mixtures that contain its language."""
    out = []
    for k, options in readers.GRID.items():
        for v in options:
            if v != reader[k]:
                r = {**reader, k: v}
                if readers.sensible(r):
                    out.append((r, language))
    base = language.partition("/")[0]
    for other in readers.LANGUAGES:
        if other != language and (base in other.split("+") or other.partition("/")[0] in base.split("+")):
            out.append((reader, other))
    for seed in range(1, 6):
        out.append(({**reader, "seed": seed}, language))
    return out


def plan(done, promising):
    """Endless list of (reader, language): follow-ups first, then ideas/, then the grid, then random wandering."""
    readers.plugins()
    for row in promising:
        for r, lang in neighbours(row["reader"], row["language"]):
            yield r, lang
    for module in readers.PLUGINS.values():
        for r in getattr(module, "READERS", []):
            for lang in getattr(module, "LANGUAGES", readers.LANGUAGES):
                yield {**readers.DEFAULT, **r}, lang
    for r in readers.grid():
        for lang in readers.LANGUAGES:
            yield r, lang
    n = 0
    while True:
        n += 1
        r = readers.wander(n)
        yield r, random.Random(n).choice(readers.LANGUAGES)


# ---------- work done in the worker processes ----------
def screen_job(args):
    reader, language = args
    start = time.time()
    try:
        out = judge.screen(reader, language)
    except Exception as e:                          # a broken idea must not stop the search
        out = {"verdict": "error", "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-800:]}
    return {"id": ident(reader, language), "reader": reader, "language": language, **out,
            "seconds": round(time.time() - start, 1), "at": time.strftime("%Y-%m-%d %H:%M:%S")}


def exam_job(args):
    reader, language, source = args
    start = time.time()
    try:
        out = judge.examine(reader, language, source)
    except Exception as e:
        out = {"verdict": "error", "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-800:]}
    return {"id": ident(reader, language, source), "reader": reader, "language": language, "source": source, **out,
            "seconds": round(time.time() - start, 1), "at": time.strftime("%Y-%m-%d %H:%M:%S")}


def quiet():
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    os.environ.setdefault("NUMBA_NUM_THREADS", "1")


# ---------- commands ----------
def run(args):
    if not any(r.get("verdict") == "pass" for r in lines(SELFTEST)) and not args.skip_selftest:
        sys.exit("Run 'python search.py selftest' first, and look at its result.")
    stop_at = time.time() + args.hours * 3600 if args.hours else float("inf")
    screens, exams = lines(SCREENS), lines(EXAMS)
    done = {r["id"] for r in screens if r["verdict"] != "error"}     # errors are tried again after a fix
    examined = {r["id"] for r in exams}
    promising = [r for r in screens if r.get("progress", -9) >= PROMISING]
    print(f"{len(done)} screens and {len(examined)} examinations already done. Results go to {RESULTS}.", flush=True)
    pending, waiting = plan(done, promising), set()
    with Pool(args.workers, initializer=quiet, maxtasksperchild=200) as pool:
        work = []
        try:
            while time.time() < stop_at:
                # keep every worker busy, full examinations first
                for row in promising:
                    if ident(row["reader"], row["language"]) not in examined and len(work) < 2 * args.workers:
                        examined.add(ident(row["reader"], row["language"]))
                        work.append(("exam", pool.apply_async(exam_job, ((row["reader"], row["language"], "voynich"),))))
                while len(work) < 2 * args.workers:
                    reader, language = next(pending)
                    key = ident(reader, language)
                    if key in done or key in waiting:
                        continue
                    waiting.add(key)
                    work.append(("screen", pool.apply_async(screen_job, ((reader, language),))))
                time.sleep(0.5)
                for item in [w for w in work if w[1].ready()]:
                    work.remove(item)
                    kind, result = item[0], item[1].get()
                    if kind == "screen":
                        write(SCREENS, result)
                        done.add(result["id"])
                        if result.get("progress", -9) >= PROMISING:
                            promising.append(result)
                            pending = plan(done, [result])          # follow it up at once, then carry on
                        print(f"screen {result['verdict']:8} {result.get('progress', '')!s:7} {result['language']:28} {short(result['reader'])}", flush=True)
                    else:
                        write(EXAMS, result)
                        print(f"EXAM   {result['verdict']:9} {result.get('progress', '')!s:7} {result['language']:28} {short(result['reader'])} "
                              f"{result.get('passed', {})}", flush=True)
                        if result["verdict"] == "CANDIDATE":
                            print("\n*** A CANDIDATE passed every test, sealed pages included. Stop and read GROK.md, 'If something passes'. ***\n", flush=True)
        except KeyboardInterrupt:
            print("Stopping. Unfinished tests will be redone next time.", flush=True)
            pool.terminate()


SELF = [  # (source, reader, language, should it pass?)  None = a known blind spot of the key search: reported, not required
    ("verbose-hebrew", {"units": "merged:80"}, "hebrew", True),
    ("nulls-aramaic", {"units": "merged:80", "nulls": 1}, "aramaic", True),
    ("period-hebrew", {"units": "merged:80", "state": "word2"}, "hebrew", True),
    ("pairs-judeo-arabic", {"units": "halves", "spaces": "ignored"}, "judeo-arabic", None),
    ("naibbe", {"units": "halves:200", "spaces": "ignored"}, "latin", True),
    ("verbose-italian", {"units": "merged:80"}, "italian", True),
    ("verbose-latin", {"units": "merged:80"}, "hebrew", False),        # right cipher, wrong language
    ("verbose-hebrew", {"units": "joined"}, "hebrew", False),          # right language, wrong reader
    ("copying", {"units": "halves:200", "spaces": "ignored"}, "latin", False),
    ("copying", {"units": "merged:80"}, "hebrew+aramaic", False),
    ("fake 77 of voynich", {"units": "merged:40"}, "hebrew", False),
    ("fake 78 of voynich", {"units": "halves:200", "spaces": "ignored"}, "aramaic", False),
]


def selftest(args):
    chosen = [row for row in SELF if not args.only or row[0] in args.only.split(",")]
    jobs = [({**readers.DEFAULT, **r}, lang, src) for src, r, lang, _ in chosen]
    good = True
    with Pool(args.workers, initializer=quiet) as pool:
        for (src, _, _, expect), row in zip(chosen, pool.imap(exam_job, jobs)):
            ok = (row["verdict"] == "CANDIDATE") == bool(expect) and expect is not None
            good &= ok or expect is None
            row["expected"] = {True: "pass", False: "fail", None: "blind spot"}[expect]
            write(SELFTEST, {**row, "verdict_ok": ok})
            mark = "gap" if expect is None else "ok " if ok else "BAD"
            print(f"{mark} {src:22} {row['language']:16} {row['verdict']:9} progress {row.get('progress')}  "
                  f"{row.get('passed', {})}", flush=True)
    if args.only:
        print("\nPartial self-test: run it in full before searching.")
        return
    write(SELFTEST, {"verdict": "pass" if good else "fail", "at": time.strftime("%Y-%m-%d %H:%M:%S"), "version": VERSION})
    print("\nThe filter " + ("WORKS: every known answer came out right." if good else "FAILED on a known answer. Fix that before searching."))


def status(args):
    screens, exams = lines(SCREENS), lines(EXAMS)
    print(f"{len(screens)} screens, {len(exams)} full examinations.")
    print("Screens by verdict:", dict(Counter(r["verdict"] for r in screens)))
    seen = [r for r in screens if "progress" in r]
    print(f"\nBest {args.top} screens (progress: 0 = like chance, 1 = like a real hidden message):")
    for r in sorted(seen, key=lambda r: -r["progress"])[:args.top]:
        print(f"  {r['progress']:6.3f}  {r['language']:28} {short(r['reader'])}")
    by = Counter()
    for r in seen:
        by[r["language"]] = max(by[r["language"]], r["progress"])
    print("\nBest progress per language:", {k: round(v, 3) for k, v in by.most_common()})
    for r in exams:
        print(f"\nEXAM {r['verdict']}: {r['language']} {short(r['reader'])} progress {r.get('progress')} sealed {r.get('sealed')} {r.get('passed')}")
    errors = [r for r in screens if r["verdict"] == "error"]
    if errors:
        print(f"\n{len(errors)} errors. Latest: {errors[-1]['error']}")


def show(args):
    import numpy as np
    reader = {**readers.DEFAULT, **json.loads(args.reader)}
    tag = tuple(sorted(reader.items()))
    real = judge.reading(args.source, tag)
    m = judge.model(args.language, reader["spaces"] != "ignored")
    key, _ = judge.learn(real, "a", m, reader, judge.steps_for(real, 1500), 0, 6, None)
    letters = m.alphabet + " "
    for half in "ab":
        text = real.stream(half)[:args.signs]
        print(f"--- half {half} ---\n" + "".join(letters[key[u]] if key[u] >= 0 else "·" for u in text))
    print("--- key ---")
    for x, k in sorted(zip(real.signs, key[:len(real.signs)]), key=lambda t: t[1]):
        print(f"{x!s:>14} -> {letters[k] if k >= 0 else '(nothing)'}")


def examine_cmd(args):
    reader = {**readers.DEFAULT, **json.loads(args.reader)}
    row = exam_job((reader, args.language, args.source))
    write(EXAMS, row)
    print(json.dumps({k: v for k, v in row.items() if k != "key"}, indent=1, default=float))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--hours", type=float, default=0, help="stop after this long (0 = never)")
    r.add_argument("--workers", type=int, default=os.cpu_count())
    r.add_argument("--skip-selftest", action="store_true")
    r.set_defaults(go=run)
    s = sub.add_parser("selftest")
    s.add_argument("--workers", type=int, default=os.cpu_count())
    s.add_argument("--only", default="", help="comma-separated sources, for a quick partial check")
    s.set_defaults(go=selftest)
    s = sub.add_parser("status")
    s.add_argument("--top", type=int, default=25)
    s.set_defaults(go=status)
    for name, go in (("show", show), ("examine", examine_cmd)):
        s = sub.add_parser(name)
        s.add_argument("reader", help='JSON, e.g. \'{"units": "halves:200", "spaces": "ignored"}\'')
        s.add_argument("language")
        s.add_argument("--source", default="voynich", help="voynich, or a control text such as verbose-hebrew")
        s.add_argument("--signs", type=int, default=600)
        s.set_defaults(go=go)
    args = p.parse_args()
    args.go(args)


if __name__ == "__main__":
    main()
