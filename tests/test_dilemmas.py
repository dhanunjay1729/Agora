import pytest

from evaluation.reasoning.dilemma_report import report, summary


def test_reviewed_style_separate_from_draft():
    row = dict(draft={"claims": [{"text": "I’d check."}]}, calls=[dict(ms=120, cost=250000)])
    withheld = dict(row, result=dict(status="withheld", claims=[]))
    delivered = dict(row, result=dict(status="answered", claims=[dict(text="Check.")]))
    assert summary([withheld, delivered]) == (2, 1, 2, 0, 0, 0.12, 0.0005)
    with pytest.raises(ValueError, match="complete pairs"):
        list(report([dict(withheld, key="a", mode="old")]))


def test_report_rejects_question_drift():
    rows = [
        dict(key=str(i), mode=mode, question=mode, calls=[], error="failed")
        for i in range(15)
        for mode in ["old", "new"]
    ]
    with pytest.raises(ValueError, match="Unpaired"):
        list(report(rows))


@pytest.mark.parametrize("indirect", [False, True])
def test_dialogue_check_applies_only_to_indirect_sources(indirect):
    from agora.review import assess
    from evaluation.reasoning.dialogue_check import DialogueReviewer

    class Reviewer:
        def generate(self, *, system, data):
            assert ("trace who says each sentence" in system) == indirect
            return dict(checks=[dict(id=1, reason="unclear", support="unsupported", role="answer")])

    claim = dict(kind="interpretation", text="Cebes remembers...", citations=["E1"])
    source = dict(attribution="source account" if indirect else "author", text="A dialogue")
    checks = assess(DialogueReviewer(Reviewer()), "Who recalls this?", [claim], {"E1": source})
    assert checks[0]["support"] == "unsupported"
