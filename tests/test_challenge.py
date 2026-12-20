import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "evaluation/challenge"


def load(name):
    return json.loads((ROOT / f"{name}.json").read_text())


def test_shared_inputs_and_review_decisions():
    for key in load("cases"):
        rows = [load(f"{name}-{key}") for name in ("luna", "deepseek", "qwen", "grok")]
        assert len({row["hash"] for row in rows}) == 1
        for row in rows:
            claims = json.loads(row["content"])["claims"]
            if row["status"] in ("passed", "withheld"):
                assert len(row["votes"]) == len(claims) > 0
                assert (row["status"] == "passed") == all(
                    vote == "supported" for vote in row["votes"]
                )
            else:
                assert "votes" not in row
                assert row["status"] == ("invalid" if claims else "insufficient")


def test_recorded_confusion_matrix():
    controls = [load(p.stem) for p in ROOT.glob("control-*.json")]
    assert Counter((r["expected"], r["votes"][0]) for r in controls) == {
        ("supported", "supported"): 3,
        ("supported", "unsupported"): 5,
        ("unsupported", "supported"): 2,
        ("unsupported", "unsupported"): 6,
    }
    assert load("replay")["votes"][1] == "supported"
