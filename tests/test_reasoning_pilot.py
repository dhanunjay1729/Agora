import json

import pytest

from agora.ask import SYSTEM
from evaluation.reasoning import pilot


def test_pair_isolation(monkeypatch):
    def snapshots():
        for key, anchor, *_ in pilot.CASES:
            rows = [
                dict(
                    id=anchor + i,
                    person_id=key,
                    personality="A",
                    speaker=None,
                    author="A",
                    kind="book",
                    text="sample",
                )
                for i in range(6)
            ]
            yield (
                key,
                "E5 six",
                dict(
                    person=key,
                    evidence=dict(enumerate(rows)),
                    conversation={"history": ["old turn"]},
                ),
            )

    monkeypatch.setattr(pilot, "requests", snapshots)
    pairs = list(pilot.pairs())
    assert len({pair["id"] for pair in pairs}) == len(pairs) == 10
    for pair in pairs:
        base, candidate = pair["drafts"]
        assert base["system"] == SYSTEM
        assert candidate["system"] == SYSTEM + pilot.GUIDANCE
        assert base["data"] == candidate["data"]
        assert pair["rubric"] not in base["data"]
        request = json.loads(base["data"])
        assert "conversation" not in request
        assert list(request["evidence"]) == [f"E{i}" for i in range(1, 7)]

    monkeypatch.setattr(pilot, "CASES", [("socrates1", 22, "a", "b", "c")])
    saved = list(snapshots())
    saved[0][2]["evidence"][0]["id"] = 0
    monkeypatch.setattr(pilot, "requests", lambda: saved)
    with pytest.raises(ValueError, match="socrates1"):
        list(pilot.pairs())


def test_comparison_limits():
    from evaluation.memory.generation_compare import HOLD, Budget

    for budget in (Budget(cap=HOLD), Budget(max_calls=1)):
        budget.reserve()
        budget.finish(1)
        with pytest.raises(ValueError, match="budget"):
            budget.reserve()


def test_comparison_reviews_but_never_sends_rubric(monkeypatch):
    from evaluation.reasoning import compare

    seen = []

    def generate(self, *, system, data):
        seen.append(self.role)
        assert "rubric" not in data
        if self.role == "draft":
            return {"claims": [dict(kind="documented", text="Test.", citations=["E1"])]}
        return {"checks": [dict(id=1, support="unsupported", role="answer", reason="Absent")]}

    monkeypatch.setattr(compare.Meter, "generate", generate)
    source = dict(id=1, attribution="author", text="Example", author="Test")
    request = dict(question="Why?", evidence={"E1": source})
    job = ("test", 0, dict(system="test", data=json.dumps(request)))
    row = compare.evaluate(job, compare.Budget())
    assert seen == ["draft", "review"]
    assert row["checks"][0]["reason"] == "Absent"
    assert row["status"] == "withheld" and not row["claims"]


def test_blind_view(capsys):
    from evaluation.reasoning.blind import masked

    cases = [dict(id="x", drafts=[dict(data='{"question":"Why?"}')])]
    rows = [dict(key="x", variant=i, status="withheld", claims=[]) for i in range(2)]
    masked(rows, cases)
    assert capsys.readouterr().out == "x Why?\nA withheld\nB withheld\n"
    with pytest.raises(ValueError, match="Missing"):
        masked(rows[:1], cases)


def test_saved_comparison():
    from evaluation.reasoning.compare import LOG

    rows = [json.loads(line) for line in LOG.read_text().splitlines()]
    expected = {f"{key}-{kind}" for key, *_ in pilot.CASES for kind in ("apply", "boundary")}
    assert len(rows) == 20
    assert {(r["key"], r["variant"]) for r in rows} == {
        (key, variant) for key in expected for variant in (0, 1)
    }
    calls = [call for row in rows for call in row["calls"]]
    assert len(calls) <= 40
    assert sum(call["cost"] for call in calls) <= 30_000_000
    for row in rows:
        if row["claims"]:
            assert [c["role"] for c in row["calls"]] == ["draft", "review"]
            assert all(ref in row["sources"] for c in row["claims"] for ref in c["citations"])


def test_repeated_review_trial():
    from evaluation.reasoning.repeat import LOG
    from evaluation.reasoning.repeat_report import summarize

    rows = list(map(json.loads, LOG.read_text().splitlines()))
    expected = {
        (f"{key}-{kind}", variant, n)
        for key, *_ in pilot.CASES
        for kind in ("apply", "boundary")
        for variant in ("strict", "focused")
        for n in range(3)
    }
    assert len(rows) == len(expected) == 60
    assert {(r["key"], r["variant"], r["repeat"]) for r in rows} == expected
    for row in rows:
        if "review" in row:
            assert len(row["checks"]) == len(row["review"])
            assert all(c["reason"].strip() for c in row["checks"])
    summary = summarize(rows)
    assert sum(s["cost_nano_usd"] for s in summary.values()) <= 54_000_000
    assert sum(len(r["calls"]) for r in rows) <= 120


def test_followup_uses_current_citations_and_only_reviewed_history():
    from evaluation.reasoning.dialogue import followup

    base = dict(
        person="graham",
        evidence={
            "E1": dict(
                source_id="s", person_id="graham", author="G", attribution="author", text="source"
            )
        },
    )
    turn = dict(
        user_message="Question",
        status="answered",
        claims=[dict(kind="interpretation", text="Kept", citations=["old"])],
        draft={"claims": ["rejected"]},
    )
    draft = followup(base, [turn], {})
    data = json.loads(draft["data"])
    assert list(data["evidence"]) == ["T2E1"]
    assert "T2E1" in draft["system"] and "Kept" in draft["data"]
    assert "rejected" not in draft["data"] and "old" not in draft["data"]
