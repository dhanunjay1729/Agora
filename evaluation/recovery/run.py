"""Replay the saved E5 baseline against local candidates only."""

import json
from pathlib import Path
from time import perf_counter

from agora.dense import Encoder, dense_search, key_for, unpack
from agora.hybrid import fuse
from agora.lexical import indexed, search_scope
from agora.rerank_pilot import LOCAL, rerank
from agora.storage import read_index

ROOT = Path(__file__).parent
DATA = Path(".data")


def run():
    from sentence_transformers import CrossEncoder

    cases = json.loads((ROOT.parent / "routing/results.json").read_text())
    enc = Encoder(DATA, key="e5")
    ce = CrossEncoder(str(LOCAL), device="cpu", local_files_only=True)
    last = None
    report = {}
    for k, c in cases.items():
        p = k[:-2]
        if p != last:
            meta, rows = read_index(DATA, dense=True, person=p)
            if key_for(meta) != "e5":
                raise ValueError("E5 required")
            rows = search_scope(rows)
            matrix = unpack(rows)
            lookup = indexed(DATA, meta, p)
            last = p
        q = c["question"]
        t = perf_counter()
        e = dense_search(rows, matrix, enc, q, 20)
        t1 = perf_counter()
        b = lookup(rows, q, 20)
        h = fuse(b[:10], e[:10])
        pool = list({r["id"]: r for r in e + b}.values())
        t2 = perf_counter()
        reranked = rerank(ce, q, pool)
        t3 = perf_counter()
        rankings = dict(e5=e, bm25=b, hybrid=h, reranked=reranked)
        result = {m: [r["id"] for r in hits] for m, hits in rankings.items()}
        if result["e5"][:3] != c["chunks"]:
            raise ValueError(k)
        result["ms"] = [round(1000 * x, 1) for x in (t1 - t, t2 - t1, t3 - t2)]
        report[k] = result
        if len(report) % 10 == 0:
            print(k, flush=True)
            (ROOT / "rankings.json").write_text(json.dumps(report) + "\n")


if __name__ == "__main__":
    run()
