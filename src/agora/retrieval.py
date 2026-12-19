"""An explicit, inspectable BM25 baseline over the stored chunks."""

import re

from rank_bm25 import BM25Okapi

STOP_WORDS = frozenset(
    "a an the and or of to in on at for from with is are was were be been "
    "do does did how what why when where who which i you we they it this that "
    "about say says said".split()
)


def tokenize(text: str) -> list[str]:
    # Preserve repeats: BM25 uses term frequency. Apply identical rules to queries and documents.
    words = re.findall(r"[^\W_]+(?:['’][^\W_]+)*", text.casefold())
    return [word.replace("’", "'") for word in words if word not in STOP_WORDS]


def search(rows: list[dict], question: str, limit: int = 3) -> list[dict]:
    if limit <= 0:
        raise ValueError("Result limit must be positive")
    terms = tokenize(question)
    if not rows or not terms:
        return []
    corpus = [tokenize(row["text"]) for row in rows]
    if not any(corpus):
        return []
    scores = BM25Okapi(corpus).get_scores(terms)
    query_terms = set(terms)
    # Filter by actual lexical overlap, not score > 0: BM25 scores can be zero or negative.
    candidates = [i for i, tokens in enumerate(corpus) if query_terms.intersection(tokens)]
    ranked = sorted(candidates, key=lambda i: (-float(scores[i]), rows[i]["id"]))[:limit]
    return [
        {
            **rows[i],
            "score": float(scores[i]),
            "matched_terms": sorted(query_terms.intersection(corpus[i])),
        }
        for i in ranked
    ]
