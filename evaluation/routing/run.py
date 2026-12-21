"""Offline E5 inputs and explicitly metered, resumable comparisons."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agora.ask import context, validate_draft
from agora.dense import Encoder, dense_search, key_for, unpack
from agora.lexical import search_scope
from agora.storage import read_index
from evaluation.challenge.run import MODELS, digest, draft, save
from evaluation.generation.run import route

ROOT = Path(__file__).parent
DATA = Path(".data")
RESULTS = DATA / "routing"
TYPES = (
    ["fact"] * 4
    + ["explanation"] * 4
    + ["advice"] * 3
    + ["complex"] * 3
    + ["sensitive"] * 2
    + ["leading"] * 2
    + ["missing"] * 2
)
PILOT = [[1, 5, 9, 12], [1, 5, 10, 17], [1, 5, 9, 12], [1, 5, 15, 19], [12, 15, 18, 20]]


def questions():
    for pos, group in enumerate((ROOT / "questions.txt").read_text().split("[")[1:]):
        name, *questions = group.strip().splitlines()
        for i, (q, category) in enumerate(zip(questions, TYPES, strict=True), 1):
            yield name[:-1], i, q, category, i in PILOT[pos]


def prepare():
    RESULTS.mkdir(exist_ok=True)
    model = Encoder(DATA, key="e5")
    last = None
    cases = {}
    for person, i, q, category, pilot in questions():
        if person != last:
            meta, rows = read_index(DATA, dense=True, person=person)
            if key_for(meta) != "e5":
                raise ValueError("Expected E5")
            rows = search_scope(rows)
            matrix = unpack(rows)
            last = person
        req = context(person, q, dense_search(rows, matrix, model, q, 3))
        cases[f"{person}{i:02}"] = dict(category=category, pilot=pilot, req=req)
    save(RESULTS / "inputs.json", cases)


def check(req, row):
    if digest(req) != row["hash"]:
        raise ValueError("Changed input")
    if row["finish"].startswith("http"):
        return "provider_error"
    if row["finish"] != "stop":
        return "incomplete"
    try:
        return validate_draft(req, json.loads(row["content"]))["status"]
    except (TypeError, ValueError):
        return "invalid"


def live(pilot):
    cases = json.loads((RESULTS / "inputs.json").read_text())
    token = next(
        s.split("=", 1)[1].strip('"')
        for s in Path(".env.agora.local").read_text().splitlines()
        if s.startswith("VERCEL_OIDC_TOKEN=")
    )
    routes = {name: route(MODELS[name]) for name in ["luna", "qwen"]}

    def call(job):
        name, key = job
        req = cases[key]["req"]
        path = RESULTS / f"{name}-{key}.json"
        if path.exists():
            check(req, json.loads(path.read_text()))
            return
        try:
            row = draft(req, MODELS[name], *routes[name], token, bounded=True)
        except ValueError as exc:
            if not str(exc).startswith(
                ("Gateway HTTP 400", "Gateway HTTP 503", "Gateway HTTP 429", "Gateway HTTP 502")
            ):
                raise
            row = dict(
                hash=digest(req),
                model=MODELS[name],
                finish="http" + str(exc).split()[2][:3],
                cost_nano=None,
                seconds=None,
                content=None,
            )
        save(path, row)
        print(key, name, check(req, row), flush=True)

    jobs = [(name, k) for k, c in cases.items() if not pilot or c["pilot"] for name in routes]
    with ThreadPoolExecutor(5) as pool:
        for start in range(0, len(jobs), 12):
            list(pool.map(call, jobs[start : start + 12]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["prepare", "pilot", "full"])
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare()
    elif args.live:
        live(args.mode == "pilot")
    else:
        parser.error("Paid evaluation requires --live")
