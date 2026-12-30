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
