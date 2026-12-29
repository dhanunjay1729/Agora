"""Aggregate full and partial delivery separately, retaining individual failures."""

import json
from collections import Counter
from statistics import median

from evaluation.reasoning.repeat import LOG


def summarize(rows):
    summary = {}
    for variant in ("strict", "focused"):
        arm = [r for r in rows if r["variant"] == variant]
        counts = Counter(r["status"] for r in arm)
        keys = {r["key"] for r in arm}
        summary[variant] = dict(
            statuses=dict(counts),
            delivered=sum(bool(r["claims"]) for r in arm),
            consistent=sum(all(r["claims"] for r in arm if r["key"] == key) for key in keys),
            median_ms=median(sum(c["ms"] for c in r["calls"]) for r in arm),
            cost_nano_usd=sum(c["cost"] for r in arm for c in r["calls"]),
        )
    return summary


if __name__ == "__main__":
    rows = list(map(json.loads, LOG.read_text().splitlines()))
    print(json.dumps(summarize(rows), indent=2))
    for row in rows:
        if row["status"] != "answered":
            print(row["variant"], row["key"], row["repeat"], row["status"], row.get("error", ""))
            for check in row.get("checks", []):
                print(check["support"], check["role"], check["reason"])
