import json
import sqlite3
from hashlib import sha256

import numpy as np
import pytest

from agora import dense, experimental
from agora.retrieval import search as baseline


class Fake:
    version = dense.version_for("e5")

    def __init__(self, *args, **kwargs):
        pass

    def fits(self, text):
        return True

    def encode(self, texts):
        return np.eye(len(texts), 384, dtype="float32")

    def query(self, text):
        return self.encode([text])[0]


def doc(n, text, role="direct"):
    return dict(url=f"https://example.org/{n}", text=text, role=role, approved=False)


def apply(folder, *rows, **kw):
    return experimental.sync(
        folder, "test", {r["url"]: r for r in rows}, encoder_factory=Fake, **kw
    )


def find(folder, query, role="direct", method="bm25"):
    return experimental.search(folder, "test", role, query, method, 5)


def test_noop_and_reuse(tmp_path):
    a, b = doc(1, "shared\nnovel"), doc(2, "shared")
    assert apply(tmp_path, a, b)["encoded"] == 2

    def fail(*a, **kw):
        pytest.fail("no-op loaded encoder")

    stats = experimental.sync(tmp_path, "test", {r["url"]: r for r in (a, b)}, encoder_factory=fail)
    assert stats["unchanged"] == 2 and not stats["refreshed"]
    result = apply(tmp_path, doc(1, "shared\nnewword"), b)
    assert result["encoded"] == 1 and result["updated"] == 1
    assert not find(tmp_path, "novel")
    assert len(find(tmp_path, "newword")) == 1
    with sqlite3.connect(tmp_path / "experimental.sqlite3") as db:
        assert db.execute("select count(*) from vectors").fetchone() == (2,)
        assert not db.execute("pragma foreign_key_check").fetchall()


def test_atomic_failure(tmp_path, monkeypatch):
    apply(tmp_path, doc(1, "before"))
    monkeypatch.setattr(Fake, "encode", lambda self, texts: np.zeros((len(texts), 384)))
    with pytest.raises(ValueError, match="embedding"):
        apply(tmp_path, doc(1, "after"))
    assert find(tmp_path, "before") and not find(tmp_path, "after")


def test_prune_and_roles(tmp_path):
    a, b, c = doc(1, "master"), doc(2, "private", "contextual"), doc(3, "letter")
    apply(tmp_path, a, b, c)
    assert not find(tmp_path, "private")
    with pytest.raises(ValueError, match="prune"):
        apply(tmp_path, a, b)
    assert find(tmp_path, "letter")
    stats = apply(tmp_path, a, b, prune=True)
    assert stats["refreshed"] == ["direct"] and stats["removed"] == 1
    assert not find(tmp_path, "letter")
    stats = apply(tmp_path, a, dict(b, role="direct"))
    assert stats["encoded"] == 0 and stats["refreshed"] == ["contextual", "direct"]
    assert find(tmp_path, "private")


def test_rankings_and_json(tmp_path, monkeypatch):
    monkeypatch.setattr(dense, "Encoder", Fake)
    docs = [doc(1, "cato master"), doc(2, "cato cato"), doc(3, "letters")]
    apply(tmp_path, *docs)
    rows = [dict(d, id=i) for i, d in enumerate(docs, 1)]
    for hit, expected in zip(
        find(tmp_path, "cato master"), baseline(rows, "cato master"), strict=True
    ):
        assert hit["id"] == expected["id"] and hit["score"] == pytest.approx(expected["score"])
    for method in ("dense", "hybrid"):
        assert "embedding" not in json.dumps(find(tmp_path, "cato", method=method))


def test_snapshot_validation(tmp_path):
    p = tmp_path / "docs.json"
    row = dict(
        doc(1, "word"), status="candidate", approved=True, sha256=sha256(b"word").hexdigest()
    )
    p.write_text(json.dumps([row]))
    result = experimental.snapshot(tmp_path, "test", p)[row["url"]]
    assert result["role"] == "unverified" and result["approved"] is False
    for rows in ([row, row], [dict(row, text="bad")], [dict(row, status="failed")], []):
        p.write_text(json.dumps(rows))
        with pytest.raises(ValueError):
            experimental.snapshot(tmp_path, "test", p)


def test_collection_isolation_and_shared_vectors(tmp_path):
    a, b = doc(1, "shared"), doc(2, "isolated")
    apply(tmp_path, a, b)
    experimental.sync(tmp_path, "second", {a["url"]: a}, encoder_factory=Fake)
    apply(tmp_path, b, prune=True)
    assert not find(tmp_path, "shared")
    assert experimental.search(tmp_path, "second", "direct", "shared", "bm25", 1)
    assert not experimental.search(tmp_path, "second", "direct", "isolated", "bm25", 1)


def test_incomplete_archive_rejected(tmp_path):
    p = tmp_path / "input.json"
    record = dict(
        doc(1, "sample"),
        url="https://readaurelius.org/fronto/1",
        number=1,
        author="Marcus Aurelius",
        recipient="Fronto",
        sha256=sha256(b"sample").hexdigest(),
    )
    p.write_text(json.dumps({"letters": [record]}))
    with pytest.raises(ValueError, match="Incomplete"):
        experimental.snapshot(tmp_path, "fronto", p)
    p.write_text(json.dumps({"letters": [dict(record, role="contextual")]}))
    with pytest.raises(ValueError, match="attribution"):
        experimental.snapshot(tmp_path, "fronto", p)
