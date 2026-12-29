import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from evaluation.memory.generation_compare import CAP, HOLD, Budget
from evaluation.memory.generation_report import GRADES, masked_order, score


def test_budget_keeps_unsettled_holds():
    budget = Budget()
    for _ in range(CAP // HOLD):
        budget.reserve()
        budget.finish(0)
    with pytest.raises(ValueError, match="budget"):
        budget.reserve()
    assert budget.spent + budget.pending <= CAP


def test_concurrent_cap_and_call_limit():
    budget = Budget()

    def attempt(_):
        try:
            budget.reserve()
        except ValueError:
            return False
        budget.finish(100_000)
        return True

    with ThreadPoolExecutor(max_workers=5) as pool:
        assert sum(pool.map(attempt, range(155))) == 150
    assert budget.pending == 0
    assert budget.spent == 15_000_000


def test_saved_answer_grades():
    recorded = [
        json.loads(line) for line in GRADES.with_name("generation.jsonl").read_text().splitlines()
    ]
    groups = {}

    for row in recorded:
        groups.setdefault(row["key"], []).append(row)
    groups = masked_order(groups)
    result = score(groups, json.loads(GRADES.read_text()))
    assert len(groups) == 25 and len(recorded) == 75
    assert all(sum(v["grades"].values()) == 25 for v in result.values())
    assert result == json.loads(GRADES.with_name("generation_results.json").read_text())
