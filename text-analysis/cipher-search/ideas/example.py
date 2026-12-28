"""Example idea: the frequent opening "qo" is a meaningless flourish.

Copy this file to start a new idea. See ideas/README.md.
"""
import re

SIGN = re.compile(r"c[tkpf]h|ch|sh|i+[nrlm]?|[a-z]")


def no_qo(counts, rng, arg):
    return {w: SIGN.findall(w[2:] if w.startswith("qo") and len(w) > 2 else w) for w in counts}


UNITS = {"no-qo": no_qo}
READERS = [{"units": "no-qo"}, {"units": "no-qo", "spaces": "ignored"}]
LANGUAGES = ["hebrew", "aramaic", "latin"]
