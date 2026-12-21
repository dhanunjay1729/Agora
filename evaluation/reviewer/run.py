"""Replay frozen controls. Only --live sends requests."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agora.ask import context, review, validate_draft
from agora.gateway import Gateway
from agora.review import assess
from agora.storage import read_index
from evaluation.challenge.run import ROOT as OLD
from evaluation.challenge.run import digest, inputs, save
from evaluation.generation.run import frozen

ROOT = Path(__file__).parent


def fixtures():
    requests = inputs()
    for path in sorted(OLD.glob("control-*.json")):
        r = json.loads(path.read_text())
        req = requests[r["case"]]
        assert digest(req) == r["hash"]
        yield path.stem, req, [r["claim"]], r["votes"]
    for name in (
        "qwen-achilles",
        "luna-religion",
        "luna-democracy_full",
        "deepseek-users",
        "deepseek-abolition",
        "qwen-users",
        "luna-names",
        "deepseek-ownership",
    ):
        r = json.loads((OLD / f"{name}.json").read_text())
        req = requests[name.split("-")[1]]
        assert digest(req) == r["hash"]
        yield name, req, json.loads(r["content"])["claims"], r["votes"]
    old = json.loads((OLD.parent / "generation/socrates-claude-haiku-5.5.retry.json").read_text())
    yield (
        "claude",
        frozen("socrates"),
        json.loads(old["content"])["claims"],
        json.loads((OLD / "replay.json").read_text())["votes"],
    )
    rows = {r["id"]: r for r in read_index(Path(".data"))[1]}
    routing = json.loads((OLD.parent / "routing/results.json").read_text())
    for key in ("socrates02", "tyson03"):
        case = routing[key]
        hits = [dict(rows[i], score=v) for i, v in zip(case["chunks"], case["scores"], strict=True)]
        req = context(key[:-2], case["question"], hits)
        row = case["rows"]["qwen"]
        assert digest(req) == row["hash"]
        yield "routing-" + key, req, json.loads(row["content"])["claims"], None
    for name, (person, i, q, good, bad) in json.loads((ROOT / "fresh.json").read_text()).items():
        for target, text in (("supported", good), ("unsupported", bad)):
            yield (
                "fresh-" + name + "-" + target,
                context(person, q, [rows[i]]),
                [dict(kind="documented", text=text, citations=["E1"])],
                None,
            )


def run(job):
    (name, req, claims, old), mode = job
    path = ROOT / mode / f"{name}.json"
    if path.exists() or (old and mode == "baseline"):
        return
    valid = validate_draft(req, {"claims": [dict(c) for c in claims]})
    provider = Gateway(short=True) if mode != "luna" else Gateway(luna=True)
    fn = review if mode == "baseline" else assess
    try:
        result = fn(provider, req["question"], valid["claims"], valid["sources"])
    except ValueError as exc:
        if str(exc) not in ("Invalid claim review", "Incomplete answer"):
            raise
        result = None
    path.parent.mkdir(exist_ok=True)
    save(path, dict(result=result, billing=provider.billing))
    print(mode, name, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    jobs = [(f, m) for f in fixtures() for m in ["luna", "gemini", "baseline"]]
    with ThreadPoolExecutor(4) as pool:
        for start in range(0, len(jobs), 9):
            list(pool.map(run, jobs[start : start + 9]))
