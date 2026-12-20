import sqlite3
from contextlib import closing

import pytest

from agora.lexical import indexed, rebuild
from agora.retrieval import search
from agora.storage import ingest, read_index


def test_rebuild_preserves_content_and_stale_reader(tmp_path, edition_bytes):
    ingest(edition_bytes, tmp_path)
    old, rows = read_index(tmp_path)
    rebuild(tmp_path)
    new, updated = read_index(tmp_path)
    assert rows == updated and old["lexical"] != new["lexical"]
    assert indexed(tmp_path, old)(rows, "oracle") == search(rows, "oracle")
    assert indexed(tmp_path, {}, person="socrates") is search
    assert indexed(tmp_path, new, kind="book") is search
    assert indexed(tmp_path, new, source="apology") is search
    with closing(sqlite3.connect(tmp_path / "agora.db")) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)


@pytest.mark.parametrize("person", [None, "socrates"])
def test_indexed_parity(tmp_path, edition_bytes, person):
    ingest(edition_bytes, tmp_path)
    meta, rows = read_index(tmp_path, person=person)
    lookup = indexed(tmp_path, meta, person)
    assert lookup is not search
    for q in ["oracle oracle wisdom", "death", "a an", "unknownwordxxx", "Socrates’s", ""]:
        assert lookup(rows, q, 50) == search(rows, q, 50)
    with pytest.raises(ValueError):
        lookup(rows, "oracle", 0)
