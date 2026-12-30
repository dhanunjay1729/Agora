"""Paired first turns with identical E5 evidence and independent claim review."""

import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from agora.ask import draft_system, validate_draft
from agora.chat_retrieval import retrieve_snapshot
from agora.dense import Encoder
from agora.personality import conversational_system, focused_system, load_profiles
from evaluation.memory.generation_compare import Budget, Meter
from evaluation.reasoning.experience import QUESTIONS

SHARED = (
    "I'm 21. My friends already have jobs and I feel behind. How should I judge my progress?",
    "My teammates say our idea is brilliant. How can I tell whether they are right?",
)
LOG = Path(".data/dilemmas102.jsonl")


def jobs():
    import torch

    torch.set_num_threads(2)
    encoder = Encoder(Path(".data"), key="e5")
    store = SimpleNamespace(path=Path(".data/chat.sqlite3"))
    profiles = load_profiles()
    trials = []
    for person, specific in QUESTIONS.items():
        for i, question in enumerate((*SHARED, specific[0])):
            snapshot = dict(person=person, turns=[])
            req = retrieve_snapshot(store, snapshot, question, encoder)["request"]
            req["evidence"] = {"T1" + k: v for k, v in req["evidence"].items()}
            req["conversation"] = dict(history=[], resolved_question=None)
            base = draft_system(req)
            for mode, build in [("old", focused_system), ("new", conversational_system)]:
                trials.append((f"{person}-{i}", mode, req, build(base, req, profiles)))
    random.Random(102).shuffle(trials)
    return trials


def evaluate(job, budget):
    key, mode, request, system = job
    calls = []
    row = dict(key=key, mode=mode, calls=calls, question=request["question"])
    try:
        draft = Meter(budget, "draft", calls).generate(
            system=system, data=json.dumps(request, ensure_ascii=False)
        )
        row["draft"] = draft
        row["result"] = validate_draft(request, draft, Meter(budget, "review", calls))
    except ValueError as error:
        if not calls or not calls[-1]["cost"]:
            raise
        row["error"] = str(error)
    return row


if __name__ == "__main__":
    trials = jobs()
    if sys.argv[1:] == ["--live"]:
        budget = Budget(cap=50_000_000, max_calls=60)
        with LOG.open("x") as log, ThreadPoolExecutor(3) as pool:
            for row in pool.map(lambda job: evaluate(job, budget), trials):
                print(json.dumps(row), file=log, flush=True)
    else:
        print(len(trials), "drafts planned, no paid calls")
