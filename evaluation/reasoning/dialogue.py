"""7.7. Replay a fixed opening and generate two sequential follow-ups per person."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor

from agora.ask import draft_system
from agora.chat_answer import recent
from agora.pilot import digest
from evaluation.memory.generation_compare import Budget
from evaluation.reasoning.compare import evaluate
from evaluation.reasoning.repeat import LOG, batch
from evaluation.reasoning.stages import OUTPUT

DIALOGUE = OUTPUT.with_name("dialogue.jsonl")
FOLLOWUPS = {
    "socrates": (
        "What does that tell me about the limits of my own knowledge?",
        "So you just said I am now an expert because I found the flaw, right?",
    ),
    "aurelius": (
        "How does that connect to being a social creature?",
        "Didn't you just say that all rest is wrong?",
    ),
    "graham": (
        "Why might that give us more time to build?",
        "So you told us to refuse all future investment, correct?",
    ),
    "karpathy": (
        "What should I check on that tiny batch before moving on?",
        "So you said memorizing it proves generalization, right?",
    ),
    "tyson": (
        "What would a scale falling with them read, and why?",
        "So you just told me there is no gravity in orbit?",
    ),
}


def openings():
    saved = {
        r["key"]: r
        for r in map(json.loads, LOG.read_text().splitlines())
        if r["variant"] == "focused" and r["repeat"] == 2
    }
    for n, (key, variant, draft) in batch():
        if n == 2 and variant == "focused" and key.endswith("-apply"):
            row = saved[key]
            if row["inputs"] != digest(draft) or not row["claims"]:
                raise ValueError("Opening mismatch")
            yield json.loads(draft["data"]), row


def followup(base, turns, profiles):
    person = base["person"]
    number = len(turns) + 1
    request = dict(
        base,
        question=FOLLOWUPS[person][number - 2],
        evidence={f"T{number}{k}": v for k, v in base["evidence"].items()},
        conversation=dict(history=recent(turns), resolved_question=None),
    )
    return dict(
        system=draft_system(request, profiles=profiles, voice=True),
        data=json.dumps(request, ensure_ascii=False),
    )


def live():
    seeds = list(openings())
    profiles = json.loads(OUTPUT.read_text())
    budget = Budget(cap=18_000_000, max_calls=20)

    def run(seed):
        base, first = seed
        turns = [dict(first, user_message=base["question"])]
        rows = []
        for number in (2, 3):
            draft = followup(base, turns, profiles)
            row = evaluate((base["person"], number, draft), budget)
            row["user_message"] = json.loads(draft["data"])["question"]
            turns.append(row)
            rows.append(row)
        return rows

    with DIALOGUE.open("x") as log, ThreadPoolExecutor(3) as pool:
        for rows in pool.map(run, seeds):
            for row in rows:
                print(json.dumps(row, ensure_ascii=False), file=log, flush=True)
                print(row["key"], row["variant"], row["status"], flush=True)


if __name__ == "__main__":
    if sys.argv[1:] != ["--live"]:
        raise SystemExit("Requires --live")
    live()
