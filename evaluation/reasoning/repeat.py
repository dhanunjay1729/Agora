"""Paired 7.6.1 repeat trial, with the strict schema for both arms."""

import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor

from agora.ask import SYSTEM
from agora.personality import focused_system
from agora.pilot import digest
from evaluation.memory.generation_compare import Budget
from evaluation.reasoning.compare import evaluate
from evaluation.reasoning.stages import OUTPUT, jobs

LOG = OUTPUT.with_name("repeat.jsonl")


def batch():
    frozen = {
        r["key"]: r["inputs"]
        for r in map(json.loads, OUTPUT.with_name("strict.jsonl").read_text().splitlines())
    }
    profiles = json.loads(OUTPUT.read_text())
    trials = []
    for key, _, draft in jobs("strict"):
        if frozen.pop(key) != digest(draft):
            raise ValueError("Changed strict inputs")
        candidate = dict(draft, system=focused_system(SYSTEM, json.loads(draft["data"]), profiles))
        if candidate == draft:
            raise ValueError("Missing candidate guidance")
        for n in range(3):
            trials.extend([(n, (key, "strict", draft)), (n, (key, "focused", candidate))])
    if frozen or len(trials) != 60:
        raise ValueError("Incomplete trial")
    random.Random(761).shuffle(trials)
    return trials


def live():
    trials = batch()
    budget = Budget(cap=54_000_000, max_calls=120)

    def run(trial):
        n, job = trial
        row = evaluate(job, budget)
        return dict(row, repeat=n)

    with LOG.open("x") as log, ThreadPoolExecutor(4) as pool:
        for row in pool.map(run, trials):
            print(json.dumps(row, ensure_ascii=False), file=log, flush=True)
            print(row["variant"], row["key"], row["status"], budget.spent, flush=True)


if __name__ == "__main__":
    if sys.argv[1:] != ["--live"]:
        raise SystemExit("Requires --live")
    live()
