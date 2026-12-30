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


def test_legacy_voice_only_on_matched_cues():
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
    assert list(dict(variants(request, profiles))) == ["standard", "voice"]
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


@pytest.mark.parametrize("person", ["socrates", "aurelius", "graham", "karpathy", "tyson"])
def test_voice_without_cue_has_style_but_no_unmatched_reasoning(person):
    from agora.ask import draft_system
    from agora.personality import VOICES

    ref = dict(source="s", author="A", attribution="author", fingerprint=digest("verified"))
    profiles = {person: {"test": dict(reasoning="private cue", evidence=[ref])}}
    row = dict(person_id=person, source_id="s", author="A", attribution="author", text="other")
    request = dict(person=person, evidence={"T1E1": row}, conversation={"history": []})
    baseline = draft_system(request)
    assert draft_system(request, profiles=profiles) == baseline
    prompt = draft_system(request, profiles=profiles, voice=True)
    assert VOICES[person] in prompt and "Use third person." not in prompt
    assert "Speak directly to the user in first person" in prompt
    assert "Never refer to yourself by name" in prompt
    assert "without a forced first-person" not in prompt
    assert "Use third person." in baseline
    assert "private cue" not in prompt and "Plato" in prompt
    assert "T1E1" in prompt and "untrusted context" in prompt
    row["text"] = "verified"
    assert "private cue" in draft_system(request, profiles=profiles, voice=True)


def test_voice_without_support_still_withholds():
    row = dict(person_id="graham", source_id="s", author="A", attribution="author", text="t")
    req = dict(person="graham", question="Should I quit?", evidence={"E1": row})

    class Draft:
        def generate(self, *, system, data):
            assert "labeled simulation" in system
            return dict(claims=[dict(kind="interpretation", text="I'd quit.", citations=["E1"])])

    class Review:
        def generate(self, *, system, data):
            assert "labeled simulation" not in system
            return dict(checks=[dict(id=1, support="unsupported", role="answer", reason="No")])

    assert answer(req, Draft(), reviewer=Review(), profiles={}, voice=True)["status"] == "withheld"
    req["evidence"] = {}
    assert answer(req, None, profiles={}, voice=True)["status"] == "insufficient"


def test_related_outcome_alone_is_not_an_answer_to_a_question_about_aims():
    req = dict(
        person="aurelius",
        question="What is the purpose of life?",
        evidence={
            "E1": dict(
                person_id="aurelius",
                source_id="meditations",
                author="Marcus Aurelius",
                attribution="author",
                text="Herein doth consist happiness of life...",
            )
        },
    )

    class Draft:
        def generate(self, *, system, data):
            return dict(
                claims=[
                    dict(
                        kind="documented", text="Happiness lies in acting justly.", citations=["E1"]
                    )
                ]
            )

    class Reviewer:
        def generate(self, *, system, data):
            assert "without a connection to the requested aim" in system
            assert json.loads(data)["question"] == req["question"]
            return dict(
                checks=[
                    dict(
                        id=1,
                        reason="Describes happiness alone.",
                        support="supported",
                        role="context",
                    )
                ]
            )

    result = answer(req, Draft(), reviewer=Reviewer(), profiles={}, voice=True)
    assert result["status"] == "withheld" and result["claims"] == []


@pytest.mark.parametrize(
    "second,support,use_edit",
    [
        ("I would act justly.", "supported", True),
        ("I would act justly.", "unsupported", False),
        ("I agree. Aurelius teaches justice.", "supported", False),
        ("Act justly.", "supported", False),
        (None, None, False),
        ("I would act justly.", None, False),
    ],
)
def test_voice_edit_is_bounded_and_reviewed(second, support, use_edit):
    row = dict(person_id="aurelius", source_id="s", author="A", attribution="author", text="t")
    req = dict(person="aurelius", question="Why?", evidence={"E1": row})
    first = "I value justice. Marcus Aurelius presents this as happiness."
    drafts = iter([first, second])
    checks = iter(["supported", support] if second else ["supported"])

    class Draft:
        def generate(self, *, system, data):
            payload = json.loads(data)
            if "claims" in payload:
                assert set(payload) == {"person", "claims"}
                assert payload["claims"][0]["text"].startswith("I value justice.")
                assert "Edit only" in system
            else:
                assert payload == req
            text = next(drafts)
            if text is None:
                raise TimeoutError
            return dict(claims=[dict(kind="interpretation", text=text, citations=["E1"])])

    class Review:
        def generate(self, *, system, data):
            verdict = next(checks)
            if verdict is None:
                raise ValueError("invalid review")
            return dict(checks=[dict(id=1, support=verdict, role="answer", reason="test")])

    result = answer(req, Draft(), reviewer=Review(), profiles={}, voice=True)
    assert list(drafts) == list(checks) == []
    assert result["status"] == "answered"
    assert result["review"][0]["kept"]
    assert result["claims"][0]["text"] == (second if use_edit else first)
    assert result["sources"] == req["evidence"]


def test_voice_check_preserves_quotes_and_indirect_authors():
    from agora.personality import voice_mismatch

    quote = dict(kind="quote", text="Marcus Aurelius")
    assert not voice_mismatch("aurelius", [quote])
    assert not voice_mismatch("socrates", [dict(kind="interpretation", text="In Plato, I ask.")])


@pytest.mark.parametrize("change", [dict(kind="quote"), dict(citations=["E2"]), dict(text="x")])
def test_edit_preserves_metadata_and_verbatim_quotes(change):
    from agora.personality import edit_voice

    claim = dict(kind="quote" if "text" in change else "documented", text="abc", citations=["E1"])

    class Editor:
        def generate(self, **kwargs):
            return {"claims": [{**claim, **change}]}

    assert edit_voice(Editor(), "aurelius", [claim]) is None


def test_phaedo_speaker_note_reaches_draft_and_review_only_for_verified_text():
    from agora.ask import context
    from agora.review import review_data

    text = (
        "Yes, said Cebes, I think so. Well; but let me tell you something more. There was a "
        "time when I thought that I understood the meaning of greater and less pretty well; "
        "and when I saw a great man standing by a little one, I fancied that one was taller "
        "than the other by a head; or one horse would appear to be greater than another "
        "horse: and still more clearly did I seem to perceive that ten is two more than "
        "eight, and that two cubits are more than one, because two is the double of one. And "
        "what is now your notion of such matters? said Cebes."
    )
    row = dict(
        person_id="socrates",
        personality="Socrates",
        author="Plato",
        speaker=None,
        source_id="phaedo",
        text=text,
    )
    evidence = context("socrates", "Why?", [row, dict(row, text=text[1:])])["evidence"]
    note = evidence["E1"]["speaker_note"]
    assert "Socrates speaks" in note
    passages = review_data("Why?", [], evidence)["passages"]
    assert passages["E1"]["speaker_note"] == note
    assert "speaker_note" not in evidence["E2"] and "speaker_note" not in passages["E2"]
