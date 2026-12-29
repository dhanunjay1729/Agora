"""Fixed-history 7.7.1 replay. No regenerated reply changes another test's input."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor

from agora.pilot import digest
from agora.transcript import INSTRUCTIONS
from evaluation.memory.generation_compare import Budget
from evaluation.reasoning.compare import evaluate
from evaluation.reasoning.dialogue import DIALOGUE, OUTPUT, followup, openings

LOG = OUTPUT.with_name("transcript.jsonl")


def jobs():
    profiles = json.loads(OUTPUT.read_text())
    saved = {
        (r["key"], r["variant"]): r for r in map(json.loads, DIALOGUE.read_text().splitlines())
    }
    for base, first in openings():
        turns = [dict(first, user_message=base["question"])]
        for number in (2, 3):
            row = saved.pop((base["person"], number))
            draft = followup(base, turns, profiles)
            old = (
                draft["system"]
                .split(INSTRUCTIONS)[0]
                .replace("never as factual evidence.", "never as evidence.")
            )
            if digest(dict(draft, system=old)) != row["inputs"]:
                raise ValueError("Changed replay inputs")
            yield base["person"], number, draft
            turns.append(row)
    if saved:
        raise ValueError("Unexpected turns")


def live():
    batch = list(jobs())
    budget = Budget(cap=16_000_000, max_calls=20)
    with LOG.open("x") as log, ThreadPoolExecutor(2) as pool:
        for row in pool.map(lambda job: evaluate(job, budget), batch):
            print(json.dumps(row, ensure_ascii=False), file=log, flush=True)
            print(row["key"], row["variant"], row["status"], flush=True)


if __name__ == "__main__":
    if sys.argv[1:] != ["--live"]:
        raise SystemExit("Requires --live")
    live()
