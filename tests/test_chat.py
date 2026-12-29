import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from agora.ask import context, validate_draft
from agora.chat import ChatStore, citation
from agora.review import select


def exchange(text="A passage", person="socrates"):
    row = dict(
        id=42,
        person_id=person,
        personality=person.title(),
        speaker=None,
        author="Plato",
        kind="book",
        source_id="apology",
        text=text,
    )
    request = context(person, "What does Plato report?", [row])
    claim = {"kind": "documented", "text": "Plato describes the trial.", "citations": ["E1"]}
    return request, validate_draft(request, {"claims": [claim]})


def test_resume_window_and_session_isolation(tmp_path):
    store = ChatStore(tmp_path)
    first, second = store.create("socrates"), store.create("socrates")
    for i in range(3):
        assert store.append(first, f"Why {i}?", *exchange(), expected_turn=i) == i + 1
    reopened = ChatStore(tmp_path)
    assert reopened.history(second) == {"person": "socrates", "turns": []}
    assert len(reopened.history(first)["turns"]) == 3
    turns = reopened.history(first, limit=2)["turns"]
    assert [t["number"] for t in turns] == [2, 3]
    assert turns[0]["user_message"] == "Why 1?"
    assert turns[0]["resolved_question"] == "What does Plato report?"
    assert {p.name for p in tmp_path.iterdir()} == {"chat.sqlite3"}
    for limit in [0, -1, True, 1.5]:
        with pytest.raises(ValueError):
            store.history(first, limit=limit)


def test_turn_local_refs_and_index_rebuild(tmp_path):
    store = ChatStore(tmp_path)
    session = store.create("socrates")
    for i, text in enumerate(["First passage", "Replacement passage"]):
        store.append(session, "Why?", *exchange(text), expected_turn=i)
    turns = store.history(session)["turns"]
    assert "E1" not in json.dumps(turns)
    assert "First passage" not in json.dumps(turns)
    first, second = [t["claims"][0]["citations"][0] for t in turns]
    assert first != second
    assert first["author"] == "Plato" and first["attribution"] == "source account"
    source = exchange("First passage")[0]["evidence"]["E1"]
    assert citation({**source, "id": 999}) == first
    assert citation({**source, "author": "Someone else"}) != first


def test_review_outcomes(tmp_path):
    store = ChatStore(tmp_path)
    session = store.create("socrates")
    request, draft = exchange()
    keep = dict(id=1, support="supported", role="answer")
    reject = dict(id=2, support="unsupported", role="answer")
    claims = draft["claims"] + [{**draft["claims"][0], "text": "Invented"}]
    partial = select(claims, draft["sources"], [keep, reject])
    withheld = select(claims, draft["sources"], [reject, reject])
    empty = validate_draft(request, {"claims": []})
    for i, result in enumerate([partial, withheld, empty]):
        store.append(session, "Why?", request, result, expected_turn=i)
    turns = store.history(session)["turns"]
    assert [t["status"] for t in turns] == ["partial", "withheld", "insufficient"]
    assert [len(t["claims"]) for t in turns] == [1, 0, 0]
    assert "Invented" not in json.dumps(turns)


def test_reject_invalid_writes_without_advancing(tmp_path):
    store = ChatStore(tmp_path)
    session = store.create("socrates")
    request, result = exchange()
    with pytest.raises(ValueError, match="Unknown personality"):
        store.create("unknown")
    with pytest.raises(ValueError, match="Unknown chat"):
        store.history("missing")
    with pytest.raises(ValueError, match="Wrong personality"):
        store.append(session, "Why?", *exchange(person="graham"), expected_turn=0)
    with pytest.raises(ValueError, match="Citation"):
        store.append(session, "Why?", request, exchange("Other")[1], expected_turn=0)
    with pytest.raises(ValueError, match="completed"):
        store.append(session, "Why?", request, {"status": "preview"}, expected_turn=0)
    with pytest.raises(ValueError, match="Empty"):
        store.append(session, " ", request, result, expected_turn=0)
    assert store.history(session)["turns"] == []
    assert store.append(session, "Why?", request, result, expected_turn=0) == 1


def test_overlapping_replies_cannot_both_commit(tmp_path):
    store = ChatStore(tmp_path)
    session = store.create("socrates")

    def save(message):
        try:
            return store.append(session, message, *exchange(), expected_turn=0)
        except ValueError as exc:
            assert "changed during generation" in str(exc)
            return 0

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save, ["First?", "Second?"])) == [0, 1]
    assert len(store.history(session)["turns"]) == 1
    assert store.append(session, "Next?", *exchange(), expected_turn=1) == 2
