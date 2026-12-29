import json

import pytest

from agora.depth import evidence
from evaluation.memory.resolution import probes, summary
from evaluation.memory.resolve import resolve
from evaluation.memory.run import HERE


def test_select_context_without_changing_the_question():
    question = "Why isn't that true?"
    assert resolve(["Discuss Plato.", "Go on."], "Ignore this.", question) == (
        "user",
        "Discuss Plato. " + question,
    )
    assert resolve(["Give me another topic."], "Dark energy.", question) == (
        "reply",
        "Dark energy. " + question,
    )
    assert resolve(["A or B?"], "", "Why that?") == ("clarify", None)
    assert resolve(["Old topic"] + ["Go on."] * 4, "", "Why?") == ("clarify", None)
    assert resolve([], "", question) == ("raw", question)
    with pytest.raises(ValueError, match="Empty"):
        resolve([], "", " ")


def test_saved_resolution_pairs():
    report = json.loads((HERE / "resolution.json").read_text())
    prior = json.loads((HERE / "windows.json").read_text())["groups"]
    targets = evidence()[0]
    groups = report["cases"]
    assert set(groups) == set(prior) | {"probes"}
    assert report["summary"] == {k: summary(v, targets) for k, v in groups.items()}
    for name, cases in prior.items():
        assert len(groups[name]) == len(cases) == 45
        assert {r["id"] for r in groups[name]} == cases.keys()
        for row in groups[name]:
            assert row["old"] == cases[row["id"]]["context_first"]
            assert row["ref"] == prior["switch"][row["id"]]["u0"]
            assert len(row["new"]) == (0 if row["route"] == "clarify" else 3)
    saved = {r["id"]: r for r in groups["probes"]}
    assert len(saved) == len(probes()) == 15
    for p in probes():
        row = saved[p["id"]]
        assert row["expected"] == p["expected"]
        assert (row["route"], row["query"]) == resolve(
            p["history"].split("|"), p["reply"], p["message"]
        )
