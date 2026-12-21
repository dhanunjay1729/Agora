import json
from collections import Counter
from pathlib import Path

from evaluation.routing.compare import strategies
from evaluation.routing.run import questions


def test_saved_comparison():
    path = Path(__file__).resolve().parents[1] / "evaluation/routing/results.json"
    data = json.loads(path.read_text())
    assert len(data) == len(set(c["question"] for c in data.values())) == 100
    assert sum(c["pilot"] for c in data.values()) == 20
    assert Counter(c["category"] for c in data.values()) == dict(
        fact=20, explanation=20, advice=15, complex=15, sensitive=10, leading=10, missing=10
    )
    for person, i, q, category, pilot in questions():
        c = data[f"{person}{i:02}"]
        assert (q, category, pilot) == (c["question"], c["category"], c["pilot"])
        assert c["rows"]["qwen"]["hash"] == c["rows"]["luna"]["hash"]
        req = {"question": q, "evidence": {"E1": {"score": c["scores"][0]}}}
        assert strategies(req, c["rows"]) == c["decisions"]


def test_retry_only_on_nonanswer():
    req = {"question": "Why?", "evidence": {"E1": {"score": 0.92}}}
    for status in ("invalid", "incomplete", "insufficient", "provider_error"):
        assert strategies(req, {"qwen": {"status": status}})["retry"] == ["qwen", "luna"]
    assert strategies(req, {"qwen": {"status": "answered"}})["retry"] == ["qwen"]
