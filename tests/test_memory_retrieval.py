import json

from agora.pilot import digest
from evaluation.memory.name_ablation import strip_name
from evaluation.memory.retrieval import queries
from evaluation.memory.retrieval_report import options
from evaluation.memory.run import HERE


def test_frozen_retrieval_comparisons():
    cases = queries()
    saved = json.loads((HERE / "retrieval_rankings.json").read_text())
    targets = json.loads((HERE / "retrieval_targets.json").read_text())
    assert saved["inputs"] == digest(cases)
    assert saved["rankings"].keys() == targets.keys() == cases.keys()
    assert len(cases) == 25
    for key, run in saved["rankings"].items():
        variants = options(run)
        assert variants["E5"] == cases[key][1]
        assert targets[key] and set(run["reranked"]) == set(variants["Pool"])
        for method in ("Hybrid extra", "Rerank extra"):
            assert variants[method][:3] == variants["E5"]
            assert len(set(variants[method])) == len(variants[method]) == 6


def test_name_diagnostic_keeps_other_people():
    assert strip_name("socrates", "Socrates’s view of Crito?") == "view of Crito?"
    assert strip_name("tyson", "Is this Marcus?") == "Is this Marcus?"
    assert strip_name("graham", "Grahamstown") == "Grahamstown"


def test_report_matches_frozen_labels():
    saved = json.loads((HERE / "retrieval_rankings.json").read_text())
    targets = json.loads((HERE / "retrieval_targets.json").read_text())
    report = json.loads((HERE / "retrieval_results.json").read_text())
    for name, result in report["chat"].items():
        hits = {
            key
            for key, run in saved["rankings"].items()
            if set(targets[key]).intersection(options(run)[name])
        }
        assert len(hits) == result["hits"]
        assert len(hits) == report["chat"]["E5"]["hits"] + len(result["gained"]) - len(
            result["lost"]
        )
