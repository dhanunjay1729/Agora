import json

import pytest

from evaluation.memory import luna


def test_reservations_include_holds():
    luna.check_budget(luna.CAP - luna.HOLD, luna.gateway.LIMIT - luna.HOLD)
    with pytest.raises(ValueError):
        luna.check_budget(luna.CAP - luna.HOLD + 1, 0)
    with pytest.raises(ValueError):
        luna.check_budget(0, luna.gateway.LIMIT - luna.HOLD + 1)


def test_inputs_hide_labels_and_ids():
    for p in luna.probes():
        assert set(json.loads(luna.payload(p))) == {"history", "reply", "message"}


def test_decision_contract():
    luna.validate({"action": "clarify", "question": ""}, "Why?")
    for action, query in [("raw", "Changed"), ("user", ""), ("clarify", "Guess"), ("bad", "x")]:
        with pytest.raises(ValueError):
            luna.validate({"action": action, "question": query}, "Why?")


def test_saved_pilot():
    rows = luna.records()
    report = json.loads((luna.HERE / "luna-results.json").read_text())
    targets, _ = luna.evidence()
    assert set(report["top3"]) == {p["id"] for p in luna.probes()} & targets.keys()
    assert report["hits"] == sum(
        bool(targets[k].intersection(ids)) for k, ids in report["top3"].items()
    )
    assert report["correct"] == sum(
        r["result"]["action"] == p["expected"] for r, p in zip(rows, luna.probes(), strict=True)
    )
    assert report["median_ms"] == sorted(r["ms"] for r in rows)[7]
    assert sum(r["billing"]["charged_nano_usd"] for r in rows) == report["charged_nano_usd"]
    assert 0 < report["charged_nano_usd"] <= luna.CAP


@pytest.mark.parametrize(
    "decision",
    [
        None,
        {},
        {"action": "clarify", "question": "guessed topic"},
        {"action": "user", "question": " "},
        {"action": "unknown", "question": "x"},
    ],
)
def test_uncertain_resolutions_clarify(decision):
    from agora.resolver import normalize

    assert normalize(decision, {"message": "Which?"}) == dict(action="clarify", question="")
