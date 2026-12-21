"""Preserve three E5 anchors and add up to three distinct passages."""


def extend_ids(anchors, candidates):
    return list(dict.fromkeys([*anchors[:3], *candidates]))[:6]


def union(dense, lexical):
    # Keep E5's copy on overlap. Cross-encoder scores depend only on text.
    seen = {r["id"] for r in dense}
    return dense + [r for r in lexical if r["id"] not in seen]


def expanded(rows, dense, candidates, method):
    by_id = {r["id"]: r for r in rows}
    anchors = dense[:3]
    order = extend_ids([r["id"] for r in anchors], [r["id"] for r in candidates])
    # Avoid presenting BM25 or cross-encoder scores as cosine similarities.
    return anchors + [{**by_id[i], "retrieved_by": method} for i in order[len(anchors) :]]
