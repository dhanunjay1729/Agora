"""Paired E5 replay of a label-blind history selector and human-authored reference queries."""

import csv
import json
from collections import Counter

from agora.dense import Encoder, dense_search, unpack
from agora.depth import evidence
from agora.lexical import search_scope
from agora.pilot import DATA, ROOT, digest, questions
from agora.storage import read_index
from evaluation.memory.resolve import resolve
from evaluation.memory.run import HERE, fixtures
from evaluation.memory.windows import scenarios


def probes():
    with (HERE / "probes.tsv").open() as f:
        return list(csv.DictReader(f, delimiter="\t"))


def summary(rows, targets):
    counts = Counter()
    for row in rows:
        goal = targets.get(row["id"])
        counts["n"] += 1
        counts[row["route"]] += 1
        if "expected" in row:
            counts["route_correct"] += row["route"] == row["expected"]
        if goal:
            counts["labeled"] += 1
            before, after, ref = [bool(goal.intersection(row[k])) for k in ("old", "new", "ref")]
            counts["baseline"] += before
            counts["selected"] += after
            counts["reference"] += ref
            counts["gained"] += after and not before
            counts["lost"] += before and not after
    return dict(counts)


def run():
    from agora.chat_retrieval import blend

    pilot = json.loads((ROOT / "runs.json").read_text())
    prior = json.loads((HERE / "windows.json").read_text())["groups"]
    cases = fixtures()
    targets, _ = evidence()
    if digest(questions()) != pilot["questions"]:
        raise ValueError("Changed questions")
    encoder = Encoder(DATA, key="e5")
    groups = {"probes": []}
    for person, fingerprint in pilot["corpus"].items():
        meta, rows = read_index(DATA, dense=True, person=person)
        rows = search_scope(rows)
        actual = digest(
            [(r["id"], r["source_id"], r["paragraph"], r["word_start"], r["text"]) for r in rows]
        )
        if actual != fingerprint or meta["encoder"] != pilot["encoder"]:
            raise ValueError("Changed index")
        matrix = unpack(rows)
        cache = {}

        def rank(query):
            if query is None:
                return []
            if query not in cache:
                cache[query] = [r["id"] for r in dense_search(rows, matrix, encoder, query)]
            return cache[query]

        items = [q for q in questions() if q["person"] == person]
        for i, q in enumerate(items):
            key = q["id"]
            ref = rank(q["question"])
            if ref != pilot["runs"][key]["e5"]:
                raise ValueError("Standalone ranking changed")
            for p in probes():
                if p["id"] != key:
                    continue
                history, msg = p["history"].split("|"), p["message"]
                route, query = resolve(history, p["reply"], msg)
                groups["probes"].append(
                    dict(
                        id=key,
                        expected=p["expected"],
                        route=route,
                        query=query,
                        old=blend(rank(history[-1] + " " + msg), rank(msg)),
                        new=rank(query),
                        ref=ref,
                    )
                )
            if cases[key]["followup"] == "-":
                continue
            other = [items[i - j]["question"] for j in (3, 2, 1)]
            for name, history, msg, reply in scenarios(cases[key], q["question"], other):
                route, query = resolve(history, reply, msg)
                old = blend(rank(history[-1] + " " + msg), rank(msg))
                if old != prior[name][key]["context_first"]:
                    raise ValueError("6.7.3 ranking changed")
                groups.setdefault(name, []).append(
                    dict(id=key, route=route, query=query, old=old, new=rank(query), ref=ref)
                )
    for p in probes():
        if p["id"].startswith("p"):
            route, query = resolve(p["history"].split("|"), p["reply"], p["message"])
            groups["probes"].append(
                dict(id=p["id"], expected=p["expected"], route=route, query=query)
            )
    return {"summary": {g: summary(v, targets) for g, v in groups.items()}, "cases": groups}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
