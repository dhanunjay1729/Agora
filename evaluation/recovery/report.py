"""Offline reference-passage coverage and linked evidence inspection."""

import json
from statistics import median

from agora.expansion import extend_ids
from agora.storage import read_index
from evaluation.recovery.run import DATA, ROOT


def neighbors(ids, index):
    # Recorded index stores chunks in document order. Never infer new speaker labels.
    added = []
    for delta in (1, -1):
        for i in ids[:3]:
            left = index[i]
            right = index.get(i + delta)
            if right and all(left[k] == right[k] for k in ("source_id", "speaker", "person_id")):
                added.append(i + delta)
    return extend_ids(ids, added)


def variants(r, index):
    e = r["e5"]
    return {
        "E5": e[:3],
        "BM25": r["bm25"][:3],
        "Hybrid": r["hybrid"][:3],
        "Rerank": r["reranked"][:3],
        "E5 six": e[:6],
        "Neighbors": neighbors(e, index),
        "Hybrid extra": extend_ids(e, r["hybrid"]),
        "Rerank extra": extend_ids(e, r["reranked"]),
    }


def evaluate():
    cases = json.loads((ROOT.parent / "routing/results.json").read_text())
    targets = json.loads((ROOT / "targets.json").read_text())
    runs = json.loads((ROOT / "rankings.json").read_text())
    index = {r["id"]: r for r in read_index(DATA)[1]}
    assert cases.keys() == runs.keys() and targets.keys() <= runs.keys()
    result = {}
    for key, r in runs.items():
        options = variants(r, index)
        assert options["E5"] == cases[key]["chunks"]
        ids = set(targets.get(key, []))
        assert all(index[i]["person_id"] == key[:-2] for i in ids)
        result[key] = dict(
            question=cases[key]["question"],
            options=options,
            targets=sorted(ids),
            hits=[m for m, v in options.items() if ids.intersection(v)],
        )
    for m in options:
        found = {k for k, r in result.items() if m in r["hits"]}
        baseline = {k for k, r in result.items() if "E5" in r["hits"]}
        print(m, len(found), "gained", len(found - baseline), "lost", len(baseline - found))
    print("Median milliseconds", *[median(r["ms"][i] for r in runs.values()) for i in range(3)])
    (ROOT / "comparison.json").write_text(json.dumps(result, indent=2) + "\n")
    return result, index


if __name__ == "__main__":
    results, rows = evaluate()
    ids = {
        i
        for c in results.values()
        for ranking in [*c["options"].values(), c["targets"]]
        for i in ranking
    }
    excerpts = {
        i: {k: rows[i][k] for k in ("title", "author", "text", "url", "paragraph")} for i in ids
    }
    content = json.dumps([results, excerpts]).replace("<", "\\u003c")
    (DATA / "recovery.html").write_text(
        (ROOT / "viewer.html").read_text().replace("/*DATA*/", content)
    )
