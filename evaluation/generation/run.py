"""Explicitly paid, resumable fixed-evidence pilot."""

import argparse
import json
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from time import monotonic

from agora.ask import SYSTEM, context, validate_draft
from agora.gateway import HOLD, LEDGER, OUTPUT, exchange, reserve, settle
from agora.storage import read_index

ROOT = Path(__file__).parent
MODELS = [
    "openai/gpt-6-luna",
    "anthropic/claude-haiku-5.5",
    "openai/gpt-5.4-nano",
    "deepseek/deepseek-v4.1-flash",
    "alibaba/qwen3.7-flash",
    "spacexai/grok-4.6",
    "google/gemini-2.5-flash-lite",
]
PEOPLE = ("socrates", "aurelius", "graham")


def frozen(person):
    spec = json.loads((ROOT / "cases.json").read_text())[person]
    _, rows = read_index(Path(".data"), person=person)
    lookup = {r["id"]: r for r in rows}
    hits = [dict(lookup[i], score=score) for i, score in spec["hits"]]
    req = context(person, spec["question"], hits)
    if sha256((SYSTEM + json.dumps(req, ensure_ascii=False)).encode()).hexdigest() != spec["hash"]:
        raise ValueError("Prompt or corpus changed")
    return req


def route(model):
    provider = model.split("/")[0].replace("spacexai", "xai")
    endpoints = exchange(f"/v1/models/{model}/endpoints")["data"]["endpoints"]
    pricing = next(e["pricing"] for e in endpoints if e["provider_name"] == provider)
    rates = tuple(int(Decimal(pricing[k]) * 10**9) for k in ("prompt", "completion"))
    if not (0 < rates[0] <= 2000 and 0 < rates[1] <= 6000):
        raise ValueError("Unexpected provider prices")
    return provider, rates


def run(model, token, *, recovery=False):
    provider, rates = route(model)
    for person in PEOPLE:
        path = ROOT / f"{person}-{model.split('/')[1]}.json"
        if recovery:
            if path.exists() and json.loads(path.read_text())["status"] != "Incomplete":
                continue
            path = path.with_suffix(".retry.json")
        if path.exists():
            continue
        limit = 2048 if recovery else OUTPUT
        key = "max_completion_tokens" if recovery and provider == "openai" else "max_tokens"
        request = frozen(person)
        data = json.dumps(request, ensure_ascii=False)
        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": data}]
        body = json.dumps(
            dict(
                model=model,
                provider={"only": [provider]},
                messages=messages,
                **{key: limit},
                **(
                    {"reasoning_effort": "none"}
                    if recovery and provider in ("alibaba", "xai")
                    else {}
                ),
                **(
                    {}
                    if recovery and provider == "openai"
                    else {"response_format": {"type": "json_object"}}
                ),
            )
        ).encode()
        # Reserve at twice the checked rates for 18k input tokens including chat framing.
        if len(body) > 10000 or 2 * (18000 * rates[0] + limit * rates[1]) > HOLD:
            raise ValueError("Request outside pilot envelope")
        ticket = reserve(LEDGER)
        start = monotonic()
        response = exchange("/v1/chat/completions", body, token)
        elapsed = round(monotonic() - start, 2)
        usage = response["usage"]
        print(model, usage.get("prompt_tokens"), usage.get("completion_tokens"), flush=True)
        amount = settle(LEDGER, ticket, usage, rates=rates, output_limit=limit)
        choice = response["choices"][0]
        content = choice["message"]["content"]
        try:
            if choice["finish_reason"] != "stop":
                raise ValueError("Incomplete")
            status = validate_draft(request, json.loads(content))["status"]
        except (ValueError, TypeError) as exc:
            status = str(exc)
        record = dict(
            model=model,
            max_output=limit,
            provider=provider,
            question=request["question"],
            input_sha256=sha256((SYSTEM + data).encode()).hexdigest(),
            seconds=elapsed,
            charged_nano_usd=amount,
            status=status,
            content=content,
        )
        path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
        print(model, person, status, elapsed, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--recovery", action="store_true")
    parser.add_argument("--models", nargs="+", choices=MODELS, default=MODELS)
    args = parser.parse_args()
    token = next(
        s.split("=", 1)[1].strip('"')
        for s in Path(".env.agora.local").read_text().splitlines()
        if s.startswith("VERCEL_OIDC_TOKEN=")
    )
    for model in args.models:
        try:
            run(model, token, recovery=args.recovery)
        except (ValueError, OSError) as exc:
            print(model, exc, flush=True)
