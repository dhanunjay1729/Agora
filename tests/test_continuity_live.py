def test_failed_trial_keeps_raw_decision(monkeypatch):
    from evaluation.memory import continuity_live as live

    def fail(case, build, encoder, profiles, budget, row):
        row["decision"] = dict(action="raw", question="wrong")
        raise ValueError("Invalid raw or clarification output")

    monkeypatch.setattr(live, "trial", fail)
    row = live.measure(10, None, live.baseline, None, None, None)
    assert row["status"] == "error" and row["decision"]["question"] == "wrong"
