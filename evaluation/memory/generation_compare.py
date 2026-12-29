"""One paid paired run with frozen dialogue history. No resolver calls."""

import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from threading import Condition
from time import perf_counter

from agora.ask import answer, context
from agora.chat_answer import recent
from agora.encoder_pilot import passages
from agora.gateway import OUTPUT, Gateway
from agora.pilot import ROOT, digest
from evaluation.memory.audit_dialogues import records
from evaluation.memory.retrieval import queries
from evaluation.memory.retrieval_report import options
from evaluation.memory.run import HERE

LOG = HERE / "generation.jsonl"
METHODS = ("E5", "E5 six", "Hybrid extra")
CAP = 80_000_000
HOLD = 2 * (32000 * 100 + OUTPUT * 500)


def requests():
    saved = json.loads((HERE / "retrieval_rankings.json").read_text())
    if saved["inputs"] != digest(queries()):
        raise ValueError("Retrieval inputs changed")
    pilot = json.loads((ROOT / "runs.json").read_text())
    index = {p: {r["id"]: r for r in passages(p, h)} for p, h in pilot["corpus"].items()}
    chats = {}
    for row in records():
        p, n = row["person"], row["step"]
        key = p + str(n)
        turns = chats.setdefault(p, [])
        decision = row.get("decision", {})
        history = [] if decision.get("action") == "raw" else recent(turns)
        ranks = options(saved["rankings"][key])
        if ranks["E5"] != list(row["retrieved"].values()) or n != len(turns) + 1:
            raise ValueError("Chat baseline changed")
        for method in METHODS:
            request = context(p, row["message"], [index[p][i] for i in ranks[method]])
            request["evidence"] = {f"T{n}{k}": v for k, v in request["evidence"].items()}
            request["conversation"] = dict(
                history=history, resolved_question=decision.get("question")
            )
            yield key, method, request
        turns.append(dict(user_message=row["message"], status=row["status"], claims=row["claims"]))


class Budget:
    def __init__(self, *, cap=CAP, max_calls=150):
        self.cap, self.max_calls = cap, max_calls
        self.lock = Condition()
        self.spent = self.pending = self.calls = 0

    def reserve(self):
        with self.lock:
            while self.spent + self.pending + HOLD > self.cap and self.pending:
                self.lock.wait()
            if self.spent + HOLD > self.cap or self.calls >= self.max_calls:
                raise ValueError("Pilot budget exhausted")
            self.pending += HOLD
            self.calls += 1

    def finish(self, cost):
        with self.lock:
            self.pending -= HOLD
            self.spent += cost or HOLD
            self.lock.notify_all()


class Meter:
    def __init__(self, budget, role, calls):
        self.budget, self.role, self.calls = budget, role, calls

    def generate(self, *, system, data):
        gateway = Gateway(luna=True, contract=self.role)
        self.budget.reserve()
        start = perf_counter()
        try:
            return gateway.generate(system=system, data=data)
        finally:
            cost = gateway.billing["charged_nano_usd"]
            self.budget.finish(cost)
            usage = gateway.billing["calls"]
            self.calls.append(
                dict(
                    role=self.role,
                    cost=cost,
                    ms=round((perf_counter() - start) * 1000),
                    usage=usage[0]["usage"] if usage else {},
                )
            )


def live():
    jobs = list(requests())
    if len(jobs) != 75:
        raise ValueError("Incomplete pilot")
    random.Random(678).shuffle(jobs)
    budget = Budget()
    Gateway(luna=True).checked_token()
    with LOG.open("x") as log:

        def run(job):
            key, method, request = job
            calls = []
            row = dict(key=key, method=method, inputs=digest(request), calls=calls)
            try:
                result = answer(
                    request, Meter(budget, "draft", calls), reviewer=Meter(budget, "review", calls)
                )
                row.update(
                    status=result["status"],
                    claims=result["claims"],
                    sources={k: v["id"] for k, v in result["sources"].items()},
                )
            except (ValueError, OSError, HTTPException, KeyError) as exc:
                row["error"] = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
            with budget.lock:
                print(json.dumps(row, ensure_ascii=False), file=log, flush=True)
                print(key, row.get("error", "ok"), budget.calls, budget.spent, flush=True)

        with ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(run, jobs))


if __name__ == "__main__":
    if sys.argv[1:] != ["--live"]:
        raise SystemExit("One-shot paid run requires --live")
    live()
