"""Recheck the saved dialogue evidence against the current index without API calls."""

import json
from collections import Counter
from statistics import median

from agora.ask import context
from agora.chat import citation
from agora.pilot import DATA
from agora.storage import read_index
from evaluation.memory.end_to_end import CAP, CASES, LOG


def records():
    return sorted(
        map(json.loads, LOG.read_text().splitlines()), key=lambda r: (r["person"], r["step"])
    )


def audit(rows):
    expected = {(p, i): text for p, prompts in CASES.items() for i, text in enumerate(prompts, 1)}
    calls = []
    for r in rows:
        if expected.pop((r["person"], r["step"])) != r["message"]:
            raise ValueError("Dialogue changed")
        calls.extend(r["calls"])
        for claim in r.get("claims", []):
            for ref in claim["citations"]:
                if not ref.startswith(f"T{r['turn']}E") or ref not in r["sources"]:
                    raise ValueError("Invalid turn citation")
                if r["sources"][ref]["person_id"] != r["person"]:
                    raise ValueError("Wrong personality")
    cost = sum(c["cost"] for c in calls)
    if cost > CAP or len(calls) > 70:
        raise ValueError("Invalid billing")
    return dict(
        missing=len(expected),
        status=dict(Counter(r.get("status", "error") for r in rows)),
        calls=len(calls),
        settled_nano_usd=cost,
        citations=sum(len(r.get("sources", {})) for r in rows),
        median_ms=median(r["ms"] for r in rows if "ms" in r),
    )


def verify(rows):
    index = {r["id"]: r for r in read_index(DATA)[1]}
    for row in rows:
        for ref, saved in row.get("sources", {}).items():
            passage = index[row["retrieved"][ref]]
            current = context(row["person"], row["message"], [passage])["evidence"]["E1"]
            if citation(current) != saved:
                raise ValueError("Evidence changed")


if __name__ == "__main__":
    rows = records()
    verify(rows)
    print(json.dumps(audit(rows), indent=2))
