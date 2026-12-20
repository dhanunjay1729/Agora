"""Measure recoverability of known evidence before spending time on reranking."""

import csv
import json
import sys
from collections import defaultdict
from contextlib import redirect_stdout
from pathlib import Path

from agora.dense import MODELS, Encoder, dense_search, unpack
from agora.encoder_pilot import CACHE, OUT, encode_cached, passages, validate_runs
from agora.hybrid import DEPTH, fuse
from agora.pilot import DATA, ROOT, digest, questions, read_labels
from agora.retrieval import search

CUTOFFS = (3, 10, 20, 50)
LIMIT = max(CUTOFFS)
DEST = Path("evaluation/depth")


def evidence():
    labels = read_labels(ROOT / "labels.tsv")
    extra = read_labels(OUT / "labels.tsv")
    if labels.keys() & extra.keys():
        raise ValueError("Overlapping labels")
    targets = defaultdict(set)
    for (qid, i), hit in (labels | extra).items():
        if hit:
            targets[qid].add(i)
    with (ROOT / "misses.tsv").open() as f:
        probes = {row["id"]: int(row["chunk"]) for row in csv.DictReader(f, delimiter="\t")}
    for qid, i in probes.items():
        if (labels | extra).get((qid, i)) == 0:
            raise ValueError(f"Contradictory label for {qid}")
        targets[qid].add(i)
    return targets, probes


def position(ids, targets):
    return next((r for r, i in enumerate(ids, 1) if i in targets), None)


def summarize(ranks):
    return {str(k): sum(r is not None and r <= k for r in ranks) for k in CUTOFFS}


def evaluate():
    baseline = json.loads((ROOT / "runs.json").read_text())
    encoders = json.loads((OUT / "runs.json").read_text())
    validate_runs(encoders, baseline)
    cases = questions()
    targets, probes = evidence()
    if digest(cases) != baseline["questions"] or set(targets) != {c["id"] for c in cases}:
        raise ValueError("Changed questions or incomplete evidence")
    models = {k: Encoder(DATA, key=k) for k in MODELS}
    first = {}
    probe_ranks = {}
    for person, expected in baseline["corpus"].items():
        rows = passages(person, expected, True)
        eligible = {r["id"] for r in rows}
        matrices = {"e5": unpack(rows)}
        for k, model in models.items():
            if k != "e5":
                with redirect_stdout(sys.stderr):
                    matrices[k] = encode_cached(model, rows, CACHE / k)
        for c in cases:
            if c["person"] != person:
                continue
            qid, q = c["id"], c["question"]
            if not targets[qid] <= eligible:
                raise ValueError(f"Evidence outside scope for {qid}")
            rankings = {
                k: dense_search(rows, matrices[k], model, q, len(rows))
                for k, model in models.items()
            }
            bm = search(rows, q, len(rows))
            e5 = rankings["e5"]
            rankings["bm25"] = bm
            rankings["rrf50"] = fuse(bm[:LIMIT], e5[:LIMIT])[:LIMIT]
            ids = {k: [h["id"] for h in hits] for k, hits in rankings.items()}
            default = [h["id"] for h in fuse(bm[:DEPTH], e5[:DEPTH])]
            for k, original in (baseline["runs"][qid] | encoders["runs"][qid]).items():
                current = default if k == "hybrid" else ids[k]
                if current[:3] != original:
                    raise ValueError(f"Ranking changed for {qid} {k}")
            first[qid] = {k: position(v, targets[qid]) for k, v in ids.items()}
            if qid in probes:
                probe_ranks[qid] = dict(
                    chunk=probes[qid], ranks={k: position(v, {probes[qid]}) for k, v in ids.items()}
                )
    counts = {k: summarize([r[k] for r in first.values()]) for k in next(iter(first.values()))}
    return dict(questions=len(cases), known_hits=counts, probes=probe_ranks, first=first)


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
