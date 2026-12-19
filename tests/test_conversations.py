import json
import sqlite3
from dataclasses import astuple, replace
from unittest.mock import patch

import numpy as np
import pytest

from agora.catalog import SOURCES
from agora.cli import main
from agora.conversations import ConversationIndex, build, nonanswer
from agora.dense import DIM, VERSION
from agora.media import NAME, Turn, conversation, signature
from agora.storage import ingest
from agora.turns import TRANSCRIPTS, parse, prompt

SLUG = "podcast-dwarkesh"
RAW = """<p>Dwarkesh Patel 00:00:02</p><p>Do rewards help?</p>
<p>Andrej Karpathy 00:00:05</p><p>One two three</p><p>four five six seven</p>
<p>Dwarkesh Patel 00:00:18</p><p>What about robots?</p>
<p>Andrej Karpathy 00:00:19</p><p>I don't know.</p>
<p>Dwarkesh Patel 00:00:20</p><p>What about code?</p>
<p>Andrej Karpathy 00:00:24</p><p>Try tests.</p>"""


class Fake:
    limit = 12
    version = VERSION

    def count(self, text):
        return len(text.split())

    def fits(self, text):
        return self.count(text) <= self.limit

    def encode(self, texts):
        vectors = np.zeros((len(texts), DIM), dtype="<f4")
        for v, t in zip(vectors, texts, strict=True):
            assert self.fits(t)
            v[0 if "rewards" in t else 1] = 1
        return vectors

    def query(self, text):
        return self.encode([text])[0]


@pytest.fixture
def ready(tmp_path, monkeypatch):
    source = SOURCES[SLUG]
    extractor = replace(source.extract, digest=signature(conversation(RAW, "dw")))
    monkeypatch.setitem(SOURCES, SLUG, replace(source, extract=extractor))
    monkeypatch.delitem(TRANSCRIPTS, SLUG)
    turns = parse(SLUG, RAW.encode())
    monkeypatch.setitem(TRANSCRIPTS, SLUG, signature([astuple(t) for t in turns]))
    ingest({SLUG: RAW.encode()}, tmp_path, max_words=4, overlap=1)
    assert build(tmp_path, Fake()) == (6, 3, 2)
    return tmp_path


def test_parent_reuse_and_ranking(ready):
    idx = ConversationIndex(ready, person="karpathy", kind="podcast")
    assert idx.parents.shape == (2, DIM)
    assert idx.rows[0]["parent_turn_id"] == idx.rows[1]["parent_turn_id"]
    assert idx.rows[0]["context"] == dict(
        speaker="Dwarkesh Patel", text="Do rewards help?", start_seconds=2
    )
    assert idx.rows[1]["start_seconds"] == 5
    assert all(r["speaker"] == NAME and "know" not in r["text"] for r in idx.rows)
    assert idx.rows[-1]["context"]["text"] == "What about code?"
    q = Fake().query("rewards")
    assert idx.scores(q, "answer").tolist() == [0, 0, 0]
    assert idx.scores(q, "combined").tolist() == [1, 1, 0]
    assert idx.scores(q, "separate") == pytest.approx([0.3, 0.3, 0])
    assert len(idx.rank(q, "separate")) == 2
    with pytest.raises(ValueError, match="filters"):
        ConversationIndex(ready, person="socrates")
    with pytest.raises(ValueError, match="changed speaker"):
        parse(SLUG, RAW.replace("rewards", "work").encode())


def test_integrity_and_cli(ready, capsys):
    prefix = ["--data-dir", str(ready), "search", "rewards"]
    with patch("agora.dense.Encoder", return_value=Fake()):
        assert main([*prefix, "--conversation", "--json"]) == 0
        output = json.loads(capsys.readouterr().out)
        assert output["strategy"] == "separate"
        assert output["results"][0]["score"] == pytest.approx(0.3)
        assert main([*prefix, "--conversation", "--context-weight", "-1"]) == 1
        assert main([*prefix, "--strategy", "answer", "--method", "hybrid"]) == 1
    with sqlite3.connect(ready / "agora.db") as db:
        db.execute("UPDATE conversation_turns SET context_vector=NULL")
    with pytest.raises(ValueError, match="Damaged"):
        ConversationIndex(ready)
    build(ready, Fake())
    assert len(ConversationIndex(ready).rows) == 3


def test_missing_context_and_budget():
    from agora.conversations import prepare

    with patch("agora.conversations.parse", return_value=[Turn(NAME, None, "initial answer")]):
        _, answers, parents = prepare({SLUG: b""}, Fake(), 4, 1)
        assert not parents and answers[0][2] == "initial answer"
    text = prompt(Fake(), "long " * 40 + "question", "complete answer")
    assert Fake().fits(text) and text.endswith("question Answer: complete answer")
    assert nonanswer("I don’t know.")
    assert not nonanswer("I don't know. Let's test the hypothesis.")
