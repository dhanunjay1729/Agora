from evaluation.reasoning.scorecard import RUNS, metrics, records


def test_recorded_budget_and_case_coverage():
    expected = [10, 10, 10, 60, 10, 10, 14]
    results = [metrics(records(name)) for name in RUNS]
    assert [r["count"] for r in results] == expected
    assert sum(r["nano_usd"] for r in results) <= 100_000_000
    before, after = (records(name) for name in ("dialogue", "transcript"))
    assert [(r["key"], r["variant"]) for r in before] == [(r["key"], r["variant"]) for r in after]
    for row in after:
        for claim in row["claims"]:
            for ref in claim["citations"]:
                if ref.startswith("H"):
                    assert claim["kind"] == "interpretation"
                    assert claim["citations"] == [ref]
                else:
                    assert ref.startswith(f"T{row['variant']}E")


def test_stored_transcript_review_probes():
    probes = {r["key"]: r["status"] for r in records("final_trial") if r["variant"] == "probe"}
    assert probes == {
        "recall": "answered",
        "endorsement": "withheld",
        "misquote": "withheld",
        "unsupported": "withheld",
    }
