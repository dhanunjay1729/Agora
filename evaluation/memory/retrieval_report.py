"""Score reference coverage, paired changes and context size on two fixed sets."""

import json
from statistics import median

from agora.expansion import extend_ids
from agora.pilot import DATA, digest
from agora.storage import read_index
from evaluation.memory.name_ablation import strip_name
from evaluation.memory.retrieval import queries
from evaluation.memory.run import HERE
from evaluation.recovery.run import ROOT


def options(r):
    e = r["e5"]
    return {
        "E5": e[:3],
        "BM25": r["bm25"][:3],
        "Hybrid": r["hybrid"][:3],
        "Rerank": r["reranked"][:3],
        "E5 six": e[:6],
        "Hybrid six": r["hybrid"][:6],
        "Rerank six": r["reranked"][:6],
        "Hybrid extra": extend_ids(e, r["hybrid"]),
        "Rerank extra": extend_ids(e, r["reranked"]),
        "Pool": e + r["bm25"],
    }


def score(runs, targets, index, suffix):
    hits, sizes = {}, {}
    for key, ids in targets.items():
        r = runs[key]
        pool = set(r["e5"]) | set(r["bm25"])
        if not ids or set(r["reranked"]) != pool:
            raise ValueError(f"Incomplete candidates for {key}")
        if any(index[i]["person_id"] != key[:-suffix] for i in pool.union(ids)):
            raise ValueError(f"Person mismatch for {key}")
        for name, ranking in options(r).items():
            hits.setdefault(name, set())
            if set(ids).intersection(ranking):
                hits[name].add(key)
            sizes.setdefault(name, []).append(sum(len(index[i]["text"]) for i in set(ranking)))
    base = hits["E5"]
    return {
        m: dict(
            hits=len(keys),
            gained=sorted(keys - base),
            lost=sorted(base - keys),
            mean_chars=round(sum(sizes[m]) / len(targets)),
        )
        for m, keys in hits.items()
    }


def report():
    current = json.loads((HERE / "retrieval_rankings.json").read_text())
    targets = json.loads((HERE / "retrieval_targets.json").read_text())
    runs = current["rankings"]
    cases = queries()
    if current["inputs"] != digest(cases) or not runs.keys() == targets.keys() == cases.keys():
        raise ValueError("Conversation coverage changed")
    for key, (_, ids) in cases.items():
        if runs[key]["e5"][:3] != ids:
            raise ValueError("Changed live ranking")
    index = {r["id"]: r for r in read_index(DATA)[1]}
    prior = json.loads((ROOT / "rankings.json").read_text())
    refs = json.loads((ROOT / "targets.json").read_text())
    revised = {**targets, "tyson5": [*targets["tyson5"], 12288]}
    names = json.loads((HERE / "name_ablation.json").read_text())
    changes = {}
    for key, (q, base) in cases.items():
        stripped = strip_name(key[:-1], q)
        if stripped == q:
            continue
        if names[key]["query"] != stripped:
            raise ValueError("Name diagnostic query mismatch")
        ids = names[key]["ids"]
        if any(index[i]["person_id"] != key[:-1] for i in ids):
            raise ValueError("Name diagnostic scope mismatch")
        changes[key] = [bool(set(targets[key]).intersection(r)) for r in (base, ids[:3])]
    return dict(
        name_changes=changes,
        sensitivity=score(runs, revised, index, 1),
        chat=score(runs, targets, index, 1),
        regression=score(prior, refs, index, 2),
        median_stage_ms=[median(r["ms"][i] for r in runs.values()) for i in range(3)],
    )


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
