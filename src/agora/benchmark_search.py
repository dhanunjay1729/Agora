"""Time successive retrieval changes on identical, warm personality scopes."""

import json
import subprocess
import sys
from collections import defaultdict
from time import perf_counter

import numpy as np

from agora.dense import Encoder, unpack
from agora.hybrid import hybrid_search
from agora.lexical import indexed, search_scope
from agora.pilot import DATA, ROOT, digest, questions
from agora.retrieval import search
from agora.storage import read_index


def summarize(samples):
    return {
        k: dict(
            median_ms=round(float(np.median(v)), 3),
            p95_ms=round(float(np.percentile(v, 95)), 3),
            samples=len(v),
        )
        for k, v in samples.items()
    }


def run(compare_parallel=False):
    baseline = json.loads((ROOT / "runs.json").read_text())
    cases = questions()
    model = Encoder(DATA, key="e5")
    if digest(cases) != baseline["questions"] or model.version != baseline["encoder"]:
        raise ValueError("Questions or encoder changed")
    model.query("warm up")
    samples = defaultdict(list)
    for person, expected in baseline["corpus"].items():
        meta, rows = read_index(DATA, person=person, dense=True)
        rows = search_scope(rows)
        matrix = unpack(rows)
        actual = digest(
            [(r["id"], r["source_id"], r["paragraph"], r["word_start"], r["text"]) for r in rows]
        )
        if actual != expected or meta["encoder"] != model.version:
            raise ValueError("Corpus changed")
        fast = indexed(DATA, meta, person)
        if fast is search:
            raise ValueError("Run agora lexical before benchmarking")
        for j, c in enumerate(c for c in cases if c["person"] == person):
            q = c["question"]

            def measure(name, fn, *args, **kwargs):
                start = perf_counter()
                result = fn(*args, **kwargs)
                samples[name].append((perf_counter() - start) * 1000)
                return result

            if compare_parallel:
                args = (rows, matrix, model, q)
                for repeat in range(4):
                    runs = []
                    for parallel in (False, True) if (j + repeat) % 2 == 0 else (True, False):
                        name = "parallel" if parallel else "sequential"
                        runs.append(
                            measure(name, hybrid_search, *args, lexical=fast, parallel=parallel)
                        )
                    if (
                        runs[0] != runs[1]
                        or [h["id"] for h in runs[0]] != baseline["runs"][c["id"]]["hybrid"]
                    ):
                        raise ValueError("Parallel search changed ranking")
                continue
            original = measure("bm25_baseline", search, rows, q, 10)
            matches = measure("bm25_indexed", fast, rows, q, 10)
            if matches != original:
                raise ValueError(f"BM25 mismatch for {c['id']}")
            args = (rows, matrix, model, q)
            reference = measure("hybrid_baseline", hybrid_search, *args)
            optimized = measure("hybrid_indexed", hybrid_search, *args, lexical=fast)
            if (
                reference != optimized
                or [r["id"] for r in reference] != baseline["runs"][c["id"]]["hybrid"]
            ):
                raise ValueError(f"Hybrid mismatch for {c['id']}")
    return summarize(samples)


def cold_cli():
    """Include startup and SQLite reads with and without the indexed lookup."""
    cases = [c for c in questions() if c["id"][1:] in ("01", "02")]
    results = []
    for j, c in enumerate(cases):
        row = {"id": c["id"]}
        hits = None
        for variant in ("before", "after") if j % 2 == 0 else ("after", "before"):
            code = "from agora import cli;from agora.retrieval import search;"
            if variant == "before":
                code += "cli.indexed=lambda *args:search;"
            start = perf_counter()
            result = json.loads(
                subprocess.check_output(
                    [
                        sys.executable,
                        "-c",
                        code + "raise SystemExit(cli.main())",
                        "search",
                        c["question"],
                        "--person",
                        c["person"],
                        "--json",
                    ]
                )
            )
            row[variant] = round(1000 * (perf_counter() - start), 2)
            if hits is not None and hits != result["results"]:
                raise ValueError("CLI rankings changed")
            hits = result["results"]
        results.append(row)
    return results


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--parallel", action="store_true")
    mode.add_argument("--cli", action="store_true")
    args = parser.parse_args()
    print(json.dumps(cold_cli() if args.cli else run(args.parallel), indent=2))
