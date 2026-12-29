"""One-shot Phase 7.2 comparison. Keep human rubrics out of provider requests."""

import json
import random
import sys
from pathlib import Path
from types import SimpleNamespace

from agora.ask import validate_draft
from agora.gateway import Gateway
from agora.pilot import digest
from evaluation.memory.generation_compare import Budget, Meter
from evaluation.reasoning.pilot import pairs

LOG = Path(__file__).with_name("comparison.jsonl")


def evaluate(job, budget):
    key, variant, draft = job
    request = json.loads(draft["data"])
    calls = []
    row = dict(key=key, variant=variant, inputs=digest(draft), calls=calls)
    raw = Meter(budget, "draft", calls).generate(**draft)
    row["draft"] = raw

    def review_with_reasons(*, system, data):
        reply = Meter(budget, "review", calls).generate(system=system, data=data)
        row["checks"] = reply.get("checks") if isinstance(reply, dict) else None
        return reply

    try:
        result = validate_draft(request, raw, SimpleNamespace(generate=review_with_reasons))
    except ValueError as exc:
        # Only local validation failures are scored. Stop on provider or budget errors.
        if len(calls) != 1 or str(exc) == "Pilot budget exhausted":
            raise
        row.update(status="invalid", error=str(exc), claims=[])
    else:
        row.update(result)
        row["sources"] = {k: v["id"] for k, v in result["sources"].items()}
    return row


def live():
    jobs = [(p["id"], i, draft) for p in pairs() for i, draft in enumerate(p["drafts"])]
    if len(jobs) != 20 or len({(k, i) for k, i, _ in jobs}) != 20:
        raise ValueError("Incomplete comparison")
    random.Random(72).shuffle(jobs)
    budget = Budget(cap=30_000_000, max_calls=40)
    Gateway(luna=True).checked_token()
    with LOG.open("x") as log:
        for job in jobs:
            row = evaluate(job, budget)
            print(json.dumps(row, ensure_ascii=False), file=log, flush=True)
            print(row["key"], row["status"], budget.calls, budget.spent, flush=True)


if __name__ == "__main__":
    if sys.argv[1:] != ["--live"]:
        raise SystemExit("Paid comparison requires --live")
    live()
