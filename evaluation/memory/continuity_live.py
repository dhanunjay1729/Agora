"""Paired fifth-turn voice evaluation with fixed synthetic context, no user sessions."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

from agora.ask import answer
from agora.chat_retrieval import retrieve_snapshot
from agora.dense import Encoder
from agora.personality import load_profiles
from agora.pilot import DATA
from agora.resolver import normalize, prompt, validate
from evaluation.memory.continuity import CASES, baseline, history_for
from evaluation.memory.end_to_end import Budget, Recorded


def trial(case, build, encoder, profiles, budget, row):
    person, _, _, message, *pairs = case
    history = history_for(pairs)
    system, data = build(history, message)
    decision = Recorded(budget, row, None).generate(system=system, data=json.dumps(data))
    if build is baseline:
        validate(decision, message)
    else:
        decision = normalize(decision, data)
    row["effective"] = decision
    if decision["action"] == "clarify":
        return {"status": "clarify"}
    if decision["action"] == "reply" and not (
        data["reply"] or any(data.get("earlier_replies", []))
    ):
        return {"status": "missing_reply"}
    if decision["action"] == "raw":
        history = []
    query = decision["question"]
    snapshot = dict(person=person, turns=[dict(number=len(pairs))])
    turn = retrieve_snapshot(Index(), snapshot, message, encoder, resolved=query)
    request = turn["request"]
    request["evidence"] = {f"T5{k}": v for k, v in request["evidence"].items()}
    request["conversation"] = dict(history=history, resolved_question=query)
    return answer(
        request,
        Recorded(budget, row, "draft"),
        reviewer=Recorded(budget, row, "review"),
        profiles=profiles,
        voice=True,
    )


class Index:
    path = DATA / "agora.db"


def measure(index, case, build, encoder, profiles, budget):
    row = dict(case=index, mode=build.__name__, calls=[])
    start = perf_counter()
    try:
        row.update(trial(case, build, encoder, profiles, budget, row))
    except (ValueError, OSError, KeyError) as exc:
        row.update(
            status="error", error=str(exc) if isinstance(exc, ValueError) else type(exc).__name__
        )
    row["ms"] = round((perf_counter() - start) * 1000)
    return row


def run(*, recheck=False):
    import torch

    torch.set_num_threads(2)
    encoder = Encoder(DATA, key="e5")
    profiles = load_profiles()
    # Each arm has its own $0.05 cap including outstanding reservations.
    budgets = {build: Budget() for build in (baseline, prompt)}
    cases = list(enumerate(CASES, 1))
    filename = "continuity103.jsonl"
    if recheck:
        cases = [item for item in cases if item[0] in (10, 12)]
        filename = "continuity103-recheck.jsonl"
        shared = Budget()
        budgets = {build: shared for build in (baseline, prompt)}
    with (DATA / filename).open("x") as log:

        def pair(item):
            index, case = item
            order = (baseline, prompt) if index % 2 else (prompt, baseline)
            for build in order:
                row = measure(index, case, build, encoder, profiles, budgets[build])
                print(json.dumps(row, ensure_ascii=False), file=log, flush=True)
                print(index, build.__name__, row["status"], flush=True)

        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(pair, cases))
    print(sum(b.exposure for b in set(budgets.values())))


if __name__ == "__main__":
    if sys.argv[1:] not in (["--live"], ["--live", "--recheck"]):
        raise SystemExit("Paid evaluation requires --live")
    run(recheck="--recheck" in sys.argv)
