"""Reproduce delivery, provider time and spend from saved Phase 7 call records."""

import json
from statistics import median

from evaluation.reasoning.stages import OUTPUT

RUNS = ("profile", "voice", "strict", "repeat", "dialogue", "transcript", "final_trial")


def records(name):
    return list(map(json.loads, OUTPUT.with_name(f"{name}.jsonl").read_text().splitlines()))


def metrics(rows):
    return dict(
        count=len(rows),
        delivered=sum(bool(r["claims"]) for r in rows),
        calls=sum(len(r["calls"]) for r in rows),
        median_ms=median(sum(c["ms"] for c in r["calls"]) for r in rows),
        nano_usd=sum(c["cost"] for r in rows for c in r["calls"]),
    )


if __name__ == "__main__":
    total = 0
    for name in RUNS:
        rows = records(name)
        result = metrics(rows)
        print(name, result)
        total += result["nano_usd"]
    for variant in ("standard", "voice", "probe"):
        print(variant, metrics([r for r in records("final_trial") if r["variant"] == variant]))
    print(f"7.5–7.8 total USD {total / 1e9:.9f}")
