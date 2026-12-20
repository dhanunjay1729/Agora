import json
from unittest.mock import Mock, patch

import numpy as np
import pytest

from agora.cli import main
from agora.dense import DIM, VERSION
from agora.hybrid import fuse, hybrid_search
from agora.storage import ingest


def test_agreement_beats_single_high_score_and_counts_once_per_method():
    a, b, c = [{"id": i, "score": s} for i, s in [(1, 100), (2, 0), (3, 1)]]
    results = fuse([a, b, b], [c, b])
    assert [h["id"] for h in results] == [2, 1, 3]
    assert results[0]["ranks"] == {"bm25": 2, "dense": 2}
    assert results[0]["score"] == pytest.approx(2 / 62)
    assert results[2]["score"] == pytest.approx(1 / 61)
    assert b == {"id": 2, "score": 0}
    assert fuse([], [c])[0]["ranks"] == {"dense": 1}


def test_depth_changes_votes_before_final_cutoff():
    rows = [{"id": 1, "text": "other"}, {"id": 2, "text": "oracle"}]
    with patch("agora.hybrid.dense_search", side_effect=lambda r, m, e, q, n: r[:n]):
        assert hybrid_search(rows, None, None, "oracle", 1, depth=1)[0]["id"] == 1
        assert hybrid_search(rows, None, None, "oracle", 1, depth=2)[0]["id"] == 2
        assert hybrid_search(rows, None, None, " ") == []
        with pytest.raises(ValueError):
            hybrid_search(rows, None, None, "oracle", 3, depth=2)


def test_hybrid_cli_returns_traceable_json(tmp_path, edition_bytes, capsys):
    with patch("agora.dense.Encoder") as model:
        encoder = model.return_value
        encoder.version = VERSION
        encoder.limit = 256
        encoder.fits.return_value = True
        encoder.query.return_value = np.eye(1, DIM, dtype="<f4")[0]
        encoder.encode.side_effect = lambda texts: np.eye(len(texts), DIM, dtype="<f4")
        ingest(edition_bytes, tmp_path, encoder=encoder)
        assert (
            main(["--data-dir", str(tmp_path), "search", "oracle", "--method", "hybrid", "--json"])
            == 0
        )
        data = json.loads(capsys.readouterr().out)
        assert data["results"][0]["ranks"] == {"bm25": 1, "dense": 2}
        assert data["rrf"] == {"constant": 60, "depth": 10}
        assert "embedding" not in data["results"][0]


def test_parallel_overlap_and_error_propagation():
    from threading import Event

    started = Event()
    release = Event()

    def keyword(*args):
        started.set()
        assert release.wait(3)
        return [{"id": 1}]

    def semantic(*args):
        assert started.wait(3)
        release.set()
        return [{"id": 2}]

    with patch("agora.hybrid.dense_search", side_effect=semantic):
        actual = hybrid_search([], None, None, "a", lexical=keyword, parallel=True)
        assert actual == fuse([{"id": 1}], [{"id": 2}])
        with pytest.raises(RuntimeError, match="keyword"):
            hybrid_search(
                [],
                None,
                None,
                "a",
                lexical=Mock(side_effect=RuntimeError("keyword")),
                parallel=True,
            )


def test_weighted_votes():
    a, b = {"id": 1}, {"id": 2}
    assert fuse([a], [b], dense_weight=1.5)[0]["id"] == 2
    assert fuse([a], [a], dense_weight=1.5)[0]["score"] == pytest.approx(2.5 / 61)
    for invalid in (0, -1, np.inf, np.nan):
        with pytest.raises(ValueError, match="weight"):
            fuse([a], [b], dense_weight=invalid)


def test_fusion_scores_replay():
    from agora.tune import OUT, evaluate

    report = evaluate()
    assert report == json.loads((OUT / "fusion_scores.json").read_text())
    assert report["overall"]["d10_w1"]["hit3"] == 0.74
