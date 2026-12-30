import json

import pytest

from agora.ask import SYSTEM, answer
from agora.personality import guided_system
from agora.pilot import digest


def test_guidance_is_local_to_draft_and_exact_evidence():
    row = dict(person_id="p", source_id="s", author="A", attribution="author", text="sample")
    request = dict(person="p", question="why", evidence={"E1": row})
    ref = dict(source="s", author="A", attribution="author", fingerprint=digest("sample"))
    profiles = {"p": {"pattern": dict(reasoning="private cue", evidence=[ref])}}

    class Draft:
        def generate(self, *, system, data):
            assert "private cue" in system and "private cue" not in data
            return dict(claims=[dict(text="claim", kind="interpretation", citations=["E1"])])

    class Review:
        def generate(self, *, system, data):
            assert "private cue" not in system + data
            assert list(json.loads(data)["passages"]) == ["E1"]
            return dict(checks=[dict(id=1, support="unsupported", role="answer", reason="no")])

    with pytest.raises(ValueError, match="separate"):
        answer(request, Draft(), profiles=profiles)
    assert answer(request, Draft(), reviewer=Review(), profiles=profiles)["status"] == "withheld"
    for key in row:
        changed = dict(request, evidence={"E1": {**row, key: "other"}})
        assert guided_system(SYSTEM, changed, profiles) == SYSTEM


def test_voice_only_on_matched_cues():
    from agora.personality import voiced_system

    ref = dict(source="s", author="Plato", attribution="source account", fingerprint=digest("t"))
    row = dict(
        person_id="socrates", source_id="s", author="Plato", attribution="source account", text="t"
    )
    request = dict(person="socrates", evidence={"E1": row})
    profiles = {"socrates": {"limits": dict(reasoning="Check assumptions", evidence=[ref])}}
    assert voiced_system(SYSTEM, request, {}) == SYSTEM
    system = voiced_system(SYSTEM, request, profiles)
    assert "labeled simulation" in system and "Plato" in system
    assert "Use third person." not in system and "first person" in system
    assert "Use third person." in SYSTEM


def test_uncited_voice_followup_blocks_draft_before_review():
    from agora.ask import validate_draft

    request = dict(
        question="Does criticism prove expertise?",
        evidence={"E1": dict(attribution="source account", author="Plato", text="Passage")},
    )
    draft = dict(
        claims=[
            dict(kind="documented", text="Plato describes questioning.", citations=["E1"]),
            dict(kind="interpretation", text="What would prove expertise?", citations=[]),
        ]
    )
    with pytest.raises(ValueError, match="Missing citations"):
        validate_draft(request, draft, object())


def test_draft_requires_citations_but_permits_abstention():
    from agora.schema import schema

    claims = schema(False)["json_schema"]["schema"]["properties"]["claims"]
    assert claims.get("minItems", 0) == 0
    assert "citations" in claims["items"]["required"]
    assert claims["items"]["properties"]["citations"]["minItems"] == 1
    assert "minItems" not in schema(True)["json_schema"]["schema"]["properties"]["checks"]


def test_experience_compares_distinct_prompts_only():
    from agora.personality import load_profiles
    from evaluation.reasoning.experience import variants

    profiles = load_profiles()
    assert set(profiles) >= {"socrates", "graham", "aurelius", "tyson", "karpathy"}
    request = dict(person="graham", evidence={})
    assert not list(variants(request, profiles))
    row = dict(person_id="graham", source_id="s", author="A", attribution="author", text="t")
    request["evidence"]["E1"] = row
    assert list(dict(variants(request, profiles))) == ["standard"]
    ref = dict(source="s", author="A", attribution="author", fingerprint=digest("t"))
    matched = {"graham": {"pattern": dict(reasoning="test", evidence=[ref])}}
    assert list(dict(variants(request, matched))) == ["standard", "reasoning", "voice"]


def test_trial_guards_output_and_spending(tmp_path, monkeypatch):
    from evaluation.reasoning import experience_trial as trial

    def fake_answer(request, draft, reviewer, **kwargs):
        assert draft.budget is reviewer.budget
        assert draft.budget.cap == 30_000_000
        assert draft.budget.max_calls == 48
        return {"status": "insufficient", "claims": []}

    monkeypatch.setattr(trial, "answer", fake_answer)
    jobs = [("test", {}, "standard", {})]
    path = tmp_path / "trial.jsonl"
    trial.run(jobs, path)
    assert json.loads(path.read_text())["result"]["status"] == "insufficient"
    with pytest.raises(FileExistsError):
        trial.run(jobs, path)
