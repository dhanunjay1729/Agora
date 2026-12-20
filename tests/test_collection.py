import json
from hashlib import sha256
from unittest.mock import patch

import numpy as np
import pytest

from agora import catalog
from agora.cli import main
from agora.dense import DIM, version_for
from agora.storage import ingest, read_index


@pytest.fixture
def article(monkeypatch):
    body = "<p>Train <em>neural</em> networks &amp; test.</p><ul><li>Check gradients.</li></ul>"
    monkeypatch.setattr(catalog, "RECIPE_DIGEST", sha256(body.encode()).hexdigest())
    return (
        f'<link href="{catalog.RECIPE_URL}"><h1>{catalog.RECIPE_TITLE}</h1>'
        f'<p>Apr 25, 2019</p><article class="post-content">{body}</article>'
        "<footer>Comments</footer>"
    ).encode()


def test_scoped_article_and_edition_guard(article):
    assert catalog.recipe_paragraphs(article) == [
        "Train neural networks & test.",
        "Check gradients.",
    ]
    for marker in (b"neural", b"2019/", b"</article>", b"Apr 25", b"<h1>"):
        with pytest.raises(ValueError, match="Karpathy"):
            catalog.recipe_paragraphs(article.replace(marker, b"wrong"))


def test_cli_updates_only_one_source(tmp_path, edition_bytes, article, capsys):
    prefix = ["--data-dir", str(tmp_path)]
    with patch("agora.cli.download", side_effect=[article, edition_bytes, article, b"wrong"]):
        for slug in ("recipe", "apology", "recipe"):
            assert main([*prefix, "ingest", "--source", slug]) == 0
        before = read_index(tmp_path)
        assert main([*prefix, "ingest", "--source", "recipe"]) == 1
        assert read_index(tmp_path) == before
    metadata, rows = before
    assert [s["slug"] for s in metadata["sources"]] == ["apology", "recipe"]
    assert "author" not in metadata
    assert rows[0]["author"] == "Plato" and rows[0]["speaker"] is None
    assert sum(r["source_id"] == "recipe" for r in rows) == 2
    capsys.readouterr()
    assert main([*prefix, "search", "neural", "--person", "socrates", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["results"] == []
    assert main([*prefix, "search", "neural", "--json"]) == 0
    hit = json.loads(capsys.readouterr().out)["results"][0]
    assert hit["published"] == "2019-04-25"
    assert hit["author"] == "Andrej Karpathy"
    assert hit["url"] == catalog.RECIPE_URL
    (tmp_path / metadata["sources"][0]["raw_file"]).write_bytes(b"changed")
    assert main([*prefix, "embed"]) == 1
    assert "checksum" in capsys.readouterr().err
    assert read_index(tmp_path) == before


def test_reembed_and_filter_before_ranking(tmp_path, edition_bytes, article, capsys):
    prefix = ["--data-dir", str(tmp_path)]
    ingest({"apology": edition_bytes, "recipe": article}, tmp_path)
    with patch("agora.dense.Encoder") as factory:
        model = factory.return_value
        model.version = version_for("e5")
        model.limit = 512
        model.fits.return_value = True
        model.encode.side_effect = lambda texts: np.eye(len(texts), DIM, dtype="<f4")
        assert main([*prefix, "embed"]) == 0
        capsys.readouterr()
        _, rows = read_index(tmp_path, person="karpathy")
        model.query.return_value = np.eye(1, DIM, k=rows[1]["id"] - 1, dtype="<f4")[0]
        for method in ("dense", "hybrid"):
            assert (
                main(
                    [
                        *prefix,
                        "search",
                        "gradients",
                        "--method",
                        method,
                        "--person",
                        "karpathy",
                        "--json",
                    ]
                )
                == 0
            )
            hits = json.loads(capsys.readouterr().out)["results"]
            assert hits[0]["id"] == rows[1]["id"]
            assert {r["person_id"] for r in hits} == {"karpathy"}
            assert all("embedding" not in r for r in hits)


def test_missing_person_fails_closed(tmp_path, edition_bytes):
    ingest(edition_bytes, tmp_path)
    with pytest.raises(ValueError, match="karpathy"):
        read_index(tmp_path, person="karpathy")


def test_article_excludes_non_text():
    parser = catalog.ArticleBlocks()
    parser.feed(
        "<style>css</style><script>x</script><h3>Test</h3>"
        "<p>one<br>two</p><iframe>fallback</iframe><tr><td>a</td><td>b</td></tr>"
    )
    parser.close()
    assert parser.blocks == ["Test", "one two", "a b"]


def test_short_dialogue_has_context_and_integrity():
    from dataclasses import replace

    text = "MENO: What is virtue?\n\nSOCRATES: Tell me.\n\nMENO: I cannot."
    edition = replace(
        next(e for e in catalog.DIALOGUES if e.slug == "meno"),
        start="MENO: What",
        end="I cannot.",
        body_sha256=sha256(text.encode()).hexdigest(),
    )
    raw = (
        "Title: Meno\nAuthor: Plato\nTranslator: Benjamin Jowett\n[eBook #1643]\n"
        "*** START OF THE PROJECT GUTENBERG\nIntroduction\n"
        + text
        + "\n*** END OF THE PROJECT GUTENBERG"
    ).encode()
    assert catalog.dialogue_blocks(raw, edition) == [" ".join(text.split())]
    with pytest.raises(ValueError, match="Changed dialogue"):
        catalog.dialogue_blocks(raw.replace(b"virtue", b"money"), edition)


def test_bulk_and_work_scope(tmp_path, edition_bytes, article, monkeypatch, capsys):
    from dataclasses import replace

    from agora import cli

    second = replace(
        catalog.SOURCES["recipe"],
        title="Other",
        url="https://example.org/other",
        extract=lambda raw: ["neural second"],
    )
    monkeypatch.setitem(catalog.SOURCES, "other", second)
    subset = {k: catalog.SOURCES[k] for k in ["apology", "recipe", "other"]}
    monkeypatch.setattr(cli, "SOURCES", subset)
    prefix = ["--data-dir", str(tmp_path)]
    ingest(edition_bytes, tmp_path)
    before = read_index(tmp_path)
    with patch("agora.cli.download", side_effect=[b"changed", b"other"]):
        assert main([*prefix, "ingest", "--all"]) == 1
        assert read_index(tmp_path) == before
    with patch("agora.cli.download", side_effect=[article, b"other"]) as fetch:
        for _ in range(2):
            assert main([*prefix, "ingest", "--all"]) == 0
        assert fetch.call_count == 2
    capsys.readouterr()
    assert (
        main([*prefix, "search", "neural", "--source", "recipe", "--person", "karpathy", "--json"])
        == 0
    )
    result = json.loads(capsys.readouterr().out)
    assert {h["source_id"] for h in result["results"]} == {"recipe"}
    assert result["source"]["chunk_count"] == 2
    assert main([*prefix, "search", "neural", "--source", "recipe", "--person", "socrates"]) == 1
    assert main([*prefix, "ingest", "--all", "--file", "unused"]) == 1


def test_audit_detects_missing_words(tmp_path, edition_bytes):
    import sqlite3

    from agora.audit import audit

    ingest(edition_bytes, tmp_path)
    report = audit(tmp_path)
    assert report[0]["slug"] == "apology"
    assert report[0]["words"] < sum(len(r["text"].split()) for r in read_index(tmp_path)[1])
    with sqlite3.connect(tmp_path / "agora.db") as db:
        db.execute("UPDATE chunks SET word_start=1 WHERE id=1")
    with pytest.raises(ValueError, match="offsets"):
        audit(tmp_path)
