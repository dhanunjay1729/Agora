import json

from agora.depth import CUTOFFS, DEST, evidence, position, summarize
from agora.pilot import ROOT, questions


def test_rank_boundaries():
    assert position([9, 8, 2, 4], {4, 8}) == 2
    assert position([1, 2], {3}) is None
    assert summarize([None, 3, 10, 20, 50, 51]) == {"3": 1, "10": 2, "20": 3, "50": 4}


def test_depth_snapshot():
    report = json.loads((DEST / "report.json").read_text())
    targets, probes = evidence()
    assert set(report["first"]) == set(targets) == {c["id"] for c in questions()}
    assert {q: v["chunk"] for q, v in report["probes"].items()} == probes
    pilot = json.loads((ROOT / "report.json").read_text())
    for key, totals in report["known_hits"].items():
        assert totals == summarize([r[key] for r in report["first"].values()])
        assert list(totals) == list(map(str, CUTOFFS))
        if key in pilot["overall"]:
            assert totals["3"] / report["questions"] == pilot["overall"][key]["hit3"]
