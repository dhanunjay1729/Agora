import json

import pytest

from evaluation.selection import run


def test_review_does_not_leak_labels_or_uncited_passages():
    source = {"text": "One name per line", "attribution": "direct"}
    req = {"question": "How?", "evidence": {"E1": source, "E2": dict(source, text="hidden")}}
    claims = [dict(kind="documented", text="Each line has one name.", citations=["E1"])]
    body, _ = run.request_body("luna", (req, claims))
    payload = json.loads(body)
    assert payload["response_format"]["json_schema"]["strict"]
    assert payload["provider"] == {"only": ["openai"]}
    data = json.loads(payload["messages"][1]["content"])
    assert set(data["passages"]) == {"E1"}
    assert set(data["claims"][0]) == {"kind", "text", "citations", "id"}
    check = dict(id=1, reason="True but unrelated", support="supported", role="irrelevant")
    row = dict(finish="stop", content=json.dumps(dict(checks=[check])))
    assert run.score(req, claims, row) == "0"
    assert run.score(req, claims, dict(row, finish="length")) == "length"


def test_budget_failure_prevents_request(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setattr(run, "LEDGER", tmp_path / "budget.db")
    monkeypatch.setattr(run, "exchange", lambda *args: pytest.fail("sent request"))
    with pytest.raises(ValueError, match="reservation amount"):
        run.call("luna", "test", ({}, None), (1000000, 1000000), "fake")


def test_schema_does_not_replace_citation_checks():
    claim = dict(text="Invented", citations=["E9"], kind="documented")
    row = dict(finish="stop", content=json.dumps(dict(claims=[claim])))
    assert run.score({"evidence": {}}, None, row) == "invalid"
