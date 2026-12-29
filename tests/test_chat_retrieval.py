import json

import pytest

from agora.chat_retrieval import blend, window_query
from agora.dense import Encoder
from agora.depth import evidence
from evaluation.memory.run import HERE
from evaluation.memory.windows import summarize


def test_history_budget_preserves_whole_question_and_e5_prefix():
    encoder = object.__new__(Encoder)
    encoder.query_prefix = "query: "
    encoder.limit = 3
    encoder._length = lambda s: len(s.split())
    turns = [{"user_message": "Earlier"}, {"user_message": "Pong", "claims": ["noise"]}]
    assert window_query("Why?", turns, 0, encoder) == "Why?"
    assert window_query("Why?", turns, 4, encoder) == "Pong Why?"
    assert window_query("Why now?", turns, 1, encoder) == "Why now?"
    with pytest.raises(ValueError, match="exceeds"):
        window_query("Too many words", turns, 1, encoder)
    with pytest.raises(ValueError, match="blank"):
        window_query(" ", turns, 1, encoder)
    with pytest.raises(ValueError, match="window"):
        window_query("Why?", turns, -1, encoder)


def test_blend_preserves_rank_and_deduplicates():
    assert blend([1, 2, 3], [4, 5, 6]) == [1, 2, 4]
    assert blend([1, 2, 3], [1, 4, 5]) == [1, 2, 3]
    assert blend([1], [1]) == [1]


def test_window_report():
    report = json.loads((HERE / "windows.json").read_text())
    baseline = json.loads((HERE / "baseline.json").read_text())
    groups = report["groups"]
    ids = {k for k, v in baseline["cases"].items() if v["group"] == "followup"}
    assert set(groups) == {"recent", "distant", "switch", "assistant_only"}
    for group in groups.values():
        assert group.keys() == ids
        for ranks in group.values():
            assert ranks["context_first"] == blend(ranks["u1"], ranks["u0"])
            assert ranks["current_first"] == blend(ranks["u0"], ranks["u1"])
            assert all(len(set(top)) == 3 for top in ranks.values())
    for key in ids:
        old = baseline["cases"][key]["top3"]
        assert groups["recent"][key]["u1"] == old["concat"]
        assert groups["switch"][key]["u0"] == old["oracle"]
    assert summarize(groups, evidence()[0]) == report["summary"]


def test_fresh_session_scoped_evidence(tmp_path, monkeypatch):
    import numpy as np

    from agora import chat_retrieval as retrieval
    from agora.chat import ChatStore
    from agora.dense import DIM, version_for

    class Model:
        version = version_for("e5")

        def fits_query(self, text):
            return True

        def query(self, text):
            seen.append(text)
            return np.eye(2, DIM, dtype="<f4")[int(text == "Why?")]

    def index(path, *, person, dense):
        assert path == tmp_path and person == "karpathy" and dense
        rows = [
            dict(
                id=i,
                person_id=person,
                personality="Karpathy",
                author="Karpathy",
                speaker=None,
                source_id="article",
                kind="article",
                text=f"Fresh {i}",
                embedding=v.tobytes(),
            )
            for i, v in enumerate(np.eye(4, DIM, dtype="<f4"))
        ]
        return {"encoder": Model.version}, rows

    monkeypatch.setattr(retrieval, "read_index", index)
    store = ChatStore(tmp_path)
    session = store.create("karpathy")
    seen = []
    first = retrieval.retrieve_turn(store, session, "Pong?", Model())
    assert first["expected_turn"] == 0 and seen == ["Pong?"]
    result = dict(
        status="answered",
        claims=[dict(kind="documented", text="Misleading old reply", citations=["E1"])],
        sources=first["request"]["evidence"],
    )
    store.append(session, "Pong?", first["request"], result, expected_turn=0)
    second = retrieval.retrieve_turn(store, session, "Why?", Model())
    assert seen == ["Pong?", "Pong? Why?", "Why?"]
    assert second["expected_turn"] == 1
    assert second["request"]["question"] == "Why?"
    assert "Misleading" not in json.dumps(second)
    assert len(store.history(session)["turns"]) == 1
    assert (
        retrieval.retrieve_turn(store, store.create("karpathy"), "Why?", Model())["request"][
            "evidence"
        ]["E1"]["id"]
        == 1
    )
