"""Replay the 25 frozen conversation queries locally without rerunning Luna."""

import json
import sys
from hashlib import sha256
from time import perf_counter

from agora.dense import Encoder, dense_search, unpack
from agora.encoder_pilot import passages
from agora.expansion import union
from agora.hybrid import fuse
from agora.lexical import indexed
from agora.pilot import DATA, ROOT, digest
from agora.rerank_pilot import LOCAL, rerank
from agora.storage import read_index
from evaluation.memory.audit_dialogues import records


def queries():
    return {
        r["person"] + str(r["step"]): (
            r.get("decision", {}).get("question", r["message"]),
            list(r["retrieved"].values()),
        )
        for r in records()
    }


def run():
    from sentence_transformers import CrossEncoder

    if sha256((LOCAL / "model.safetensors").read_bytes()).hexdigest() != (
        "821d1aa69520101d6e0737f78a042ae25b19e5cb9160701909d10434f4aeb0ae"
    ):
        raise ValueError("Unexpected cross-encoder weights")
    enc = Encoder(DATA, key="e5")
    ce = CrossEncoder(str(LOCAL), device="cpu", local_files_only=True)
    pilot = json.loads((ROOT / "runs.json").read_text())
    cases = queries()
    report = {}
    for person, fingerprint in pilot["corpus"].items():
        rows = passages(person, fingerprint, True)
        matrix = unpack(rows)
        lookup = indexed(DATA, read_index(DATA, person=person)[0], person)
        for step in range(1, 6):
            key = person + str(step)
            q, expected = cases[key]
            if not report:
                rerank(ce, q, dense_search(rows, matrix, enc, q, 20))
                lookup(rows, q, 20)
            start = perf_counter()
            dense = dense_search(rows, matrix, enc, q, 20)
            t1 = perf_counter()
            lexical = lookup(rows, q, 20)
            hybrid = fuse(lexical[:10], dense[:10])
            pool = union(dense, lexical)
            t2 = perf_counter()
            ranked = rerank(ce, q, pool)
            t3 = perf_counter()
            ranks = dict(e5=dense, bm25=lexical, hybrid=hybrid, reranked=ranked)
            result = {m: [r["id"] for r in hits] for m, hits in ranks.items()}
            if result["e5"][:3] != expected:
                raise ValueError(f"Changed live retrieval for {key}")
            result["ms"] = [round(1000 * x, 2) for x in (t1 - start, t2 - t1, t3 - t2)]
            report[key] = result
            print(key, result["ms"], file=sys.stderr, flush=True)
    return dict(inputs=digest(cases), rankings=report)


if __name__ == "__main__":
    print(json.dumps(run()))
