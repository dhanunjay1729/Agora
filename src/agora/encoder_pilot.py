"""Compare dense encoders on the pilot without modifying the live index."""

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from agora.cli import search_scope
from agora.dense import MODELS, Encoder, dense_search, unpack, validate, version_for
from agora.pilot import DATA, ROOT, K, digest, questions, read_labels, score
from agora.storage import read_index

OUT = Path("evaluation/encoders")
CACHE = DATA / "encoder-pilot"


def passages(person, expected, stored=False):
    meta, rows = read_index(DATA, person=person, dense=stored)
    rows = search_scope(rows)
    if stored and meta["encoder"] != version_for("e5"):
        raise ValueError("Expected the frozen E5 index")
    actual = digest(
        [(r["id"], r["source_id"], r["paragraph"], r["word_start"], r["text"]) for r in rows]
    )
    if actual != expected:
        raise ValueError(f"Changed pilot passages for {person}")
    return rows


def encode_cached(model, rows, cache):
    cache.mkdir(parents=True, exist_ok=True)
    texts = [r["text"] for r in rows]
    order = sorted(range(len(rows)), key=lambda i: len(texts[i]))
    vectors = []
    for start in range(0, len(rows), 256):
        batch = [texts[i] for i in order[start : start + 256]]
        path = cache / (digest([model.version, batch]) + ".npy")
        if not path.exists():
            matrix = model.encode(batch)
            tmp = path.with_suffix(".tmp")
            with tmp.open("wb") as f:
                np.save(f, matrix)
            tmp.replace(path)
        vectors.append(validate(np.load(path, allow_pickle=False), len(batch)))
        print(start + len(batch), "/", len(rows), flush=True)
    return np.vstack(vectors)[np.argsort(order)]


def rank(key):
    baseline = json.loads((ROOT / "runs.json").read_text())
    cases = questions()
    if digest(cases) != baseline["questions"]:
        raise ValueError("Questions changed")
    model = Encoder(DATA, key=key)
    results = {}
    timings = []
    for person, expected in baseline["corpus"].items():
        print(key, person, flush=True)
        rows = passages(person, expected, key == "e5")
        matrix = unpack(rows) if key == "e5" else encode_cached(model, rows, CACHE / key)
        # Warm the search path outside timed samples for each scope.
        dense_search(rows, matrix, model, "warmup", K)
        for c in cases:
            if c["person"] == person:
                start = perf_counter()
                hits = dense_search(rows, matrix, model, c["question"], K)
                timings.append((perf_counter() - start) * 1000)
                results[c["id"]] = [r["id"] for r in hits]
    (CACHE / key).mkdir(parents=True, exist_ok=True)
    (CACHE / key / "runs.json").write_text(
        json.dumps(
            dict(
                encoder=model.version,
                median_ms=round(float(np.median(timings)), 2),
                p95_ms=round(float(np.percentile(timings, 95)), 2),
                questions=baseline["questions"],
                corpus=baseline["corpus"],
                runs=results,
            )
        )
    )


def pairs(runs):
    return {(qid, i) for qid, methods in runs.items() for ids in methods.values() for i in ids}


def validate_runs(snapshot, baseline):
    if snapshot["questions"] != baseline["questions"] or snapshot["corpus"] != baseline["corpus"]:
        raise ValueError("Input differs from pilot")
    if snapshot["versions"] != {k: version_for(k) for k in MODELS}:
        raise ValueError("Encoder version mismatch")
    if snapshot["versions"]["e5"] != baseline["encoder"]:
        raise ValueError("Baseline encoder changed")
    runs = snapshot["runs"]
    if set(runs) != set(baseline["runs"]):
        raise ValueError("Incomplete question coverage")
    for qid, methods in runs.items():
        if methods.get("e5") != baseline["runs"][qid]["e5"]:
            raise ValueError(f"E5 ranking changed for {qid}")
        if methods.keys() != MODELS.keys() or any(
            len(ids) != K or len(set(ids)) != K for ids in methods.values()
        ):
            raise ValueError(f"Invalid top three for {qid}")


def collect(baseline, cases, prior):
    """Export only unknown pairs, independent of retrieval method and rank."""
    runs = {c["id"]: {} for c in cases}
    versions = {}
    for key in MODELS:
        data = json.loads((CACHE / key / "runs.json").read_text())
        if data["corpus"] != baseline["corpus"] or data["questions"] != digest(cases):
            raise ValueError(f"Stale inputs for {key}")
        print(key, "warm median/p95 ms", data["median_ms"], data["p95_ms"])
        versions[key] = data["encoder"]
        for qid, methods in runs.items():
            methods[key] = data["runs"][qid]
    snapshot = dict(
        versions=versions, questions=digest(cases), corpus=baseline["corpus"], runs=runs
    )
    validate_runs(snapshot, baseline)
    review = []
    for person, expected in baseline["corpus"].items():
        texts = {r["id"]: r["text"] for r in passages(person, expected)}
        for c in cases:
            if c["person"] != person:
                continue
            qid = c["id"]
            ids = set().union(*runs[qid].values())
            for i in sorted(ids, key=lambda i: digest([qid, i])):
                if i not in texts:
                    raise ValueError(f"Out-of-scope passage for {qid}")
                if (qid, i) not in prior:
                    review.append([qid, i, c["question"], texts[i]])
    with (CACHE / "blind.tsv").open("w") as f:
        csv.writer(f, delimiter="\t").writerows(review)
    (CACHE / "runs.json").write_text(json.dumps(snapshot, indent=2) + "\n")
    print(f"{len(review)} new pairs in {CACHE / 'blind.tsv'}")


def evaluate(snapshot, baseline, cases, prior, additional):
    validate_runs(snapshot, baseline)
    required = pairs(snapshot["runs"])
    if required - prior.keys() != additional.keys():
        raise ValueError("New judgments must cover exactly the previously unjudged pairs")
    all_labels = prior | additional
    result = score(snapshot, cases, {pair: all_labels[pair] for pair in required})
    result["new_judgments"] = len(additional)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["rank", "collect", "score"])
    parser.add_argument("--model", choices=MODELS)
    args = parser.parse_args()
    if args.action == "rank":
        for key in [args.model] if args.model else MODELS:
            rank(key)
        return
    baseline = json.loads((ROOT / "runs.json").read_text())
    prior = read_labels(ROOT / "labels.tsv")
    if args.action == "collect":
        collect(baseline, questions(), prior)
        return
    snapshot = json.loads((OUT / "runs.json").read_text())
    result = evaluate(snapshot, baseline, questions(), prior, read_labels(OUT / "labels.tsv"))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
