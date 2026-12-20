"""Blind top-three passage evaluation for personality-scoped search."""

import csv
import json
from hashlib import sha256
from itertools import combinations
from pathlib import Path

from agora.cli import search_scope
from agora.dense import Encoder, dense_search, unpack, version_for
from agora.hybrid import DEPTH, fuse
from agora.retrieval import search
from agora.storage import read_index

ROOT = Path("evaluation/pilot")
DATA = Path(".data")
K = 3


def questions():
    with (ROOT / "questions.tsv").open() as f:
        cases = list(csv.DictReader(f, delimiter="\t"))
    if len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Duplicate question ID")
    return cases


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def generate():
    cases = questions()
    model = Encoder(DATA, key="e5")
    runs = {}
    fingerprints = {}
    pool = []
    for person in sorted({c["person"] for c in cases}):
        meta, rows = read_index(DATA, person=person, dense=True)
        if meta["encoder"] != version_for("e5"):
            raise ValueError("Rebuild with E5")
        rows = search_scope(rows)
        matrix = unpack(rows)
        fingerprints[person] = digest(
            [(r["id"], r["source_id"], r["paragraph"], r["word_start"], r["text"]) for r in rows]
        )
        texts = {r["id"]: r["text"] for r in rows}
        for c in cases:
            if c["person"] != person:
                continue
            q = c["question"]
            key = c["id"]
            lexical = search(rows, q, DEPTH)
            dense = dense_search(rows, matrix, model, q, DEPTH)
            lists = {"bm25": lexical, "e5": dense, "hybrid": fuse(lexical, dense)}
            runs[key] = {k: [r["id"] for r in hits[:K]] for k, hits in lists.items()}
            for i in sorted(set().union(*runs[key].values()), key=lambda i: digest([key, i])):
                pool.append([key, i, q, texts[i]])
    return dict(
        encoder=model.version, questions=digest(cases), corpus=fingerprints, runs=runs
    ), pool


def read_labels(path):
    labels = {}
    with path.open() as f:
        for row in csv.DictReader(f, delimiter="\t"):
            key = (row["id"], int(row["chunk"]))
            if key in labels or row["supports"] not in {"0", "1"}:
                raise ValueError(f"Duplicate or invalid judgment: {key}")
            labels[key] = int(row["supports"])
    return labels


def score(snapshot, cases, labels):
    if snapshot["questions"] != digest(cases):
        raise ValueError("Question set changed")
    people = {c["id"]: c["person"] for c in cases}
    runs = snapshot["runs"]
    if not runs or set(runs) != set(people):
        raise ValueError("Question coverage mismatch")
    methods = set(next(iter(runs.values())))
    if not methods:
        raise ValueError("Empty runs")
    results = {}
    for qid, rankings in runs.items():
        if set(rankings) != methods:
            raise ValueError("Missing method")
        results[qid] = {}
        for method, ids in rankings.items():
            if len(ids) != K or len(set(ids)) != K:
                raise ValueError(f"Expected {K} distinct results for {qid}")
            missing = [i for i in ids if (qid, i) not in labels]
            if missing:
                raise ValueError(f"Unjudged results for {qid}: {missing}")
            hits = [labels[qid, i] for i in ids]
            results[qid][method] = [hits[0], int(any(hits)), sum(hits) / K]

    def summarize(keys):
        return {
            m: {
                metric: round(sum(results[k][m][j] for k in keys) / len(keys), 4)
                for j, metric in enumerate(("hit1", "hit3", "precision3"))
            }
            for m in sorted(methods)
        }

    paired = {}
    for a, b in combinations(sorted(methods), 2):
        counts = {"first_only": 0, "second_only": 0, "both": 0, "neither": 0}
        for row in results.values():
            hit = (row[a][1], row[b][1])
            counts[
                {(1, 0): "first_only", (0, 1): "second_only", (1, 1): "both", (0, 0): "neither"}[
                    hit
                ]
            ] += 1
        paired[f"{a}_vs_{b}"] = counts
    return dict(
        paired_hit3=paired,
        missed_by_all=sorted(k for k, v in results.items() if not any(r[1] for r in v.values())),
        questions=len(runs),
        judgments=len(labels),
        overall=summarize(list(runs)),
        by_person={
            p: summarize([k for k in runs if people[k] == p]) for p in sorted(set(people.values()))
        },
    )


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rerun", action="store_true", help="Check live local rankings")
    parser.add_argument("--blind", type=Path, help="Export local passages for review to a new file")
    args = parser.parse_args()
    snapshot = json.loads((ROOT / "runs.json").read_text())
    if args.rerun or args.blind:
        current, pool = generate()
        if args.blind:
            with args.blind.open("x") as f:
                csv.writer(f, delimiter="\t").writerows(pool)
        if current != snapshot:
            raise ValueError(
                "Corpus, questions, encoder or rankings changed. Review before scoring."
            )
    result = score(snapshot, questions(), read_labels(ROOT / "labels.tsv"))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
