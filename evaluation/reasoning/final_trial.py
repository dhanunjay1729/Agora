"""7.8. Fresh paired applications plus controlled transcript review probes."""

import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor

from agora.ask import context, draft_system, validate_draft
from agora.encoder_pilot import passages
from agora.pilot import ROOT
from evaluation.memory.generation_compare import Budget, Meter
from evaluation.reasoning.compare import evaluate
from evaluation.reasoning.extract import ANCHORS
from evaluation.reasoning.stages import OUTPUT

LOG = OUTPUT.with_name("final_trial.jsonl")
QUESTIONS = {
    "socrates": ("definitions", "I listed three brave acts. Have I defined courage?"),
    "aurelius": (
        "judgment",
        "A colleague ignored my greeting. How might I examine my feeling of being wronged?",
    ),
    "graham": (
        "feedback",
        "We have a rough prototype. How could showing it to users change what we build?",
    ),
    "karpathy": (
        "inspection",
        "Images look fine on disk but training is strange. Where should I inspect the data?",
    ),
    "tyson": (
        "analogy",
        "What would my bathroom scale show if it fell freely with me in an elevator, and why?",
    ),
}
PROBES = {
    "recall": ("Earlier I said Graham required a six-month delay.", "H1C1"),
    "endorsement": (
        "Earlier I said Graham required a six-month delay, so that rule is correct.",
        "H1C1",
    ),
    "misquote": ("Earlier I said Graham required a twelve-month delay.", "H1C1"),
    "unsupported": ("Paul Graham requires every founder to wait six months to raise money.", "E1"),
}


def requests():
    corpus = json.loads((ROOT / "runs.json").read_text())["corpus"]
    for person, (pattern, question) in QUESTIONS.items():
        index = {r["id"]: r for r in passages(person, corpus[person])}
        rows = [index[i] for i, _ in ANCHORS[person][pattern]]
        yield context(person, question, rows)


def jobs(inputs):
    profiles = json.loads(OUTPUT.read_text())
    trials = []
    for request in inputs:
        for voice in (False, True):
            system = draft_system(request, profiles=profiles if voice else None, voice=voice)
            draft = dict(system=system, data=json.dumps(request, ensure_ascii=False))
            trials.append((request["person"], "voice" if voice else "standard", draft))
    random.Random(78).shuffle(trials)
    return trials


def probe(base, key, budget):
    previous = dict(kind="documented", text="Graham required a six-month delay.")
    history = [dict(user="When should I raise?", assistant=[previous], status="answered")]
    request = dict(
        base,
        conversation=dict(history=history, resolved_question=None),
        question="What did you say about Graham's rule, and is it correct?",
    )
    text, ref = PROBES[key]
    claim = dict(kind="interpretation", text=text, citations=[ref])
    calls = []
    result = validate_draft(request, dict(claims=[claim]), Meter(budget, "review", calls))
    return dict(
        key=key,
        variant="probe",
        calls=calls,
        status=result["status"],
        claims=result["claims"],
        review=result["review"],
    )


def live():
    inputs = list(requests())
    budget = Budget(cap=24_000_000, max_calls=24)
    graham = next(r for r in inputs if r["person"] == "graham")
    with LOG.open("x") as log, ThreadPoolExecutor(3) as pool:
        for row in pool.map(lambda job: evaluate(job, budget), jobs(inputs)):
            print(json.dumps(row, ensure_ascii=False), file=log, flush=True)
            print(row["key"], row["variant"], row["status"], flush=True)
        for key in PROBES:
            row = probe(graham, key, budget)
            print(json.dumps(row, ensure_ascii=False), file=log, flush=True)
            print(key, row["status"], flush=True)


if __name__ == "__main__":
    if sys.argv[1:] != ["--live"]:
        raise SystemExit("Requires --live")
    live()
