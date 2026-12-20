from unittest.mock import Mock

import numpy as np
import pytest

from agora.rerank_pilot import rerank


def test_cross_encoder_pairs_keep_tie_order():
    model = Mock()
    rows = [{"text": t} for t in ("one", "two", "three")]
    model.predict.return_value = [-2, 3, 3]
    assert rerank(model, "why", rows) == [rows[1], rows[2], rows[0]]
    assert model.predict.call_args.args[0] == [("why", r["text"]) for r in rows]
    for invalid in ([1, 2], [1, np.nan, 3]):
        model.predict.return_value = invalid
        with pytest.raises(ValueError, match="scores"):
            rerank(model, "why", rows)


def test_reviewed_reranker_snapshot():
    import json

    from agora.rerank_pilot import DEST, ROOT, evaluate, read_labels

    snapshot = json.loads((DEST / "runs.json").read_text())
    labels = read_labels(DEST / "labels.tsv")
    report = evaluate(snapshot, labels)
    assert report == json.loads((DEST / "report.json").read_text())
    assert (
        report["overall"]["e5"] == json.loads((ROOT / "report.json").read_text())["overall"]["e5"]
    )
    labels.popitem()
    with pytest.raises(ValueError, match="judgments"):
        evaluate(snapshot, labels)
