import json
from pathlib import Path

from agora.review import select

ROOT = Path(__file__).resolve().parents[1] / "evaluation" / "reviewer"


def test_recorded_control_counts():
    for group, expected in [("control", (8, 8)), ("fresh", (5, 6))]:
        counts = []
        for label in ("supported", "unsupported"):
            paths = list((ROOT / "luna").glob(f"{group}-*-{label}.json"))
            assert len(paths) == (8 if group == "control" else 6)
            counts.append(
                sum(
                    (json.loads(p.read_text())["result"][0]["support"] == "supported")
                    == (label == "supported")
                    for p in paths
                )
            )
        assert tuple(counts) == expected


def test_recorded_partial_and_wrong_question_decisions():
    for name, status in [
        ("claude", "partial"),
        ("qwen-achilles", "partial"),
        ("routing-socrates02", "withheld"),
        ("routing-tyson03", "withheld"),
    ]:
        checks = json.loads((ROOT / "luna" / f"{name}.json").read_text())["result"]
        result = select([{"citations": ["E1"]} for _ in checks], {"E1": {}}, checks)
        assert result["status"] == status
        if status == "partial":
            assert not result["review"][1]["kept"]
