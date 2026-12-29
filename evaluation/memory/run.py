"""Offline paired retrieval experiment using the frozen five-person pilot."""

import csv
import json
from pathlib import Path

from agora.dense import Encoder, dense_search, unpack
from agora.depth import evidence
from agora.lexical import search_scope
from agora.pilot import DATA, ROOT, digest, questions
from agora.storage import read_index

HERE = Path(__file__).parent


def fixtures():
    with (HERE / "cases.tsv").open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    cases = {r["id"]: r for r in rows}
    if len(rows) != len(cases) or cases.keys() != {q["id"] for q in questions()}:
        raise ValueError("Expected one conversation per pilot question")
    return cases


def variants(case, standalone):
    raw = case["followup"] if case["followup"] != "-" else standalone
    return {"raw": raw, "concat": case["previous"] + " " + raw, "oracle": standalone}


def summarize(results):
    summary = {}
    for group in ("followup", "switch"):
        rows = [r for r in results.values() if r["group"] == group]
        counts = {"n": len(rows)}
        for method in ("raw", "concat", "oracle"):
            counts[method] = sum(r["hit"][method] for r in rows)
        counts["concat_gains"] = sum(r["hit"]["concat"] and not r["hit"]["raw"] for r in rows)
        counts["concat_losses"] = sum(r["hit"]["raw"] and not r["hit"]["concat"] for r in rows)
        summary[group] = counts
    return summary


def run():
    pilot = json.loads((ROOT / "runs.json").read_text())
    cases = fixtures()
    targets, _ = evidence()
    if digest(questions()) != pilot["questions"]:
        raise ValueError("Pilot questions changed")
    model = Encoder(DATA, key="e5")
    results = {}
    for person, expected in pilot["corpus"].items():
        meta, rows = read_index(DATA, person=person, dense=True)
        rows = search_scope(rows)
        fingerprint = digest(
            [(r["id"], r["source_id"], r["paragraph"], r["word_start"], r["text"]) for r in rows]
        )
        if fingerprint != expected or meta["encoder"] != pilot["encoder"]:
            raise ValueError(f"Pilot index changed for {person}")
        matrix = unpack(rows)
        for q in questions():
            if q["person"] != person:
                continue
            key = q["id"]
            case = cases[key]
            ranks = {}
            for method, query in variants(case, q["question"]).items():
                ranks[method] = [r["id"] for r in dense_search(rows, matrix, model, query, 3)]
            if ranks["oracle"] != pilot["runs"][key]["e5"] or not targets[key]:
                raise ValueError(f"Cannot reproduce pilot for {key}")
            results[key] = {
                "group": "switch" if case["followup"] == "-" else "followup",
                "top3": ranks,
                "hit": {m: bool(targets[key].intersection(ids)) for m, ids in ranks.items()},
            }
    if results.keys() != cases.keys():
        raise ValueError("Incomplete benchmark")
    return {"fixtures": digest(cases), "summary": summarize(results), "cases": results}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
