"""Equal-weight reciprocal rank fusion over two rankings of the same chunks."""

from concurrent.futures import ThreadPoolExecutor

from agora.dense import dense_search
from agora.retrieval import search

DEPTH = 10
CONSTANT = 60


def fuse(bm25, dense):
    """Give each chunk one vote per list. Keep original ranks for inspection."""
    by_id = {}
    for method, ranking in (("bm25", bm25), ("dense", dense)):
        for rank, hit in enumerate(ranking, 1):
            chunk = by_id.setdefault(hit["id"], {**hit, "score": 0.0, "ranks": {}})
            if method not in chunk["ranks"]:
                chunk["ranks"][method] = rank
                chunk["score"] += 1 / (CONSTANT + rank)
    return sorted(by_id.values(), key=lambda hit: (-hit["score"], hit["id"]))


def hybrid_search(
    rows, matrix, encoder, question, limit=3, *, depth=DEPTH, lexical=search, parallel=False
):
    if not 0 < limit <= depth:
        raise ValueError("Hybrid search requires 0 < limit <= depth")
    if not question.strip():
        return []
    if parallel:
        # Keep the encoder on its caller thread, and give SQLite its own connection.
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(lexical, rows, question, depth)
            semantic = dense_search(rows, matrix, encoder, question, depth)
            matches = pending.result()
    else:
        matches = lexical(rows, question, depth)
        semantic = dense_search(rows, matrix, encoder, question, depth)
    return fuse(matches, semantic)[:limit]
