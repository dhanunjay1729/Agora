import csv
import json

import pytest

from agora.pilot import ROOT, digest, questions, read_labels, score


def test_scores_and_unjudged():
    cases = [{"id": "x", "person": "test"}]
    run = {"questions": digest(cases), "runs": {"x": {"a": [1, 2, 3], "b": [4, 5, 6]}}}
    labels = {("x", i): int(i == 2) for i in range(1, 7)}
    result = score(run, cases, labels)
    assert result["overall"]["a"] == {"hit1": 0, "hit3": 1, "precision3": 0.3333}
    assert result["paired_hit3"]["a_vs_b"]["first_only"] == 1
    with pytest.raises(ValueError, match="Question set"):
        score(run, [dict(cases[0], question="changed")], labels)
    del labels["x", 6]
    with pytest.raises(ValueError, match="Unjudged"):
        score(run, cases, labels)
    run["runs"]["x"]["b"] = [4, 4, 5]
    with pytest.raises(ValueError, match="distinct"):
        score(run, cases, labels)


def test_frozen_pilot():
    cases = questions()
    snapshot = json.loads((ROOT / "runs.json").read_text())
    labels = read_labels(ROOT / "labels.tsv")
    assert len(cases) == 50
    assert set(labels) == {
        (q, i) for q, r in snapshot["runs"].items() for ids in r.values() for i in ids
    }
    report = score(snapshot, cases, labels)
    assert report == json.loads((ROOT / "report.json").read_text())
    with (ROOT / "misses.tsv").open() as f:
        misses = list(csv.DictReader(f, delimiter="\t"))
    assert sorted(m["id"] for m in misses) == report["missed_by_all"]
    assert all((m["id"], int(m["chunk"])) not in labels for m in misses)
