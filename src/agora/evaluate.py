"""Compare encoders on the frozen Apology chunks. Run from the repository root."""

import argparse
import csv
import hashlib
import json
import math
import resource
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean
from time import perf_counter

import numpy as np

from agora.dense import MODELS, Encoder
from agora.storage import read_index

ROOT = Path("evaluation")
DATA = Path(".data")
DIGEST = "3ffa2f8378735662eed6c61ad1b1b7ff268e3bc0db5a875e7dd2012042471e85"


def metrics(ids, targets):
    ranks = [r for r, i in enumerate(ids, 1) if i in targets]

    def gain(positions):
        return sum(1 / math.log2(r + 1) for r in positions if r <= 10)

    return {
        "mrr": 1 / ranks[0] if ranks else 0,
        "hit3": int(bool(ranks and ranks[0] <= 3)),
        "recall5": sum(r <= 5 for r in ranks) / len(targets),
        "ndcg10": gain(ranks) / gain(range(1, len(targets) + 1)),
    }


def corpus():
    _, rows = read_index(DATA, source_id="apology")
    items = [(r["id"], r["text"]) for r in rows]
    if hashlib.sha256(json.dumps(items).encode()).hexdigest() != DIGEST:
        raise ValueError("Chunk snapshot differs. Rebuild the original MiniLM index first.")
    return items


def worker(key, mode, download):
    items = corpus()
    ids = np.array([i for i, _ in items])
    cases = list(csv.DictReader((ROOT / "questions.tsv").read_text().splitlines(), delimiter="\t"))
    model = Encoder(DATA, key=key, download=download)
    start = perf_counter()
    matrix = model.encode([t for _, t in items])
    seconds = perf_counter() - start

    def rank(question):
        scores = matrix @ model.query(question)
        return ids[np.argsort(-scores, kind="stable")].tolist()

    if mode == "time":
        rank("warm up")
        times = []
        for c in cases:
            start = perf_counter()
            rank(c["question"])
            times.append((perf_counter() - start) * 1000)
        return dict(
            index_s=round(seconds, 2),
            median_ms=round(float(np.median(times)), 2),
            p95_ms=round(float(np.percentile(times, 95)), 2),
            peak_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
        )
    results = []
    for c in cases:
        if c["split"] != mode:
            continue
        targets = set(map(int, c["chunks"].split(",")))
        if not targets or not targets.issubset(ids.tolist()):
            raise ValueError("Invalid chunk labels")
        order = rank(c["question"])
        results.append(
            dict(
                question=c["question"],
                top10=order[:10],
                first=min(order.index(i) + 1 for i in targets),
                **metrics(order, targets),
            )
        )
    return {
        "version": model.version,
        "scores": {
            k: round(mean(r[k] for r in results), 5) for k in ("mrr", "hit3", "recall5", "ndcg10")
        },
        "cases": results,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["dev", "test", "time"])
    parser.add_argument("--worker", choices=MODELS)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker(args.worker, args.mode, args.download)))
        return

    def run(key):
        cmd = [sys.executable, "-m", "agora.evaluate", args.mode, "--worker", key]
        if args.download:
            cmd.append("--download")
        return json.loads(subprocess.check_output(cmd, text=True))

    with ThreadPoolExecutor(1 if args.mode == "time" else len(MODELS)) as pool:
        report = dict(zip(MODELS, pool.map(run, MODELS), strict=True))
    for key, row in report.items():
        print(key, row.get("scores", row))
    output = {
        "chunks_sha256": DIGEST,
        "labels_sha256": hashlib.sha256((ROOT / "questions.tsv").read_bytes()).hexdigest(),
        "models": report,
    }
    (ROOT / f"{args.mode}.json").write_text(json.dumps(output, indent=2) + "\n")


if __name__ == "__main__":
    main()
