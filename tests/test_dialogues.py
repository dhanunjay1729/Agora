import pytest

from evaluation.memory.audit_dialogues import audit, records
from evaluation.memory.end_to_end import CAP, HOLD, Budget


def test_pending_calls_count_towards_cap():
    budget = Budget()
    for _ in range(CAP // HOLD):
        budget.reserve()
    with pytest.raises(ValueError, match="cap"):
        budget.reserve()
    budget.settle(1000)
    budget.reserve()
    assert budget.exposure == (CAP // HOLD) * HOLD + 1000


def test_wrong_session_citation_fails():
    rows = records()
    source = next(r for r in rows if r.get("sources"))
    next(iter(source["sources"].values()))["person_id"] = "other"
    with pytest.raises(ValueError, match="personality"):
        audit(rows)


def test_recorded_run_is_complete():
    rows = records()
    summary = audit(rows)
    assert summary["missing"] == 0 and all("error" not in r for r in rows)
    assert summary["citations"] == 27
    assert summary["calls"] == 66
    assert summary["settled_nano_usd"] == 12_967_450
    assert all(r["turn"] == r["step"] for r in rows)
