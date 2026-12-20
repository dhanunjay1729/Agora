"""Store exact term contributions for broad and per-person BM25 searches."""

import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from uuid import uuid4

from rank_bm25 import BM25Okapi

from agora.retrieval import search, tokenize

VERSION = "okapi-v1"


def search_scope(rows, source=None):
    """Avoid competing translations unless an edition was explicitly requested."""
    if not source and any(r["source_id"] == "meditations" for r in rows):
        return [r for r in rows if r["source_id"] != "meditations-long"]
    return rows


def contributions(documents):
    """Factor rank_bm25's Okapi formula into independent (term, document) weights."""
    tokens = [tokenize(text) for _, text in documents]
    if not any(tokens):
        return
    index = BM25Okapi(tokens)
    for (chunk, _), length, freqs in zip(documents, index.doc_len, index.doc_freqs, strict=True):
        norm = index.k1 * (1 - index.b + index.b * length / index.avgdl)
        for term, count in freqs.items():
            yield term, chunk, index.idf[term] * (count * (index.k1 + 1) / (count + norm))


def build(db):
    """Caller owns the transaction, including metadata and index replacement."""
    db.execute("DROP TABLE IF EXISTS lexical")
    db.execute("""CREATE TABLE lexical(
        scope TEXT, term TEXT, chunk INTEGER REFERENCES chunks(id), weight REAL NOT NULL,
        PRIMARY KEY(scope,term,chunk)) WITHOUT ROWID""")
    rows = [
        dict(zip(("id", "text", "source_id", "person"), r, strict=True))
        for r in db.execute(
            "SELECT c.id,c.text,c.source_id,s.person_id FROM chunks c "
            "JOIN sources s ON s.slug=c.source_id ORDER BY c.id"
        )
    ]
    groups = defaultdict(list)
    for row in search_scope(rows):
        doc = (row["id"], row["text"])
        groups["*"].append(doc)
        groups[row["person"]].append(doc)
    for scope, docs in groups.items():
        db.executemany(
            "INSERT INTO lexical VALUES(?,?,?,?)",
            ((scope, *entry) for entry in contributions(docs)),
        )
    token = VERSION + "-" + uuid4().hex
    db.execute("INSERT OR REPLACE INTO metadata VALUES('lexical',?)", (json.dumps(token),))
    return token


def rebuild(data_dir):
    path = (data_dir / "agora.db").resolve().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(path, uri=True)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        build(db)


def indexed(data_dir, metadata, person=None, source=None, kind=None):
    """Return a search callable. Custom filters need their own corpus statistics."""
    token = metadata.get("lexical", "")
    if source or kind or not token.startswith(VERSION + "-"):
        return search
    path = (data_dir / "agora.db").resolve().as_uri() + "?mode=ro"

    def lookup(rows, question, limit=3):
        if limit <= 0:
            raise ValueError("Result limit must be positive")
        terms = tokenize(question)
        if not terms:
            return []
        scores = defaultdict(float)
        matched = defaultdict(set)
        with closing(sqlite3.connect(path, uri=True)) as db:
            db.execute("BEGIN")
            current = db.execute("SELECT value FROM metadata WHERE key='lexical'").fetchone()
            if not current or json.loads(current[0]) != token:
                return search(rows, question, limit)
            for term in terms:
                for chunk, weight in db.execute(
                    "SELECT chunk,weight FROM lexical WHERE scope=? AND term=?",
                    (person or "*", term),
                ):
                    scores[chunk] += weight
                    matched[chunk].add(term)
        top = sorted(scores, key=lambda i: (-scores[i], i))[:limit]
        wanted = set(top)
        hits = {row["id"]: row for row in rows if row["id"] in wanted}
        return [{**hits[i], "score": scores[i], "matched_terms": sorted(matched[i])} for i in top]

    return lookup
