"""Deterministic stress tests on the frozen pilot. No model generation."""

import json
from statistics import median
from time import perf_counter_ns

from agora.chat_retrieval import blend, window_query
from agora.dense import Encoder, dense_search, unpack
from agora.depth import evidence
from agora.lexical import search_scope
from agora.pilot import DATA, ROOT, digest, questions
from agora.storage import read_index
from evaluation.memory.run import HERE, fixtures


def scenarios(case, standalone, distractors):
    anchor = case["previous"]
    follow = case["followup"]
    neutral = "Could you explain that in simpler terms?"
    other = distractors[-1]
    yield "recent", [*distractors, anchor], follow, "The real issue is this. " + other
    yield "distant", [anchor, neutral, "Could you elaborate?", "Go on."], follow, "Let's continue."
    yield "switch", [neutral, *distractors], standalone, "The real issue is this. " + other
    yield "assistant_only", [*distractors, "Give me another topic."], follow, anchor


def queries(history, message, reply, encoder):
    turns = [{"user_message": text} for text in history]
    values = {f"u{n}": window_query(message, turns, n, encoder) for n in (0, 1, 2, 4)}
    values["with_reply"] = window_query(
        message, [{"user_message": history[-1] + " " + reply}], 1, encoder
    )
    return values


def summarize(groups, targets):
    summary = {}
    for name, cases in groups.items():
        methods = next(iter(cases.values()))
        summary[name] = {
            method: sum(bool(targets[k].intersection(r[method])) for k, r in cases.items())
            for method in methods
        }
    return summary


def run():
    pilot = json.loads((ROOT / "runs.json").read_text())
    baseline = json.loads((HERE / "baseline.json").read_text())
    cases = fixtures()
    targets, _ = evidence()
    if digest(cases) != baseline["fixtures"] or digest(questions()) != pilot["questions"]:
        raise ValueError("Frozen fixtures changed")
    encoder = Encoder(DATA, key="e5")
    groups = {}
    timings = {}
    for person, fingerprint in pilot["corpus"].items():
        meta, rows = read_index(DATA, person=person, dense=True)
        rows = search_scope(rows)
        actual = digest(
            [(r["id"], r["source_id"], r["paragraph"], r["word_start"], r["text"]) for r in rows]
        )
        if actual != fingerprint or meta["encoder"] != pilot["encoder"]:
            raise ValueError("Pilot corpus changed")
        matrix = unpack(rows)
        items = [q for q in questions() if q["person"] == person]
        for i, q in enumerate(items):
            key = q["id"]
            if cases[key]["followup"] == "-":
                continue
            distractors = [items[i - j]["question"] for j in (3, 2, 1)]
            for group, history, message, reply in scenarios(cases[key], q["question"], distractors):
                ranks = {}
                for method, query in queries(history, message, reply, encoder).items():
                    start = perf_counter_ns()
                    ranks[method] = [r["id"] for r in dense_search(rows, matrix, encoder, query)]
                    timings.setdefault(method, []).append((perf_counter_ns() - start) / 1e6)
                ranks["context_first"] = blend(ranks["u1"], ranks["u0"])
                ranks["current_first"] = blend(ranks["u0"], ranks["u1"])
                if group == "recent" and ranks["u1"] != baseline["cases"][key]["top3"]["concat"]:
                    raise ValueError("One-turn baseline changed")
                if group == "switch" and ranks["u0"] != pilot["runs"][key]["e5"]:
                    raise ValueError("Standalone baseline changed")
                groups.setdefault(group, {})[key] = ranks
    for method, times in timings.items():
        print(
            method,
            "median ms",
            round(median(times), 2),
            "p95",
            round(sorted(times)[(95 * len(times) - 1) // 100], 2),
        )
    report = {"summary": summarize(groups, targets), "groups": groups}
    print(json.dumps(report["summary"], indent=2))
    return report


if __name__ == "__main__":
    import sys
    from contextlib import redirect_stdout

    with redirect_stdout(sys.stderr):
        report = run()
    print(json.dumps(report, separators=(",", ":")))
