"""One capped comparison of distinct profile prompts on frozen dialogue turns."""

import json
import random
import sys
from pathlib import Path

from agora.ask import answer
from agora.personality import load_profiles
from evaluation.memory.generation_compare import Budget, Meter
from evaluation.reasoning.experience import dialogues, variants

LOG = Path(".data/experience102.jsonl")
CAP = 30_000_000


def plan():
    profiles = load_profiles()
    jobs = []
    for key, request in dialogues():
        options = list(variants(request, profiles))
        if len(options) == 3:
            jobs.extend((key, request, mode, kwargs) for mode, kwargs in options)
    if len(jobs) != 24:
        raise ValueError("Expected eight matched dialogues. Recheck coverage before spending.")
    random.Random(102).shuffle(jobs)
    return jobs


def run(jobs, path):
    budget = Budget(cap=CAP, max_calls=48)
    with path.open("x") as log:
        for key, request, mode, kwargs in jobs:
            calls = []
            result = dict(status="interrupted")
            try:
                result = answer(
                    request,
                    Meter(budget, "draft", calls),
                    reviewer=Meter(budget, "review", calls),
                    **kwargs,
                )
            except Exception as error:
                result = dict(status="error", error=type(error).__name__)
                raise
            finally:
                row = dict(key=key, mode=mode, calls=calls, result=result)
                print(json.dumps(row), file=log, flush=True)


if __name__ == "__main__":
    jobs = plan()
    if sys.argv[1:] == ["--live"]:
        run(jobs, LOG)
    elif not sys.argv[1:]:
        print(f"Offline plan: {len(jobs)} answers, up to 48 calls, USD {CAP / 1e9:.2f} cap")
    else:
        raise SystemExit("Expected no arguments or --live")
