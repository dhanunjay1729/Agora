"""Offline diagnostic only. Check redundant names in already person-scoped E5 search."""

import json
import re

from agora.dense import Encoder, dense_search, unpack
from agora.encoder_pilot import passages
from agora.pilot import DATA, ROOT
from evaluation.memory.retrieval import queries

NAMES = {
    "karpathy": r"(?:Andrej )?Karpathy",
    "aurelius": r"Marcus(?: Aurelius)?",
    "graham": r"(?:Paul )?Graham",
    "socrates": r"Socrates",
    "tyson": r"(?:Neil deGrasse )?Tyson",
}


def strip_name(person, query):
    pattern = r"\b" + NAMES[person] + r"\b(?:['’]s)?"
    return " ".join(re.sub(pattern, "", query, flags=re.I).split())


def run():
    pilot = json.loads((ROOT / "runs.json").read_text())
    model = Encoder(DATA, key="e5")
    results = {}
    cases = queries()
    for person, fingerprint in pilot["corpus"].items():
        rows = passages(person, fingerprint, True)
        matrix = unpack(rows)
        for key, (query, baseline) in cases.items():
            if key[:-1] != person:
                continue
            stripped = strip_name(person, query)
            if stripped != query:
                hits = dense_search(rows, matrix, model, stripped, 20)
                results[key] = {"query": stripped, "ids": [r["id"] for r in hits]}
    return results


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
