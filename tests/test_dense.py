import sqlite3

import numpy as np
import pytest

from agora.dense import DIM, VERSION, Encoder, dense_search, unpack, validate
from agora.ingest import make_chunks
from agora.storage import ingest, read_index


class FixtureEncoder:
    version = VERSION
    limit = 256

    def fits(self, text):
        return self.count(text) <= self.limit

    def query(self, text):
        return self.encode([text])[0]

    def count(self, text):
        return 2 + len(text.split())

    def encode(self, texts):
        return np.eye(len(texts), DIM, dtype="<f4")


def test_truncation_guard_and_offsets():
    encoder = FixtureEncoder()
    encoder.limit = 5
    chunks = make_chunks(["a b c d e"], 5, 1, encoder=encoder)
    assert [c.text for c in chunks] == ["a b c", "c d e"]
    with pytest.raises(ValueError, match="token limit"):
        Encoder.encode(encoder, ["a b c d"])


def test_dense_search_and_refresh(tmp_path, edition_bytes):
    model = FixtureEncoder()
    ingest(edition_bytes, tmp_path, encoder=model)
    _, rows = read_index(tmp_path, dense=True)
    matrix = unpack(rows)
    assert matrix.shape == (len(rows), 384)
    assert dense_search(rows, matrix, model, "query", 1)[0]["score"] == 1
    assert dense_search(rows, -matrix, model, "query", 1)[0]["id"] == 2
    assert dense_search(rows, matrix, model, "") == []
    with sqlite3.connect(tmp_path / "agora.db") as db:
        db.execute("DELETE FROM vectors WHERE chunk_id=1")
    with pytest.raises(ValueError, match="damaged"):
        unpack(read_index(tmp_path, dense=True)[1])
    ingest(edition_bytes, tmp_path)
    with pytest.raises(ValueError, match="embed"):
        read_index(tmp_path, dense=True)


def test_bad_vectors():
    for values in (np.zeros((1, DIM)), np.full((1, DIM), np.nan), np.ones((1, 1))):
        with pytest.raises(ValueError):
            validate(values, 1)
