"""Offline E5 to cross-encoder experiment. Keep live search defaults unchanged."""

import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import numpy as np

from agora.dense import Encoder, dense_search, unpack
from agora.encoder_pilot import OUT, passages
from agora.pilot import DATA, ROOT, K, digest, questions, read_labels, score

MODEL = "cross-encoder/ms-marco-MiniLM-L6-v2"
REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
LOCAL = DATA / ("reranker-" + REVISION[:7])
DEST = Path("evaluation/rerank")
SIZE = 20


def rerank(model, q, rows):
    values = np.asarray(
        model.predict([(q, r["text"]) for r in rows], batch_size=16, show_progress_bar=False)
    )
    if values.shape != (len(rows),) or not np.isfinite(values).all():
        raise ValueError("Invalid reranker scores")
    return [rows[i] for i in np.argsort(-values, kind="stable")]


def prior():
    return read_labels(ROOT / "labels.tsv") | read_labels(OUT / "labels.tsv")


def run():
    from sentence_transformers import CrossEncoder

    baseline = json.loads((ROOT / "runs.json").read_text())
    cases = questions()
    if digest(cases) != baseline["questions"]:
        raise ValueError("Changed questions")
    model = Encoder(DATA, key="e5")
    expected = "821d1aa69520101d6e0737f78a042ae25b19e5cb9160701909d10434f4aeb0ae"
    if sha256((LOCAL / "model.safetensors").read_bytes()).hexdigest() != expected:
        raise ValueError("Unexpected cross-encoder weights")
    ce = CrossEncoder(str(LOCAL), device="cpu", local_files_only=True)
    labels = prior()
    review = []
    runs = {}
    times = []
    for person, expected in baseline["corpus"].items():
        rows = passages(person, expected, True)
        matrix = unpack(rows)
        for c in cases:
            if c["person"] != person:
                continue
            qid, q = c["id"], c["question"]
            hits = dense_search(rows, matrix, model, q, SIZE)
            ids = [h["id"] for h in hits]
            if ids[:K] != baseline["runs"][qid]["e5"]:
                raise ValueError("Changed E5 ranking")
            if not runs:
                rerank(ce, q, hits)
            start = perf_counter()
            ranked = rerank(ce, q, hits)[:K]
            times.append((perf_counter() - start) * 1000)
            runs[qid] = {"e5": ids[:K], "reranked": [h["id"] for h in ranked]}
            for r in sorted(ranked, key=lambda r: digest([qid, r["id"]])):
                if (qid, r["id"]) not in labels:
                    review.append((qid, r["id"], q, r["text"]))
        print(person, len(runs), flush=True)
    snapshot = dict(
        model=MODEL,
        revision=REVISION,
        size=SIZE,
        questions=digest(cases),
        corpus=baseline["corpus"],
        runs=runs,
    )
    (DATA / "rerank.json").write_text(json.dumps(snapshot, indent=2) + "\n")
    with (DATA / "rerank.tsv").open("w") as f:
        csv.writer(f, delimiter="\t").writerows(review)
    print(len(review), "new pairs. Median and p95 ms", np.percentile(times, [50, 95]))


def evaluate(snapshot, extra):
    baseline = json.loads((ROOT / "runs.json").read_text())
    if (
        snapshot["corpus"] != baseline["corpus"]
        or snapshot["model"] != MODEL
        or snapshot["revision"] != REVISION
        or snapshot["size"] != SIZE
    ):
        raise ValueError("Reranking snapshot mismatch")
    required = set()
    for qid, runs in snapshot["runs"].items():
        if runs["e5"] != baseline["runs"][qid]["e5"]:
            raise ValueError("Changed E5 baseline")
        required.update((qid, i) for ids in runs.values() for i in ids)
    existing = prior()
    if required - existing.keys() != extra.keys():
        raise ValueError("Incomplete or conflicting reranker judgments")
    labels = existing | extra
    return score(snapshot, questions(), {p: labels[p] for p in required})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Generate a local review pool")
    if parser.parse_args().run:
        run()
    else:
        snapshot = json.loads((DEST / "runs.json").read_text())
        print(json.dumps(evaluate(snapshot, read_labels(DEST / "labels.tsv")), indent=2))
