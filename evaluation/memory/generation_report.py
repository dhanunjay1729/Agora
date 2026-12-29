"""Offline masked inspection and paired scoring for 6.7.8b."""

import json
import sys
from collections import Counter
from statistics import median

from agora.pilot import DATA, digest
from agora.storage import read_index
from evaluation.memory.generation_compare import CAP, HERE, LOG, METHODS, requests

GRADES = HERE / "generation_grades.json"


def load():
    jobs = {(k, m): q for k, m, q in requests()}
    grouped = {}
    for line in LOG.read_text().splitlines():
        row = json.loads(line)
        key, method = row["key"], row["method"]
        request = jobs.pop((key, method))
        if digest(request) != row["inputs"]:
            raise ValueError("Changed request")
        if "error" not in row:
            refs = {r for c in row["claims"] for r in c["citations"]}
            if {r: request["evidence"][r]["id"] for r in refs} != row["sources"]:
                raise ValueError("Wrong citation")
        grouped.setdefault(key, []).append(row)
    if jobs:
        raise ValueError("Incomplete evaluation")
    return masked_order(grouped)


def masked_order(grouped):
    return {
        k: sorted(grouped[k], key=lambda r: digest([k, r["inputs"], r["method"]]))
        for k in sorted(grouped)
    }


def masked(groups):
    for key, rows in groups.items():
        print(key)
        for label, row in zip("ABC", rows, strict=True):
            print(
                label,
                row.get("status", "error"),
                " ".join(
                    f"{c['kind'][0]} {c['text']} {[row['sources'][r] for r in c['citations']]}"
                    for c in row.get("claims", [])
                ),
            )


def score(groups, grades):
    if groups.keys() != grades.keys():
        raise ValueError("Incomplete scoring")
    report = {}
    for method in METHODS:
        results = {}
        rows = []
        for key, variants in groups.items():
            for row, grade in zip(variants, grades[key], strict=True):
                if row["method"] != method:
                    continue
                valid = "E" if "error" in row else ("PLM" if row["claims"] else "A")
                if grade not in valid:
                    raise ValueError(f"Invalid grade for {key}")
                results[key] = grade
                rows.append(row)
        calls = [c for r in rows for c in r["calls"]]
        passed = {k for k, v in results.items() if v == "P"}
        if method == METHODS[0]:
            base = passed
        report[method] = dict(
            grades=dict(Counter(results.values())),
            gained=sorted(passed - base),
            lost=sorted(base - passed),
            calls=len(calls),
            cost=sum(c["cost"] for c in calls),
            median_ms=median(sum(c["ms"] for c in r["calls"]) for r in rows),
            inputs=sum(c["usage"].get("prompt_tokens", 0) for c in calls),
            extra_cited=sum(
                any(int(ref.split("E")[-1]) > 3 for ref in r.get("sources", {})) for r in rows
            ),
            results=results,
        )
    if sum(v["cost"] for v in report.values()) > CAP:
        raise ValueError("Cap exceeded")
    return report


if __name__ == "__main__":
    groups = load()
    if sys.argv[1:] == ["--masked"]:
        masked(groups)
    elif sys.argv[1:] == ["--sources"]:
        ids = {i for rows in groups.values() for r in rows for i in r.get("sources", {}).values()}
        for r in read_index(DATA)[1]:
            if r["id"] in ids:
                print(r["id"], r["text"])
    else:
        print(json.dumps(score(groups, json.loads(GRADES.read_text())), indent=2))
