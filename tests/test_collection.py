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
