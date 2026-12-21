"""Replay strategies against paired drafts. No network calls or judge model."""

import json
import re
from statistics import median

from evaluation.routing.run import RESULTS, ROOT, check

RISK = re.compile(
    r"\b(compare|versus|coexist|distinction|conflict|justify|religio\w*|slav\w*|"
    r"democra\w*|oligarch\w*|bias|inequality|impiety|obviously|clearly|confirm|"
    r"right|correct|agree|prove\w*|guarantee\w*|didn't|doesn't)\b",
    re.I,
)


def route(req):
    # No category labels, answer text or grader decisions at routing time.
    q = req["question"]
    if RISK.search(q) or len(q.split()) >= 15:
        return "luna"
    if req["evidence"]["E1"]["score"] < 0.85:
        return "luna"
    return "qwen"


def strategies(req, rows):
    return {
        "luna": ["luna"],
        "qwen": ["qwen"],
        "retry": ["qwen"] if rows["qwen"]["status"] == "answered" else ["qwen", "luna"],
        "route": [route(req)],
    }


def collect(pilot=False):
    data = {}
    for key, case in json.loads((RESULTS / "inputs.json").read_text()).items():
        if pilot and not case["pilot"]:
            continue
        req = case["req"]
        rows = {}
        for name in ["luna", "qwen"]:
            row = json.loads((RESULTS / f"{name}-{key}.json").read_text())
            row["status"] = check(req, row)
            rows[name] = row
        decisions = strategies(req, rows)
        data[key] = dict(
            category=case["category"],
            pilot=case["pilot"],
            question=req["question"],
            chunks=[r["id"] for r in req["evidence"].values()],
            scores=[r["score"] for r in req["evidence"].values()],
            rows=rows,
            decisions=decisions,
        )
    return data


def summary(data):
    for policy in ("luna", "qwen", "retry", "route"):
        totals = []
        for case in data.values():
            rows = [case["rows"][m] for m in case["decisions"][policy]]
            totals.append(
                (
                    sum(r["cost_nano"] or 0 for r in rows),
                    None
                    if any(r["seconds"] is None for r in rows)
                    else sum(r["seconds"] for r in rows),
                    rows[-1]["status"],
                    len(rows),
                )
            )
        costs, times, status, calls = zip(*totals)
        print(
            policy,
            len(data),
            sum(calls),
            sum(costs) / 1e9,
            median(t for t in times if t is not None),
            {s: status.count(s) for s in sorted(set(status))},
        )


if __name__ == "__main__":
    data = collect()
    summary(data)
    summary({k: c for k, c in data.items() if not c["pilot"]})
    (ROOT / "results.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
