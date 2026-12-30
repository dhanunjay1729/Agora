"""One-shot paid dialogue evaluation. Only synthetic inputs, isolated chat storage."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import perf_counter

from agora.chat import ChatStore, citation
from agora.chat_answer import recover_sources, respond
from agora.dense import Encoder
from agora.gateway import Gateway
from agora.pilot import DATA
from evaluation.memory.luna import HERE, HOLD

CAP = 50_000_000
LOG = HERE / "dialogues.jsonl"
CASES = json.loads((HERE / "dialogues.json").read_text())


class Budget:
    def __init__(self):
        self.lock = Lock()
        self.exposure = 0
        self.count = 0

    def reserve(self):
        with self.lock:
            if self.exposure + HOLD > CAP or self.count >= 70:
                raise ValueError("Evaluation cap reached")
            self.count += 1
            self.exposure += HOLD

    def settle(self, cost):
        with self.lock:
            self.exposure += cost - HOLD


class Recorded:
    def __init__(self, budget, record, contract):
        self.budget = budget
        self.record = record
        self.contract = contract

    def generate(self, *, system, data):
        provider = Gateway(luna=True, contract=self.contract)
        self.budget.reserve()
        start = perf_counter()
        try:
            result = provider.generate(system=system, data=data)
        finally:
            cost = provider.billing["charged_nano_usd"]
            if cost:
                self.budget.settle(cost)
            self.record["calls"].append(
                dict(
                    role=self.contract or "resolver",
                    ms=round((perf_counter() - start) * 1000),
                    cost=cost,
                )
            )
        if self.contract is None:
            self.record["decision"] = result
        if self.contract == "draft" and "evidence" in json.loads(data):
            self.record["retrieved"] = {k: v["id"] for k, v in json.loads(data)["evidence"].items()}
        return result


def run():
    if len(CASES) != 5 or any(len(v) != 5 for v in CASES.values()):
        raise ValueError("Unexpected dialogue size")
    budget = Budget()
    model = Encoder(DATA, key="e5")
    Gateway(luna=True).checked_token()
    with TemporaryDirectory() as tmp, LOG.open("x") as log:
        root = Path(tmp)
        (root / "agora.db").symlink_to((DATA / "agora.db").resolve())
        store = ChatStore(root)

        def dialogue(person):
            session = store.create(person)
            for i, message in enumerate(CASES[person], 1):
                row = dict(person=person, step=i, message=message, calls=[])
                start = perf_counter()
                try:
                    out = respond(
                        store,
                        session,
                        message,
                        model,
                        draft=Recorded(budget, row, "draft"),
                        reviewer=Recorded(budget, row, "review"),
                        resolve_with=Recorded(budget, row, None),
                    )
                    row.update(
                        status=out["status"], turn=out.get("turn"), claims=out.get("claims", [])
                    )
                    row["ms"] = round((perf_counter() - start) * 1000)
                    if row["turn"]:
                        recovered = recover_sources(store, session, row["turn"])
                        refs = [r for c in row["claims"] for r in c["citations"]]
                        if [citation(s) for s in recovered] != [
                            citation(out["sources"][r]) for r in refs
                        ]:
                            raise ValueError("Recovered source mismatch")
                        row["sources"] = {k: citation(v) for k, v in out["sources"].items()}
                except (ValueError, OSError, KeyError) as exc:
                    row["error"] = (
                        type(exc).__name__ if not isinstance(exc, ValueError) else str(exc)
                    )
                with budget.lock:
                    print(json.dumps(row, ensure_ascii=False), file=log, flush=True)
                    print(person, i, row.get("status"), row.get("error", ""), flush=True)
                if "error" in row and "status" not in row:
                    break

        with ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(dialogue, CASES))
        print(budget.count, budget.exposure)


if __name__ == "__main__":
    import sys

    if sys.argv[1:] != ["--live"]:
        raise SystemExit("Paid evaluation requires --live")
    run()
