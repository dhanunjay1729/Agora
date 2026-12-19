import csv
import json
from hashlib import sha256
from unittest.mock import Mock

import numpy as np
import pytest

from agora.dense import DIM, MODELS, Encoder, key_for, version_for
from agora.evaluate import DIGEST, ROOT, metrics


def test_rank_metrics():
    scores = metrics([3, 1, 4, 5, 6, 2], {1, 2})
    assert scores["mrr"] == 0.5
    assert scores["hit3"] == 1
    assert scores["recall5"] == 0.5
    assert 0 < scores["ndcg10"] < 1
    assert metrics([1, 2, 3, 4], {4})["hit3"] == 0
    assert metrics([2, 1, 3], {1, 2})["ndcg10"] == 1


@pytest.mark.parametrize("key", MODELS)
def test_model_identity_and_prompts(key):
    assert key_for({"encoder": version_for(key)}) == key
    with pytest.raises(ValueError, match="incompatible"):
        key_for({"encoder": version_for(key) + "-stale"})
    model = Encoder.__new__(Encoder)
    model.query_prefix, model.passage_prefix = MODELS[key][2:]
    model.limit = 512
    model._length = Mock(return_value=10)
    model._encode = Mock(return_value=np.eye(1, DIM))
    model.query("why")
    prompt = {"e5": "query: ", "bge": "Represent this sentence for searching relevant passages: "}
    model._encode.assert_called_once_with([prompt.get(key, "") + "why"])
    model.encode(["answer"])
    model._encode.assert_called_with(["passage: answer" if key == "e5" else "answer"])
    model._length.return_value = 257
    assert not model.fits("long")


@pytest.mark.parametrize("split", ["dev", "test"])
def test_saved_results_match_labels(split):
    path = ROOT / "questions.tsv"
    data = json.loads((ROOT / f"{split}.json").read_text())
    assert data["labels_sha256"] == sha256(path.read_bytes()).hexdigest()
    assert data["chunks_sha256"] == DIGEST
    cases = list(csv.DictReader(path.read_text().splitlines(), delimiter="\t"))
    assert len({c["question"] for c in cases}) == len(cases)
    labels = [c for c in cases if c["split"] == split]
    for key in MODELS:
        model = data["models"][key]
        assert model["version"] == version_for(key)
        for row, label in zip(model["cases"], labels, strict=True):
            assert row["question"] == label["question"]
            targets = set(map(int, label["chunks"].split(",")))
            first = next((i for i, x in enumerate(row["top10"], 1) if x in targets), 11)
            assert min(row["first"], 11) == first
            assert row["mrr"] == 1 / row["first"]
            for k, v in metrics(row["top10"], targets).items():
                if k != "mrr":
                    assert row[k] == v
        for metric, value in model["scores"].items():
            assert round(sum(c[metric] for c in model["cases"]) / len(labels), 5) == value
