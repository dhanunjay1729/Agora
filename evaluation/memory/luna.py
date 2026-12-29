"""One-shot Luna resolver pilot. The default command replays saved results offline."""

import json
import sqlite3
import sys
from contextlib import closing
from statistics import median
from time import perf_counter

from agora import gateway
from agora.dense import Encoder, dense_search, unpack
from agora.depth import evidence
from agora.lexical import search_scope
from agora.pilot import DATA, ROOT, digest, questions
from agora.resolver import SYSTEM, validate
from agora.storage import read_index
from evaluation.memory.resolution import probes
from evaluation.memory.run import HERE

CAP = 20_000_000
HOLD = 2 * (32000 * 100 + 2048 * 500)
LOG = HERE / "luna.jsonl"


def payload(p):
    return json.dumps(dict(history=p["history"].split("|"), reply=p["reply"], message=p["message"]))


def used():
    with closing(sqlite3.connect(gateway.LEDGER.as_uri() + "?mode=ro", uri=True)) as db:
        return db.execute("SELECT COALESCE(SUM(amount),0) FROM calls").fetchone()[0]


def check_budget(spent, total):
    if spent + HOLD > CAP or total + HOLD > gateway.LIMIT:
        raise ValueError("Next reservation exceeds budget")


def live():
    cases = probes()
    if len(cases) != 15:
        raise ValueError("Unexpected pilot size")
    model = gateway.Gateway(luna=True)
    model.checked_token()
    with LOG.open("x") as log:
        for p in cases:
            check_budget(model.billing["charged_nano_usd"], used())
            start = perf_counter()
            result = model.generate(system=SYSTEM, data=payload(p))
            ms = round((perf_counter() - start) * 1000)
            record = dict(
                id=p["id"],
                input=digest([SYSTEM, payload(p)]),
                result=result,
                ms=ms,
                billing=model.billing["calls"][-1],
            )
            print(json.dumps(record), file=log, flush=True)
            print(p["id"], ms, model.billing["charged_nano_usd"], flush=True)
            validate(result, p["message"])


def records():
    rows = [json.loads(line) for line in LOG.read_text().splitlines()]
    cases = probes()
    if [r["id"] for r in rows] != [p["id"] for p in cases]:
        raise ValueError("Incomplete or reordered run")
    for p, row in zip(cases, rows, strict=True):
        if row["input"] != digest([SYSTEM, payload(p)]):
            raise ValueError("Prompt or input changed")
        validate(row["result"], p["message"])
    return rows


def replay():
    rows = records()
    model = Encoder(DATA, key="e5")
    pilot = json.loads((ROOT / "runs.json").read_text())
    targets, _ = evidence()
    by_id = {r["id"]: r["result"] for r in rows}
    ranks = {}
    for person, fingerprint in pilot["corpus"].items():
        meta, passages = read_index(DATA, dense=True, person=person)
        passages = search_scope(passages)
        actual = digest(
            [
                (r["id"], r["source_id"], r["paragraph"], r["word_start"], r["text"])
                for r in passages
            ]
        )
        if actual != fingerprint or meta["encoder"] != pilot["encoder"]:
            raise ValueError("Changed index")
        matrix = unpack(passages)
        for q in questions():
            key = q["id"]
            if q["person"] == person and key in by_id:
                query = by_id[key]["question"]
                ranks[key] = [r["id"] for r in dense_search(passages, matrix, model, query)]
    return dict(
        correct=sum(by_id[p["id"]]["action"] == p["expected"] for p in probes()),
        hits=sum(bool(targets[k].intersection(v)) for k, v in ranks.items()),
        charged_nano_usd=sum(r["billing"]["charged_nano_usd"] for r in rows),
        median_ms=median(r["ms"] for r in rows),
        top3=ranks,
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["--live"]:
        live()
    elif not sys.argv[1:]:
        print(json.dumps(replay(), indent=2))
    else:
        raise SystemExit("Use no arguments for offline replay or --live for one paid run")
