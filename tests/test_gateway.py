from concurrent.futures import ThreadPoolExecutor

import pytest

from agora import gateway as g


def test_concurrent_budget(tmp_path):
    path = tmp_path / "ledger"

    def attempt(_):
        try:
            return g.reserve(path)
        except ValueError:
            return None

    with ThreadPoolExecutor(6) as pool:
        tickets = list(filter(None, pool.map(attempt, range(15))))
    assert len(tickets) == g.LIMIT // g.HOLD
    usage = {"prompt_tokens": 100, "completion_tokens": 10, "cost": "0.0000140001"}
    assert g.settle(path, tickets[0], usage) == 14001
    with pytest.raises(ValueError):
        g.settle(path, tickets[0], usage)
    g.reserve(path)
    with pytest.raises(ValueError):
        g.reserve(path)


def test_unknown_usage_keeps_hold(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "LIMIT", g.HOLD)
    path = tmp_path / "ledger"
    ticket = g.reserve(path)
    with pytest.raises(ValueError):
        g.settle(path, ticket, {})
    with pytest.raises(ValueError):
        g.reserve(path)


def test_live_timeout_never_retries(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(g, "LEDGER", tmp_path / "ledger")
    monkeypatch.setattr(g, "LIMIT", g.HOLD)
    (tmp_path / ".env.agora.local").write_text("VERCEL_OIDC_TOKEN=test")
    posts = []

    def exchange(path, body=None, token=None):
        if not body:
            return {
                "data": [
                    {
                        "id": g.MODEL,
                        "context_window": g.WINDOW,
                        "pricing": {"input": "0.0000001", "output": "0.0000004"},
                    }
                ]
            }
        posts.append(path)
        raise TimeoutError

    monkeypatch.setattr(g, "exchange", exchange)
    with pytest.raises(TimeoutError):
        g.Gateway().generate(system="instructions", data="{}")
    with pytest.raises(ValueError, match="budget"):
        g.Gateway().generate(system="instructions", data="{}")
    assert posts == ["/v1/chat/completions"]


def test_two_call_total(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(g, "LEDGER", tmp_path / "ledger")
    (tmp_path / ".env.agora.local").write_text("VERCEL_OIDC_TOKEN=test")

    def exchange(path, body=None, token=None):
        if not body:
            return {
                "data": [
                    {
                        "id": g.MODEL,
                        "context_window": g.WINDOW,
                        "pricing": {"input": "0.0000001", "output": "0.0000004"},
                    }
                ]
            }
        return {
            "usage": {"prompt_tokens": 100, "completion_tokens": 10},
            "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}],
        }

    monkeypatch.setattr(g, "exchange", exchange)
    gateway = g.Gateway()
    for _ in range(2):
        gateway.generate(system="instructions", data="{}")
    assert gateway.billing["charged_nano_usd"] == 28000
    assert len(gateway.billing["calls"]) == 2


def test_pilot_rates_and_output_limit(tmp_path):
    path = tmp_path / "ledger"
    usage = {"prompt_tokens": 1000, "completion_tokens": 1500}
    ticket = g.reserve(path)
    with pytest.raises(ValueError):
        g.settle(path, ticket, usage)
    assert g.settle(path, ticket, usage, rates=(2000, 6000), output_limit=2048) == 11000000
    with pytest.raises(ValueError):
        g.settle(
            path,
            g.reserve(path),
            dict(usage, prompt_tokens=100000),
            rates=(2000, 6000),
            output_limit=2048,
        )


def test_bounded_hold_cannot_be_overdrawn(tmp_path):
    ledger = tmp_path / "ledger"
    for amount in (0, -1, g.HOLD + 1):
        with pytest.raises(ValueError):
            g.reserve(ledger, amount=amount)
    ticket = g.reserve(ledger, amount=500)
    with pytest.raises(ValueError):
        g.settle(ledger, ticket, {"prompt_tokens": 2, "completion_tokens": 1})
    assert g.settle(ledger, ticket, {"prompt_tokens": 1, "completion_tokens": 1}) == 500


def test_luna_review_is_pinned_and_metered(monkeypatch, tmp_path):
    import json

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(g, "LEDGER", tmp_path / "ledger")
    (tmp_path / ".env.agora.local").write_text("VERCEL_OIDC_TOKEN=test")

    def exchange(path, body=None, token=None):
        if body is None:
            return {
                "data": [
                    {
                        "id": g.LUNA,
                        "context_window": 1050000,
                        "pricing": {"input": "0.0000001", "output": "0.0000005"},
                    }
                ]
            }
        payload = json.loads(body)
        assert payload["model"] == g.LUNA and payload["provider"]["only"] == ["openai"]
        return {
            "usage": {"prompt_tokens": 100, "completion_tokens": 10},
            "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}],
        }

    monkeypatch.setattr(g, "exchange", exchange)
    reviewer = g.Gateway(luna=True)
    reviewer.generate(system="review", data="{}")
    assert reviewer.billing["charged_nano_usd"] == 15000
    with pytest.raises(ValueError, match="short-context"):
        reviewer.generate(system="review", data="z" * 25000)


@pytest.mark.parametrize("contract", ["draft", "review"])
def test_selection_contract_matches_live(monkeypatch, tmp_path, contract):
    import json

    from evaluation.selection.run import request_body

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(g, "LEDGER", tmp_path / "ledger")
    (tmp_path / ".env.agora.local").write_text("VERCEL_OIDC_TOKEN=test")
    req = {
        "question": "What’s supported?",
        "evidence": {"E1": {"text": "A parsec measures distance.", "attribution": "direct"}},
    }
    claims = [{"kind": "documented", "text": "Distance.", "citations": ["E1"]}]
    body, limit = request_body("luna", (req, claims if contract == "review" else None))

    def exchange(path, body=None, token=None):
        if body is None:
            return {
                "data": [
                    {
                        "id": g.LUNA,
                        "context_window": 1050000,
                        "pricing": {"input": "0.0000001", "output": "0.0000005"},
                    }
                ]
            }
        assert json.loads(body) == expected
        return {
            "usage": {"prompt_tokens": 100, "completion_tokens": 10},
            "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}],
        }

    expected = json.loads(body)
    assert limit == 1024
    monkeypatch.setattr(g, "exchange", exchange)
    system, data = [m["content"] for m in expected["messages"]]
    g.Gateway(luna=True, contract=contract).generate(system=system, data=data)
