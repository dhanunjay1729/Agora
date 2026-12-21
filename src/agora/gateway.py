"""Meter a single text-only Gateway route. Monetary units are USD nanodollars."""

import json
import sqlite3
from contextlib import closing
from decimal import ROUND_CEILING, Decimal
from http.client import HTTPSConnection
from pathlib import Path

MODEL = "google/gemini-2.5-flash-lite"
LIMIT = 1_000_000_000
OUTPUT = 1024
WINDOW = 1_048_576
HOLD = WINDOW * 100 + OUTPUT * 400
LEDGER = Path(__file__).resolve().parents[2] / ".data" / "gateway.sqlite3"


def reserve(path, *, amount=None):
    amount = HOLD if amount is None else amount
    if type(amount) is not int or not 0 < amount <= HOLD:
        raise ValueError("Invalid reservation amount")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS calls(id INTEGER PRIMARY KEY, "
            "amount INTEGER NOT NULL, settled INTEGER NOT NULL DEFAULT 0)"
        )
        used = db.execute("SELECT coalesce(sum(amount),0) FROM calls").fetchone()[0]
        if used + amount > LIMIT:
            raise ValueError("Insufficient Agora budget for another reservation")
        return db.execute("INSERT INTO calls(amount) VALUES(?)", (amount,)).lastrowid


def settle(path, ticket, usage, *, rates=(100, 400), output_limit=OUTPUT):
    prompt, output = usage.get("prompt_tokens"), usage.get("completion_tokens")
    if not (
        type(prompt) is int
        and 0 < prompt <= WINDOW
        and type(output) is int
        and 0 <= output <= output_limit
    ):
        raise ValueError("Invalid token usage; reservation retained")
    amount = prompt * rates[0] + output * rates[1]
    if not 0 < amount <= HOLD:
        raise ValueError("Unexpected usage; reservation retained")
    if "cost" in usage:
        cost = Decimal(str(usage["cost"])) * LIMIT
        if not cost.is_finite() or not 0 <= cost <= HOLD:
            raise ValueError("Unexpected Gateway cost")
        amount = max(amount, int(cost.to_integral_value(rounding=ROUND_CEILING)))
    with closing(sqlite3.connect(path)) as db, db:
        if (
            db.execute(
                "UPDATE calls SET amount=?,settled=1 WHERE id=? AND settled=0 AND amount>=?",
                (amount, ticket, amount),
            ).rowcount
            != 1
        ):
            raise ValueError("Invalid reservation")
    return amount


def exchange(path, body=None, token=None):
    with closing(HTTPSConnection("ai-gateway.vercel.sh", timeout=45)) as conn:
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        conn.request("POST" if body else "GET", path, body, headers)
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"Gateway HTTP {response.status}; check OIDC and project budget")
        return json.load(response)


class Gateway:
    def __init__(self):
        self.billing = {"model": MODEL, "charged_nano_usd": 0, "calls": []}

    def generate(self, *, system, data):
        lines = Path(".env.agora.local").read_text().splitlines()
        token = next(
            (s.split("=", 1)[1].strip('"') for s in lines if s.startswith("VERCEL_OIDC_TOKEN=")), ""
        )
        if not token:
            raise ValueError("Missing Agora OIDC token")
        catalog = exchange("/v1/models")["data"]
        model = next((m for m in catalog if m["id"] == MODEL), {})
        rates = model.get("pricing", {})
        if (
            model.get("context_window") != WINDOW
            or rates.get("input") != "0.0000001"
            or rates.get("output") != "0.0000004"
        ):
            raise ValueError("Gateway pricing or context changed; review budget")
        body = json.dumps(
            {
                "model": MODEL,
                "max_tokens": OUTPUT,
                "temperature": 0,
                "provider": {"only": ["google"]},
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": data},
                ],
            }
        ).encode()
        ticket = reserve(LEDGER)
        response = exchange("/v1/chat/completions", body, token)
        usage = response["usage"]
        amount = settle(LEDGER, ticket, usage)
        self.billing["charged_nano_usd"] += amount
        self.billing["calls"].append(
            {
                "charged_nano_usd": amount,
                "usage": {
                    k: usage[k]
                    for k in ("prompt_tokens", "completion_tokens", "cost")
                    if k in usage
                },
            }
        )
        choice = response["choices"][0]
        if choice["finish_reason"] != "stop":
            raise ValueError("Incomplete answer")
        return json.loads(choice["message"]["content"])
