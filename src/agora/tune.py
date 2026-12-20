"""Compare RRF shortlists and dense weights on the development pilot."""

import csv
import json
from pathlib import Path
from time import perf_counter

from agora.benchmark_search import summarize
from agora.dense import Encoder, unpack
from agora.hybrid import hybrid_search
from agora.lexical import indexed, search_scope
from agora.pilot import DATA, ROOT, digest, questions, read_labels, score
from agora.rerank_pilot import DEST, prior
from agora.storage import read_index

OUT = Path("evaluation/performance")
GRID = {f"d{d}_w{w}": (d, w) for d in (5, 10, 20, 50) for w in (1, 1.5)}


def known():
    return prior() | read_labels(DEST / "labels.tsv")


def run():
    cases = questions()
    baseline = json.loads((ROOT / "runs.json").read_text())
    model = Encoder(DATA, key="e5")
    if digest(cases) != baseline["questions"] or baseline["encoder"] != model.version:
        raise ValueError("Pilot inputs changed")
    existing = known()
    model.query("warm up")
    times = {k: [] for k in GRID}
    runs = {}
    blind = []
    for person, expected in baseline["corpus"].items():
        meta, rows = read_index(DATA, person=person, dense=True)
        rows = search_scope(rows)
        matrix = unpack(rows)
        actual = digest(
            [(r["id"], r["source_id"], r["paragraph"], r["word_start"], r["text"]) for r in rows]
        )
        if actual != expected or meta["encoder"] != model.version:
            raise ValueError("Corpus changed")
        lookup = indexed(DATA, meta, person)
        for c in cases:
            if c["person"] != person:
                continue
            qid, q = c["id"], c["question"]
            output = {}
            texts = {}
            keys = list(GRID)
            offset = len(runs) % len(keys)
            for key in keys[offset:] + keys[:offset]:
                d, w = GRID[key]
                start = perf_counter()
                hits = hybrid_search(
                    rows, matrix, model, q, depth=d, dense_weight=w, lexical=lookup
                )
                times[key].append((perf_counter() - start) * 1000)
                output[key] = [h["id"] for h in hits]
                texts.update({h["id"]: h["text"] for h in hits})
            if output["d10_w1"] != baseline["runs"][qid]["hybrid"]:
                raise ValueError("Changed baseline")
            runs[qid] = output
            for i in sorted(texts, key=lambda i: digest([qid, i])):
                if (qid, i) not in existing:
                    blind.append((qid, i, q, texts[i]))
    with (DATA / "fusion.tsv").open("w") as f:
        csv.writer(f, delimiter="\t").writerows(blind)
    (DATA / "fusion.json").write_text(
        json.dumps(dict(baseline, runs=runs), indent=2, sort_keys=True) + "\n"
    )
    print(json.dumps(summarize(times), indent=2))


def evaluate():
    snapshot = json.loads((OUT / "fusion.json").read_text())
    baseline = json.loads((ROOT / "runs.json").read_text())
    if any(snapshot[k] != baseline[k] for k in ("corpus", "encoder")):
        raise ValueError("Changed fusion snapshot")
    required = set()
    for qid, r in snapshot["runs"].items():
        if set(r) != set(GRID) or r["d10_w1"] != baseline["runs"][qid]["hybrid"]:
            raise ValueError(f"Unexpected fusion run for {qid}")
        required.update((qid, i) for ids in r.values() for i in ids)
    prior_labels = known()
    added = read_labels(OUT / "labels.tsv")
    if required - prior_labels.keys() != added.keys():
        raise ValueError("Unexpected fusion judgments")
    labels = prior_labels | added
    return score(snapshot, questions(), {p: labels[p] for p in required})


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true")
    if parser.parse_args().run:
        run()
    else:
        print(json.dumps(evaluate(), indent=2))
