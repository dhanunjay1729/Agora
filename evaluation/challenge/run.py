"""Paid comparison. Run from checkout root with python -m evaluation.challenge.run --live."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from time import monotonic

from agora.ask import REVIEW, SYSTEM, context, review, validate_draft
from agora.gateway import HOLD, LEDGER, Gateway, exchange, reserve, settle
from agora.storage import read_index
from evaluation.generation.run import route

ROOT = Path(__file__).parent
MODELS = {
    "grok": "spacexai/grok-4.6",
    "deepseek": "deepseek/deepseek-v4.1-flash",
    "luna": "openai/gpt-6-luna",
    "qwen": "alibaba/qwen3.7-flash",
}
CASES = json.loads((ROOT / "cases.json").read_text())


def inputs():
    rows = {r["id"]: r for r in read_index(Path(".data"))[1]}
    return {key: context(p, q, [rows[i] for i in ids]) for key, (p, ids, q) in CASES.items()}


def digest(req):
    return sha256((SYSTEM + REVIEW + json.dumps(req, ensure_ascii=False)).encode()).hexdigest()


def draft(req, model, provider, rates, token, *, bounded=False):
    limit = 2048
    payload = dict(
        model=model,
        provider={"only": [provider]},
        max_tokens=limit,
        response_format={"type": "json_object"},
        messages=[
            dict(role="system", content=SYSTEM),
            dict(role="user", content=json.dumps(req, ensure_ascii=False)),
        ],
    )
    if provider in ("alibaba", "xai"):
        payload["reasoning_effort"] = "none"
    body = json.dumps(payload).encode()
    maximum = 2 * (18000 * rates[0] + limit * rates[1])
    if len(body) > 10000 or maximum > HOLD:
        raise ValueError("Outside metering envelope")
    ticket = reserve(LEDGER, amount=maximum if bounded else HOLD)
    start = monotonic()
    result = exchange("/v1/chat/completions", body, token)
    elapsed = round(monotonic() - start, 2)
    cost = settle(LEDGER, ticket, result["usage"], rates=rates, output_limit=limit)
    choice = result["choices"][0]
    return dict(
        model=model,
        provider=provider,
        hash=digest(req),
        seconds=elapsed,
        cost_nano=cost,
        finish=choice["finish_reason"],
        content=choice["message"]["content"],
    )


def inspect(req, row):
    if row["hash"] != digest(req):
        raise ValueError("Input changed")
    if row["finish"] != "stop":
        return {"status": "incomplete"}
    try:
        valid = validate_draft(req, json.loads(row["content"]))
    except (ValueError, TypeError) as exc:
        return dict(status="invalid", reason=str(exc))
    if not valid["claims"]:
        return {"status": "insufficient"}
    gateway = Gateway()
    votes = review(gateway, req["question"], valid["claims"], valid["sources"])
    return dict(
        status="passed" if all(v == "supported" for v in votes) else "withheld",
        votes=votes,
        review_nano=gateway.billing["charged_nano_usd"],
    )


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    requests = inputs()
    token = next(
        s.split("=", 1)[1].strip('"')
        for s in Path(".env.agora.local").read_text().splitlines()
        if s.startswith("VERCEL_OIDC_TOKEN=")
    )
    routes = {k: route(m) for k, m in MODELS.items()}

    def run(pair):
        name, key = pair
        path = ROOT / f"{name}-{key}.json"
        req = requests[key]
        if not path.exists():
            save(path, draft(req, MODELS[name], *routes[name], token))
        row = json.loads(path.read_text())
        if "status" not in row:
            row.update(inspect(req, row))
            save(path, row)
        print(name, key, row["status"], flush=True)

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(run, [(name, key) for key in CASES for name in MODELS]))


if __name__ == "__main__":
    main()
