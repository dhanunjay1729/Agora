import json

import numpy as np
import pytest

from agora import chat_answer, chat_retrieval
from agora.chat import ChatStore
from agora.chat_answer import recover_sources, respond
from agora.dense import DIM, version_for


class Encoder:
    version = version_for("e5")

    def __init__(self):
        self.queries = []

    def fits_query(self, text):
        return len(text) < 100

    def query(self, text):
        self.queries.append(text)
        return np.eye(1, DIM, dtype="<f4")[0]


class Provider:
    def __init__(self, result):
        self.result = result
        self.inputs = []

    def generate(self, *, system, data):
        self.inputs.append(json.loads(data))
        return self.result


def draft(ref, text="A reviewed answer."):
    return Provider(dict(claims=[dict(kind="documented", text=text, citations=[ref])]))


def review(support="supported"):
    return Provider(dict(checks=[dict(id=1, reason="Checked", support=support, role="answer")]))


@pytest.fixture
def chat(tmp_path, monkeypatch):
    store = ChatStore(tmp_path)
    session = store.create("karpathy")
    encoder = Encoder()
    rows = [
        dict(
            person_id="karpathy",
            personality="Karpathy",
            author="Karpathy",
            speaker=None,
            kind="article",
            source_id="notes",
            id=1,
            text="Original source.",
        )
    ]

    def read(path, *, person, dense=False):
        assert path == tmp_path and person == "karpathy"
        if dense:
            return {"encoder": encoder.version}, [
                dict(r, embedding=np.eye(1, DIM, dtype="<f4").tobytes()) for r in rows
            ]
        return {}, rows

    monkeypatch.setattr(chat_retrieval, "read_index", read)
    monkeypatch.setattr(chat_answer, "read_index", read)
    return store, session, encoder, rows


def test_unanswerable_question_does_not_expose_retrieved_passages(chat):
    store, session, encoder, _ = chat
    writer, reviewer = Provider({"claims": []}), review()
    result = respond(
        store,
        session,
        "Why does a man get depressed?",
        encoder,
        draft=writer,
        reviewer=reviewer,
    )
    assert writer.inputs[0]["evidence"]
    assert not reviewer.inputs
    assert result["status"] == "insufficient"
    assert not result["claims"] and not result["sources"]
    assert not store.history(session)["turns"][-1]["claims"]


def test_rewrite_review_and_recovery(chat):
    store, session, encoder, rows = chat
    resolver = Provider(dict(action="reply", question="How to detect saturation?"))
    respond(
        store,
        session,
        "Suggest a check.",
        encoder,
        draft=draft("T1E1", "Check saturation."),
        reviewer=review(),
        resolve_with=resolver,
    )
    assert resolver.inputs == []
    rows[0]["id"] = 999
    assert recover_sources(store, session, 1)[0]["id"] == 999
    rows[0]["text"] = "Replacement source."
    with pytest.raises(ValueError, match="changed"):
        recover_sources(store, session, 1)
    gen, auditor = draft("T2E1"), review("unsupported")
    out = respond(
        store, session, "How?", encoder, draft=gen, reviewer=auditor, resolve_with=resolver
    )
    assert encoder.queries == ["Suggest a check.", "How to detect saturation?"]
    assert resolver.inputs[0]["reply"] == "Check saturation."
    assert out["status"] == "withheld" and not out["sources"]
    for sent in (gen.inputs[0], auditor.inputs[0]):
        assert sent["question"] == "How?"
        assert sent["conversation"]["resolved_question"] == "How to detect saturation?"
        assert "Check saturation." in json.dumps(sent["conversation"])
        assert "Original source." not in json.dumps(sent)
        assert "T1E1" not in json.dumps(sent)
    assert auditor.inputs[0]["passages"]["T2E1"]["text"] == "Replacement source."
    turns = store.history(session)["turns"]
    assert turns[-1]["resolved_question"] == "How to detect saturation?"
    assert turns[-1]["claims"] == [] and recover_sources(store, session, 2) == []


