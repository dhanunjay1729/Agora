import json

from agora.depth import evidence
from agora.pilot import ROOT, digest, questions
from evaluation.memory.run import HERE, fixtures, summarize, variants


def test_queries_do_not_leak_standalone_wording():
    case = {"previous": "Explain dark energy.", "followup": "What does it do?"}
    assert variants(case, "hidden") == {
        "raw": "What does it do?",
        "concat": "Explain dark energy. What does it do?",
        "oracle": "hidden",
    }
    assert variants({**case, "followup": "-"}, "New topic?")["raw"] == "New topic?"


def test_saved_paired_baseline():
    report = json.loads((HERE / "baseline.json").read_text())
    pilot = json.loads((ROOT / "runs.json").read_text())
    cases = fixtures()
    targets, _ = evidence()
    assert digest(questions()) == pilot["questions"]
    assert digest(cases) == report["fixtures"]
    assert report["cases"].keys() == cases.keys()
    for key, row in report["cases"].items():
        ranks = row["top3"]
        assert ranks["oracle"] == pilot["runs"][key]["e5"]
        assert all(len(set(ids)) == 3 for ids in ranks.values())
        assert row["hit"] == {m: bool(targets[key] & set(ids)) for m, ids in ranks.items()}
        if cases[key]["followup"] == "-":
            assert row["group"] == "switch"
            assert ranks["raw"] == ranks["oracle"]
        else:
            assert row["group"] == "followup"
    assert report["summary"] == summarize(report["cases"])
