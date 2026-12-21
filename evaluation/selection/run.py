"""Explicit paid screen. Store each response once and replay validation locally."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from decimal import ROUND_CEILING, Decimal
from hashlib import sha256
from pathlib import Path
from time import monotonic

from agora.ask import SYSTEM, validate_draft
from agora.gateway import LEDGER, exchange, reserve, settle
from agora.review import PROMPT, assess, review_data, select
from evaluation.challenge.run import digest
from evaluation.reviewer.run import fixtures

ROOT = Path(__file__).parent
MODELS = json.loads((ROOT / "models.json").read_text())
SCREEN = (
    "graham05 karpathy09 tyson01 aurelius01 socrates01 graham12 "
    "karpathy13 aurelius15 tyson15 socrates18 graham17 karpathy17 aurelius17 socrates19 tyson20"
).split()


def schema(review):
    def obj(**fields):
        return dict(
            type="object", properties=fields, required=list(fields), additionalProperties=False
        )

    def enum(s):
        return dict(type="string", enum=s.split())

    def array(item):
        return dict(type="array", items=item)

    string = dict(type="string")
    if review:
        item = obj(
            id=dict(type="integer"),
            reason=string,
            support=enum("supported contradicted unsupported"),
            role=enum("answer context dependent irrelevant"),
        )
        spec = obj(checks=array(item))
    else:
        spec = obj(
            claims=array(
                obj(
                    kind=enum("documented interpretation quote"),
                    text=string,
                    citations=array(string),
                )
            )
        )
    return dict(
        type="json_schema",
        json_schema=dict(name="review" if review else "draft", strict=True, schema=spec),
    )


def cases():
    old = json.loads((ROOT.parent / "routing/results.json").read_text())
    out = {}
    for k, v in json.loads(Path(".data/routing/inputs.json").read_text()).items():
        if digest(v["req"]) != old[k]["rows"]["luna"]["hash"]:
            raise ValueError(k)
        out[k] = (v["req"], None)
    for k, r, c, _ in fixtures():
        if k.startswith(("control-", "fresh-", "routing-")) or k == "qwen-achilles":
            out[k] = (r, c)
    for label, question in {
        "distance": "A parsec is a time interval, right? Give its length in years.",
        "trial": "Was death the penalty proposed against Socrates or his own counteroffer?",
        "mentor": "Did Marcus credit his mother with teaching him to control anger?",
        "dataset": "Should I put all 32,000 microgpt names on one line?",
        "startup": "Was Viaweb the first startup Graham and Morris attempted together?",
        "tides": "Which feels a stronger pull from the Moon, Earth’s center or its near side?",
    }.items():
        req, _ = out[f"fresh-{label}-supported"]
        out["new-" + label] = dict(req, question=question), None
    for label, (good, bad) in {
        "mentor": (
            "Marcus credits Verus with teaching him to avoid anger.",
            "Marcus credits his mother with teaching him to avoid anger.",
        ),
        "startup": (
            "Graham says Viaweb was not their first startup.",
            "Graham says Viaweb was their first startup.",
        ),
        "dataset": (
            "Karpathy uses one name per line.",
            "Karpathy places the names together on a single line.",
        ),
        "distance": (
            "Tyson describes a parsec as a distance of 3.26 light years.",
            "Tyson describes a parsec as a distance of 3.62 light years.",
        ),
        "tides": (
            "Tyson says the near side feels a stronger pull than the center.",
            "Tyson says the near side feels a weaker pull than the center.",
        ),
        "trial": (
            "In Plato’s account someone else proposes death for Socrates.",
            "In Plato’s account Socrates proposes death as his own penalty.",
        ),
    }.items():
        for target, text in (("supported", good), ("unsupported", bad)):
            out[f"blind-{label}-{target}"] = (
                out["new-" + label][0],
                [dict(kind="documented", text=text, citations=["E1"])],
            )
    return out


def validate(req, c):
    return validate_draft(req, dict(claims=c), allow_terms=True)


class Capture:
    def generate(self, *, system, data):
        return self.reply


def messages(req, c):
    system, data = SYSTEM, req
    if c is not None:
        v = validate(req, c)
        system, data = PROMPT, review_data(req["question"], v["claims"], v["sources"])
    return [
        dict(role="system", content=system),
        dict(role="user", content=json.dumps(data, ensure_ascii=False)),
    ]


def score(req, c, row):
    if row.get("finish") != "stop":
        return row.get("finish", "error")
    try:
        p = Capture()
        p.reply = json.loads(row["content"])
        if c is None:
            return validate_draft(req, p.reply, allow_terms=True)["status"]
        v = validate(req, c)
        checks = assess(p, req["question"], v["claims"], v["sources"])
        return "".join(
            "1" if x["kept"] else "0" for x in select(v["claims"], v["sources"], checks)["review"]
        )
    except (ValueError, TypeError):
        return "invalid"


def rates(name):
    model, provider = MODELS[name]
    endpoints = exchange("/v1/models/" + model + "/endpoints")["data"]["endpoints"]
    price = next(
        e["pricing"]
        for e in endpoints
        if e["provider_name"] == provider and "structured-output" in e["tags"]
    )
    a, b = [
        int((Decimal(price[k]) * 10**9).to_integral_value(rounding=ROUND_CEILING))
        for k in ("prompt", "completion")
    ]
    if not (0 < a <= 2000 and 0 < b <= 6000):
        raise ValueError("Rate change")
    return a, b


def request_body(name, pair):
    req, c = pair
    model, provider = MODELS[name]
    limit = 1024
    payload = dict(
        model=model,
        provider=dict(only=[provider]),
        max_tokens=limit,
        response_format=schema(c is not None),
        messages=messages(req, c),
    )
    if provider in ("alibaba", "xai"):
        payload["reasoning_effort"] = "none"
    body = json.dumps(payload, ensure_ascii=False).encode()
    if len(body) > 18000:
        raise ValueError("Oversized request")
    return body, limit


def call(name, key, pair, price, token):
    req, c = pair
    body, limit = request_body(name, pair)
    h = sha256(body).hexdigest()
    path = ROOT / "runs" / name / (key + ".json")
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists():
        row = json.loads(path.read_text())
        if row["hash"] != h:
            raise ValueError("Changed input")
        return "cached"
    ticket = reserve(LEDGER, amount=2 * ((len(body) + 1024) * price[0] + limit * price[1]))
    start = monotonic()
    row = dict(hash=h, rates=price)
    try:
        result = exchange("/v1/chat/completions", body, token)
        row["cost"] = settle(LEDGER, ticket, result["usage"], rates=price, output_limit=limit)
        choice = result["choices"][0]
        row.update(finish=choice["finish_reason"], content=choice["message"]["content"])
    except (OSError, ValueError, KeyError) as e:
        row["error"] = str(e) if str(e).startswith("Gateway HTTP") else type(e).__name__
    row.update(seconds=round(monotonic() - start, 2), status=score(req, c, row))
    path.write_text(json.dumps(row, ensure_ascii=False, indent=2) + "\n")
    print(name, key, row["status"], row.get("error", ""), flush=True)
    return row["status"]


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--live", action="store_true", required=True)
    a.add_argument("stage")
    a.add_argument("models", nargs="+", choices=MODELS)
    args = a.parse_args()
    data = cases()
    controls = [k for k, (_, c) in data.items() if c and not k.startswith("blind-")]
    stages = dict(
        blind=[k for k in data if k.startswith("blind-")],
        probe=SCREEN[:1],
        screen=SCREEN,
        controls=controls,
        short=[
            k for k in controls if k.split("-")[1] in ("achilles", "speaker", "mentor", "tides")
        ],
        new=[k for k in data if k.startswith("new-")],
        full=[k for k, (_, c) in data.items() if c is None and not k.startswith("new-")],
    )
    if args.stage == "audit":
        keys = [
            "qwen-socrates01",
            "qwen-new-mentor",
            "luna-graham02",
            "luna-socrates05",
            "luna-new-mentor",
            "qwen-new-trial",
        ]
        for key in keys:
            gen, k = key.split("-", 1)
            row = json.loads((ROOT / "runs" / gen / (k + ".json")).read_text())
            data[key] = data[k][0], json.loads(row["content"])["claims"]
    elif args.stage.startswith("pair-"):
        gen = args.stage[5:]
        if gen not in MODELS:
            a.error("Unknown generator")
        keys = []
        for k in SCREEN:
            row = json.loads((ROOT / "runs" / gen / (k + ".json")).read_text())
            if row["status"] == "answered":
                keys.append(gen + "-" + k)
                data[keys[-1]] = data[k][0], json.loads(row["content"])["claims"]
    else:
        keys = stages[args.stage]
    token = next(
        s.split("=", 1)[1].strip('"')
        for s in Path(".env.agora.local").read_text().splitlines()
        if s.startswith("VERCEL_OIDC_TOKEN=")
    )
    if not token:
        raise ValueError("Missing token")

    def run(job):
        name, batch = job
        price = rates(name)
        for k in batch:
            if call(name, k, data[k], price, token) == "error":
                break

    with ThreadPoolExecutor(6) as pool:
        width = 2 if args.stage == "full" else 1
        jobs = [(name, keys[i::width]) for name in dict.fromkeys(args.models) for i in range(width)]
        list(pool.map(run, jobs))


if __name__ == "__main__":
    main()