def test_clarification_invalid_and_stale_citation_never_commit(chat):
    store, session, encoder, _ = chat
    respond(store, session, "Compare two ideas.", encoder, draft=draft("T1E1"), reviewer=review())
    gen, auditor = draft("T1E1"), review()
    result = respond(
        store,
        session,
        "Which?",
        encoder,
        draft=gen,
        reviewer=auditor,
        resolve_with=Provider(dict(action="clarify", question="")),
    )
    assert result["status"] == "clarify" and len(encoder.queries) == 1
    assert not gen.inputs and not auditor.inputs
    with pytest.raises(ValueError, match="Unknown citation"):
        respond(store, session, "Why?", encoder, draft=gen, reviewer=auditor)
    assert not auditor.inputs
    assert encoder.queries[-2:] == ["Compare two ideas. Why?", "Why?"]
    with pytest.raises(ValueError, match="Invalid claim review"):
        respond(store, session, "Why?", encoder, draft=draft("T2E1"), reviewer=Provider({}))
    assert len(store.history(session)["turns"]) == 1


def test_topic_switch_drops_history_and_requires_independent_review(chat):
    store, session, encoder, rows = chat
    gen = draft("T1E1")
    with pytest.raises(ValueError, match="separate"):
        respond(store, session, "Topic", encoder, draft=gen, reviewer=gen)
    respond(store, session, "Topic", encoder, draft=gen, reviewer=review())
    msg = "What about Pong?"
    auditor = review()
    respond(
        store,
        session,
        msg,
        encoder,
        draft=draft("T2E1"),
        reviewer=auditor,
        resolve_with=Provider(dict(action="raw", question=msg)),
    )
    assert auditor.inputs[0]["conversation"]["history"] == []
    assert encoder.queries == ["Topic", msg]
    rows.append(dict(rows[0], id=2))
    with pytest.raises(ValueError, match="ambiguous"):
        recover_sources(store, session, 1)
    with pytest.raises(ValueError, match="Unknown"):
        recover_sources(store, store.create("karpathy"), 1)


def test_partial_claims_only_and_stale_generation(chat):
    store, session, encoder, _ = chat
    gen = draft("T1E1")
    gen.result["claims"].append(dict(kind="interpretation", text="Rejected.", citations=["T1E1"]))
    auditor = review()
    auditor.result["checks"].append(
        dict(id=2, reason="Overreach", support="unsupported", role="answer")
    )
    out = respond(store, session, "Question?", encoder, draft=gen, reviewer=auditor)
    assert out["status"] == "partial"

    class ConcurrentReview:
        def generate(self, *, system, data):
            assert "Rejected." not in data
            respond(
                store, session, "Another question?", encoder, draft=draft("T2E1"), reviewer=review()
            )
            return review().result

    with pytest.raises(ValueError, match="changed during generation"):
        respond(store, session, "Stale?", encoder, draft=draft("T2E1"), reviewer=ConcurrentReview())
    assert [t["user_message"] for t in store.history(session)["turns"]] == [
        "Question?",
        "Another question?",
    ]


def test_history_is_bounded_and_drops_whole_turns():
    turns = [dict(user_message=str(i), status="insufficient", claims=[]) for i in range(6)]
    assert [t["user"] for t in chat_answer.recent(turns)] == ["2", "3", "4", "5"]
    turns[-2]["user_message"] = "x" * 6001
    assert [t["user"] for t in chat_answer.recent(turns)] == ["5"]


def test_transcript_is_not_a_factual_source(chat):
    store, session, encoder, rows = chat
    respond(
        store,
        session,
        "Earlier?",
        encoder,
        draft=draft("T1E1", "Earlier mistake."),
        reviewer=review(),
    )
    for kind, refs in [
        ("documented", ["H1C1"]),
        ("quote", ["H1C1"]),
        ("interpretation", ["H1C1", "T2E1"]),
    ]:
        gen = Provider(dict(claims=[dict(kind=kind, text="Fact", citations=refs)]))
        with pytest.raises(ValueError, match="separate interpretation"):
            respond(store, session, "True?", encoder, draft=gen, reviewer=review())
    gen = Provider(
        dict(
            claims=[
                dict(kind="interpretation", text="Earlier I said something.", citations=["H1C1"])
            ]
        )
    )
    audit = review()
    respond(store, session, "What did you say?", encoder, draft=gen, reviewer=audit)
    assert audit.inputs[0]["passages"] == {}
    assert audit.inputs[0]["prior_replies"]["H1C1"]["text"] == "Earlier mistake."
    assert (
        recover_sources(ChatStore(store.path.parent), session, 2)[0]["text"] == "Earlier mistake."
    )
    rejected = respond(
        store, session, "Is that true?", encoder, draft=gen, reviewer=review("unsupported")
    )
    assert rejected["status"] == "withheld"


