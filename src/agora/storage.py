"""Publish a complete SQLite snapshot without damaging a previous successful build."""

import json
import os
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from agora.ingest import APOLOGY, PIPELINE_VERSION, extract_paragraphs, make_chunks


def ingest(
    raw: bytes, data_dir: Path, max_words: int = 180, overlap: int = 30, *, encoder=None
) -> dict:
    paragraphs = extract_paragraphs(raw)
    chunks = make_chunks(paragraphs, max_words, overlap, encoder=encoder)
    digest = sha256(raw).hexdigest()
    metadata = {
        **asdict(APOLOGY),
        "url": APOLOGY.url,
        "sha256": digest,
        "pipeline_version": PIPELINE_VERSION,
        "ingested_at": datetime.now(timezone.utc).isoformat(),
        "max_words": max_words,
        "overlap": overlap,
        "paragraph_count": len(paragraphs),
        "chunk_count": len(chunks),
        "raw_file": f"raw/apology-{digest}.txt",
    }
    if encoder:
        vectors = encoder.encode([chunk.text for chunk in chunks])
        metadata.update(encoder=encoder.version, token_limit=encoder.limit)
    data_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = data_dir / "raw"
    raw_dir.mkdir(exist_ok=True)
    # Keep the unmodified download, including attribution and license.
    # A failed build may leave an unused raw file, but never a partially written index.
    with tempfile.TemporaryDirectory(dir=data_dir) as staging_dir:
        staging = Path(staging_dir)
        staged_raw = staging / "source.txt"
        staged_raw.write_bytes(raw)
        db_path = staging / "agora.db"
        with closing(sqlite3.connect(db_path)) as db, db:
            db.executescript("""
                CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE chunks (
                    id INTEGER PRIMARY KEY,
                    paragraph INTEGER NOT NULL,
                    word_start INTEGER NOT NULL,
                    word_end INTEGER NOT NULL,
                    text TEXT NOT NULL
                );
            """)
            db.executemany(
                "INSERT INTO metadata VALUES (?, ?)",
                [(key, json.dumps(value)) for key, value in metadata.items()],
            )
            db.executemany(
                "INSERT INTO chunks(paragraph, word_start, word_end, text) VALUES (?, ?, ?, ?)",
                [(c.paragraph, c.word_start, c.word_end, c.text) for c in chunks],
            )
            if encoder:
                db.execute(
                    "CREATE TABLE vectors(chunk_id INTEGER PRIMARY KEY, embedding BLOB NOT NULL)"
                )
                db.executemany(
                    "INSERT INTO vectors VALUES (?, ?)",
                    [(i, vector.tobytes()) for i, vector in enumerate(vectors, 1)],
                )
        os.replace(staged_raw, data_dir / metadata["raw_file"])
        os.replace(db_path, data_dir / "agora.db")
    return metadata


def read_index(data_dir: Path, *, dense=False) -> tuple[dict, list[dict]]:
    path = (data_dir / "agora.db").resolve()
    if not path.is_file():
        raise ValueError("No index found. Run 'agora ingest' first.")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        metadata = {
            row["key"]: json.loads(row["value"]) for row in db.execute("SELECT * FROM metadata")
        }
        if metadata.get("pipeline_version") != PIPELINE_VERSION:
            raise ValueError("Index version differs; run 'agora ingest' to rebuild it.")
        sql = "SELECT * FROM chunks ORDER BY id"
        if dense:
            from agora.dense import VERSION

            if metadata.get("encoder") != VERSION:
                raise ValueError("Missing or incompatible embeddings. Run 'agora embed' first.")
            sql = """SELECT chunks.*, embedding FROM chunks
                     LEFT JOIN vectors ON chunks.id = vectors.chunk_id ORDER BY chunks.id"""
        rows = [dict(row) for row in db.execute(sql)]
    return metadata, rows
