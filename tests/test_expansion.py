import json
from pathlib import Path

from agora.expansion import expanded, extend_ids, union


def test_expansion_preserves_anchors_and_separates_scores():
    rows = [{"id": i, "text": str(i)} for i in range(8)]
    dense = [dict(r, score=0.8) for r in rows[:4]]
    lexical = [dict(r, score=12) for r in rows[2:]]
    pool = union(dense, lexical)
    assert [r["id"] for r in pool] == list(range(8))
    hits = expanded(rows, dense, pool, "reranked")
    assert hits[:3] == dense[:3]
    assert [r["id"] for r in hits] == list(range(6))
    assert all("score" not in r and r["retrieved_by"] == "reranked" for r in hits[3:])
    assert extend_ids([2], [2]) == [2]


def test_replayed_coverage():
    root = Path(__file__).resolve().parents[1] / "evaluation"
    cases = json.loads((root / "recovery/comparison.json").read_text())
    baseline = json.loads((root / "routing/results.json").read_text())
    assert len(cases) == 100
    for key, c in cases.items():
        assert c["options"]["E5"] == baseline[key]["chunks"]
        for method in ("Hybrid extra", "Rerank extra"):
            ids = c["options"][method]
            assert ids[:3] == c["options"]["E5"]
            assert len(set(ids)) == len(ids) <= 6
        assert set(c["hits"]) == {m for m, v in c["options"].items() if set(v) & set(c["targets"])}
    assert 2095 in cases["aurelius15"]["options"]["Rerank extra"]
    assert 100 in cases["socrates02"]["options"]["Hybrid extra"]