def test_history_references_exclude_user_rewrites_and_withheld_turns():
    from agora.transcript import replies

    history = [
        dict(status="answered", user="user text", assistant=[dict(text="reviewed")]),
        dict(status="withheld", user="more text", assistant=[dict(text="discarded")]),
    ]
    refs = replies(dict(person="graham", conversation=dict(history=history, resolved_question="x")))
    assert list(refs) == ["H2C1"]
    assert refs["H2C1"]["text"] == "reviewed"


def test_older_reply_survives_an_unanswered_turn(chat):
    store, session, encoder, _ = chat
    respond(
        store,
        session,
        "Suggest a check.",
        encoder,
        draft=draft("T1E1", "Check saturation."),
        reviewer=review(),
    )
    respond(
        store,
        session,
        "Predict my loss.",
        encoder,
        draft=Provider({"claims": []}),
        reviewer=review(),
    )
    resolver = Provider(dict(action="reply", question="How do I check saturation?"))
    writer = draft("T3E1")
    respond(
        store,
        session,
        "How do I do the first check?",
        encoder,
        draft=writer,
        reviewer=review(),
        resolve_with=resolver,
    )
    assert resolver.inputs == [
        dict(
            history=["Suggest a check.", "Predict my loss."],
            earlier_replies=["Check saturation."],
            reply="",
            message="How do I do the first check?",
        )
    ]
    assert encoder.queries[-1] == "How do I check saturation?"
    assert list(writer.inputs[0]["evidence"]) == ["T3E1"]


def test_continuity_cases_keep_referents_without_exposing_labels():
    from agora.resolver import prompt
    from evaluation.memory.continuity import CASES, baseline, history_for, missing

    assert len(CASES) == 12
    assert missing(baseline) == ["karpathy", "graham", "tyson", "aurelius"]
    assert not missing(prompt)
    for _, _, _, message, *pairs in CASES:
        assert len(pairs) == 4
        _, data = prompt(history_for(pairs), message)
        assert set(data) == {"history", "earlier_replies", "reply", "message"}
        assert data["earlier_replies"] + [data["reply"]] == [r or "" for _, r in pairs]


def test_no_reply_can_be_inferred_from_only_abstentions(chat):
    store, session, encoder, _ = chat
    for message in ("Forecast my loss.", "Exactly?"):
        respond(store, session, message, encoder, draft=Provider({"claims": []}), reviewer=review())
    before = encoder.queries.copy()
    result = respond(
        store,
        session,
        "What did you say?",
        encoder,
        draft=draft("T3E1"),
        reviewer=review(),
        resolve_with=Provider(dict(action="reply", question="Invented topic?")),
    )
    assert result["status"] == "clarify"
    assert encoder.queries == before


def test_older_replies_dropped_on_topic_switch(chat):
    store, session, encoder, _ = chat
    for turn in (1, 2):
        respond(
            store,
            session,
            "Suggest a check.",
            encoder,
            draft=draft(f"T{turn}E1", "Check saturation."),
            reviewer=review(),
        )
    message = "How do I tokenize text?"
    writer = draft("T3E1")
    auditor = review()
    respond(
        store,
        session,
        message,
        encoder,
        draft=writer,
        reviewer=auditor,
        resolve_with=Provider(dict(action="raw", question="Unrelated rewrite")),
    )
    for provider in (writer, auditor):
        assert provider.inputs[0]["conversation"]["history"] == []
        assert "saturation" not in json.dumps(provider.inputs)
    assert encoder.queries[-1] == message
