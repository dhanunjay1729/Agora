import json
from unittest.mock import Mock

import numpy as np
import pytest

from agora.dense import DIM, MODELS, version_for
from agora.encoder_pilot import encode_cached, evaluate
from agora.pilot import ROOT, questions, read_labels


def test_cache_tracks_order_version_and_content(tmp_path):
    model = Mock(version="v1")
    model.encode.side_effect = lambda batch: np.eye(DIM)[[len(t) for t in batch]]
    rows = [{"text": "long"}, {"text": "a"}, {"text": "bb"}]
    expected = [4, 1, 2]
    for _ in range(2):
        assert encode_cached(model, rows, tmp_path).argmax(axis=1).tolist() == expected
    model.encode.assert_called_once_with(["a", "bb", "long"])
    model.version = "v2"
    encode_cached(model, rows, tmp_path)
    rows[1]["text"] = "z"
    encode_cached(model, rows, tmp_path)
    assert model.encode.call_count == 3


def test_no_backfilling_or_overwriting():
    baseline = json.loads((ROOT / "runs.json").read_text())
    runs = {q: {k: r["e5"] for k in MODELS} for q, r in baseline["runs"].items()}
    snapshot = dict(baseline, versions={k: version_for(k) for k in MODELS}, runs=runs)
    cases = questions()
    prior = read_labels(ROOT / "labels.tsv")
    runs["a01"]["bge"] = [-1, *runs["a01"]["e5"][1:]]
    extra = {("a01", -1): 0}
    for bad in [{}, extra | {next(iter(prior)): 1}]:
        with pytest.raises(ValueError, match="previously unjudged"):
            evaluate(snapshot, baseline, cases, prior, bad)
    assert evaluate(snapshot, baseline, cases, prior, extra)["new_judgments"] == 1
    runs["a01"]["e5"] = [1, 2, 3]
    with pytest.raises(ValueError, match="E5 ranking"):
        evaluate(snapshot, baseline, cases, prior, extra)


def test_published_model_comparison():
    from agora.encoder_pilot import OUT

    baseline = json.loads((ROOT / "runs.json").read_text())
    snapshot = json.loads((OUT / "runs.json").read_text())
    result = evaluate(
        snapshot,
        baseline,
        questions(),
        read_labels(ROOT / "labels.tsv"),
        read_labels(OUT / "labels.tsv"),
    )
    assert result == json.loads((OUT / "report.json").read_text())
    pilot = json.loads((ROOT / "report.json").read_text())
    assert result["overall"]["e5"] == pilot["overall"]["e5"]
