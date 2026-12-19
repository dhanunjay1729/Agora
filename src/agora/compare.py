"""Replay the original five practice questions. Run with python -m agora.compare."""

import json
from pathlib import Path
from statistics import median
from time import perf_counter

from agora.dense import MiniLM, dense_search, unpack
from agora.retrieval import search
from agora.storage import read_index

CASES = [
    ("Why fear death?", 56),
    ("Why dread mortality?", 56),
    ("What is an unexamined life?", 68),
    ("Why a gadfly?", 58),
    ("Who asked the oracle?", 6),
]


def main():
    data = Path(".data")
    meta, rows = read_index(data, dense=True)
    matrix = unpack(rows)
    model = MiniLM(data)
    methods = {
        "bm25": lambda q: search(rows, q),
        "dense": lambda q: dense_search(rows, matrix, model, q),
    }
    report = {"source": meta, "cases": [], "median_ms": {}}
    timings = {key: [] for key in methods}
    for run in methods.values():
        run("warm up")
    for q, target in CASES:
        case = {"question": q, "target": target}
        for name, run in methods.items():
            for _ in range(3):
                start = perf_counter()
                hits = run(q)
                timings[name].append((perf_counter() - start) * 1000)
            case[name] = [{k: r[k] for k in ("id", "paragraph", "score")} for r in hits]
        report["cases"].append(case)
    for name, times in timings.items():
        report["median_ms"][name] = round(median(times), 2)
        hits = sum(any(r["paragraph"] == c["target"] for r in c[name]) for c in report["cases"])
        print(name, "Hit@3", hits, "/", len(CASES), "median ms", report["median_ms"][name])
    (data / "comparison.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
