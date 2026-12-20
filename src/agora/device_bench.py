"""Same-process CPU/CUDA benchmark of query encoding and top-20 reranking."""

import json
from time import perf_counter

import numpy as np
import torch
from sentence_transformers import CrossEncoder

from agora.dense import Encoder, dense_search, unpack
from agora.encoder_pilot import passages
from agora.pilot import DATA, ROOT, questions
from agora.rerank_pilot import LOCAL, SIZE, rerank


def timed(device, fn):
    if device == "cuda":
        torch.cuda.synchronize()
    start = perf_counter()
    result = fn()
    if device == "cuda":
        torch.cuda.synchronize()
    return result, (perf_counter() - start) * 1000


def stats(values):
    return dict(
        median_ms=round(float(np.median(values)), 2),
        p95_ms=round(float(np.percentile(values, 95)), 2),
    )


def main():
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA-enabled PyTorch and a visible GPU are required")
    model = Encoder(DATA, key="e5")
    ce = CrossEncoder(str(LOCAL), device="cpu", local_files_only=True)
    baseline = json.loads((ROOT / "runs.json").read_text())
    cases = questions()
    report = dict(
        torch=torch.__version__, device=torch.cuda.get_device_name(), questions=len(cases)
    )
    original = {}
    for device in ("cpu", "cuda"):
        model.model.to(device)
        ce.model.to(device)
        query_times = []
        pair_times = []
        same = 0
        for person, expected in baseline["corpus"].items():
            rows = passages(person, expected, True)
            matrix = unpack(rows)
            for c in cases:
                if c["person"] != person:
                    continue
                q = c["question"]
                hits = dense_search(rows, matrix, model, q, SIZE)
                if device == "cpu":
                    original[c["id"]] = hits
                else:
                    fixed = original[c["id"]]
                    same += int([r["id"] for r in hits] == [r["id"] for r in fixed])
                    hits = fixed
                if not pair_times:
                    rerank(ce, q, hits)
                _, ms = timed(device, lambda: model.query(q))
                query_times.append(ms)
                _, ms = timed(device, lambda: rerank(ce, q, hits))
                pair_times.append(ms)
        report[device] = dict(query=stats(query_times), rerank20=stats(pair_times))
    report["same_top20"] = same
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
