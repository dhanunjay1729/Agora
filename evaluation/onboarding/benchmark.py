"""Known-passage retrieval checks on a local pilot. No hosted calls."""

import json
from pathlib import Path

from agora.experimental import search

# URL substring and one-based paragraph in selected.json, chosen before ranking.
CASES = [
    ("How did NASA contribute to the success of SpaceX?", "cnbc.com", 5),
    ("Why open source the patents?", "cnbc.com", 14),
    ("What is the goal of reusable rockets?", "cnbc.com", 2),
    ("What components did the robot need designed from scratch?", "cheekypint", 139),
    ("What must TeraFab manufacture?", "cheekypint", 273),
    ("Why prefer the term engineer to researcher?", "cheekypint", 100),
    ("Why does building physical products take longer than software?", "elonmuskarchive", 4),
    ("Is electricity a bottleneck for AI?", "elonmuskarchive", 5),
]


def benchmark(folder):
    records = []
    for method in ("bm25", "dense", "hybrid"):
        ranks = []
        for question, host, paragraph in CASES:
            hits = search(folder, "musk", "unverified", question, method, 3)
            assert all(h["role"] == "unverified" and h["approved"] is False for h in hits)
            rank = next(
                (
                    i
                    for i, h in enumerate(hits, 1)
                    if host in h["url"] and h["paragraph"] == paragraph
                ),
                None,
            )
            ranks.append(rank)
            records.append(
                dict(
                    method=method,
                    question=question,
                    rank=rank,
                    results=[(h["url"], h["paragraph"], h["score"]) for h in hits],
                )
            )
        print(method, ranks, flush=True)
    return records


if __name__ == "__main__":
    root = Path(".data")
    (root / "musk668" / "rankings.json").write_text(json.dumps(benchmark(root), indent=2))
