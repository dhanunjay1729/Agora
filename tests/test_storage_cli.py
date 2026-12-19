import json
import sqlite3
from unittest.mock import patch

import pytest

from agora.cli import main
from agora.storage import ingest, read_index


def test_persistent_round_trip_retains_provenance_raw_and_offsets(tmp_path, edition_bytes):
    metadata = ingest(edition_bytes, tmp_path)
    saved, rows = read_index(tmp_path)
    assert saved == metadata
    assert saved["author"] == "Plato"
    assert saved["personality"] == "Socrates"
    assert (tmp_path / saved["raw_file"]).read_bytes() == edition_bytes
    assert len(rows) == saved["chunk_count"]
    assert rows[0]["paragraph"] == 1
    assert rows[0]["word_start"] == 0
    assert rows[0]["word_end"] == len(rows[0]["text"].split())


def test_reingestion_replaces_chunks_instead_of_duplicating(tmp_path, edition_bytes):
    ingest(edition_bytes, tmp_path, max_words=180)
    second = ingest(edition_bytes, tmp_path, max_words=90, overlap=10)
    saved, rows = read_index(tmp_path)
    assert saved["max_words"] == 90
    assert len(rows) == second["chunk_count"]
    assert all(len(row["text"].split()) <= 90 for row in rows)


def test_invalid_source_and_failed_build_preserve_previous_index(tmp_path, edition_bytes):
    ingest(edition_bytes, tmp_path)
    before = (tmp_path / "agora.db").read_bytes()
    with pytest.raises(ValueError):
        ingest(b"invalid", tmp_path)
    with patch(
        "agora.storage.sqlite3.connect", side_effect=sqlite3.OperationalError("disk failure")
    ):
        with pytest.raises(sqlite3.OperationalError):
            ingest(edition_bytes, tmp_path)
    assert (tmp_path / "agora.db").read_bytes() == before
    assert read_index(tmp_path)[1]


def test_missing_index_reports_action_and_does_not_create_empty_db(tmp_path):
    with pytest.raises(ValueError, match="ingest"):
        read_index(tmp_path)
    assert not (tmp_path / "agora.db").exists()


def test_cli_ingest_then_search_and_info(tmp_path, edition_bytes, capsys):
    source = tmp_path / "source.txt"
    source.write_bytes(edition_bytes)
    prefix = ["--data-dir", str(tmp_path / "data")]
    assert main([*prefix, "ingest", "--file", str(source)]) == 0
    capsys.readouterr()
    assert main([*prefix, "search", "unexamined life", "--json"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert "unexamined life" in output["results"][0]["text"]
    assert output["source"]["author"] == "Plato"
    assert main([*prefix, "info"]) == 0
    assert json.loads(capsys.readouterr().out)["translator"] == "Benjamin Jowett"


def test_cli_returns_readable_errors_without_traceback(tmp_path, capsys):
    prefix = ["--data-dir", str(tmp_path)]
    assert main([*prefix, "search", "wisdom"]) == 1
    assert "Run 'agora ingest'" in capsys.readouterr().err
    with patch("agora.cli.download") as downloader:
        assert main([*prefix, "ingest", "--overlap", "180"]) == 1
        downloader.assert_not_called()
    assert "overlap" in capsys.readouterr().err
