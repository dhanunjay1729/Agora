"""Publish complete SQLite snapshots without damaging a previous successful build."""

import json
import os
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from agora.catalog import SOURCES
from agora.ingest import LEGACY_VERSION, MAX_DOWNLOAD_BYTES, PIPELINE_VERSION, make_chunks
from agora.lexical import build
from agora.media import Media


def cached_sources(data_dir: Path, metadata: dict, *, skip=None) -> dict[str, bytes]:
    inputs = {}
    for source in metadata["sources"]:
        slug = source["slug"]
        if slug == skip:
            continue
        raw = (data_dir / source["raw_file"]).read_bytes()
        if sha256(raw).hexdigest() != source["sha256"]:
            raise ValueError(f"Source checksum mismatch for {slug}. Re-ingest this source.")
        inputs[slug] = raw
    return inputs


def ingest(
    raw: bytes | dict[str, bytes],
    data_dir: Path,
    max_words: int = 180,
    overlap: int = 30,
    *,
    encoder=None,
) -> dict:
    inputs = {"apology": raw} if isinstance(raw, bytes) else raw
    if not inputs or inputs.keys() - SOURCES.keys():
        raise ValueError("Expected one or more catalogued sources")
    chunks = []
    attribution = {}
    sources = []
    people = {}
    for slug in sorted(inputs):
        source = SOURCES[slug]
        content = inputs[slug]
        if len(content) > MAX_DOWNLOAD_BYTES:
            raise ValueError("Source exceeds the 2 MB download limit")
        media = source.extract if isinstance(source.extract, Media) else None
        if media:
            segments = media.segments(content)
            paragraphs = [body for _, body in segments]
            speaker = None if source.kind == "x-excerpt" else source.personality
            for number, (start, _) in enumerate(segments, 1):
                attribution[slug, number] = (speaker, start)
        else:
            paragraphs = source.extract(content)
        windows = make_chunks(paragraphs, max_words, overlap, encoder=encoder)
        if not windows:
            raise ValueError(f"No passages for {slug}")
        chunks.extend((slug, c) for c in windows)
        people[source.person_id] = source.personality
        digest = sha256(content).hexdigest()
        ext = (
            Path(source.url).suffix.lstrip(".") if source.url.endswith((".pdf", ".txt")) else "html"
        )
        if media:
            ext = {"tsv": "tsv", "no": "md", "startalk": "vtt"}.get(media.format, "html")
        sources.append(
            dict(
                slug=slug,
                person_id=source.person_id,
                personality=source.personality,
                kind=source.kind,
                title=source.title,
                author=source.author,
                translator=source.translator,
                published=source.published,
                url=source.url,
                original_url=media.original if media else None,
                sha256=digest,
                raw_file=f"raw/{slug}-{digest}.{ext}",
                paragraph_count=len(paragraphs),
                chunk_count=len(windows),
            )
        )
    metadata = dict(
        pipeline_version=PIPELINE_VERSION,
        ingested_at=datetime.now(timezone.utc).isoformat(),
        max_words=max_words,
        overlap=overlap,
        paragraph_count=sum(s["paragraph_count"] for s in sources),
        chunk_count=len(chunks),
    )
    if encoder:
        vectors = encoder.encode([c.text for _, c in chunks])
        metadata.update(encoder=encoder.version, token_limit=encoder.limit)
    (data_dir / "raw").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=data_dir) as staging_dir:
        staging = Path(staging_dir)
        path = staging / "agora.db"
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript("""
                PRAGMA foreign_keys=ON;
                CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
                CREATE TABLE personalities(id TEXT PRIMARY KEY,name TEXT NOT NULL);
                CREATE TABLE sources(
                    slug TEXT PRIMARY KEY, person_id TEXT NOT NULL REFERENCES personalities(id),
                    kind TEXT NOT NULL, title TEXT NOT NULL, author TEXT NOT NULL,
                    translator TEXT, published TEXT, url TEXT NOT NULL, sha256 TEXT NOT NULL,
                    raw_file TEXT NOT NULL, paragraph_count INTEGER, chunk_count INTEGER,
                    original_url TEXT);
                CREATE TABLE chunks(
                    id INTEGER PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(slug),
                    paragraph INTEGER NOT NULL, word_start INTEGER NOT NULL,
                    word_end INTEGER NOT NULL, text TEXT NOT NULL, speaker TEXT,
                    start_seconds INTEGER);
                CREATE INDEX by_source ON chunks(source_id);
            """)
            db.executemany(
                "INSERT INTO metadata VALUES (?,?)",
                [(k, json.dumps(v)) for k, v in metadata.items()],
            )
            db.executemany("INSERT INTO personalities VALUES (?,?)", people.items())
            db.executemany(
                """INSERT INTO sources VALUES
                (:slug,:person_id,:kind,:title,:author,:translator,:published,:url,:sha256,
                 :raw_file,:paragraph_count,:chunk_count,:original_url)""",
                sources,
            )
            db.executemany(
                """INSERT INTO chunks(source_id,paragraph,word_start,word_end,text,
                    speaker,start_seconds) VALUES (?,?,?,?,?,?,?)""",
                [
                    (
                        slug,
                        c.paragraph,
                        c.word_start,
                        c.word_end,
                        c.text,
                        *attribution.get((slug, c.paragraph), (None, None)),
                    )
                    for slug, c in chunks
                ],
            )
            metadata["lexical"] = build(db)
            if encoder:
                db.execute("""CREATE TABLE vectors(
                  chunk_id INTEGER PRIMARY KEY REFERENCES chunks(id), embedding BLOB NOT NULL)""")
                db.executemany(
                    "INSERT INTO vectors VALUES (?,?)",
                    [(i, v.tobytes()) for i, v in enumerate(vectors, 1)],
                )
        for s in sources:
            staged = staging / s["slug"]
            staged.write_bytes(inputs[s["slug"]])
            os.replace(staged, data_dir / s["raw_file"])
        os.replace(path, data_dir / "agora.db")
    return describe(metadata, sources)


def describe(metadata, sources):
    # Keep single-source CLI clients working without assigning a global author to a collection.
    if len(sources) == 1:
        metadata.update(sources[0])
    return {**metadata, "sources": sources}


def read_index(
    data_dir: Path, *, dense=False, person=None, source_id=None, kind=None
) -> tuple[dict, list[dict]]:
    path = (data_dir / "agora.db").resolve()
    if not path.is_file():
        raise ValueError("No index found. Run 'agora ingest' first.")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        meta = {r["key"]: json.loads(r["value"]) for r in db.execute("SELECT * FROM metadata")}
        version = meta.get("pipeline_version")
        if version == LEGACY_VERSION:
            sources = [{**meta, "person_id": "socrates", "kind": "book", "published": None}]
            select = "chunks.*, 'apology' AS source_id, NULL AS speaker"
        elif version == PIPELINE_VERSION:
            sources = [
                dict(r)
                for r in db.execute("""SELECT s.*,p.name AS personality
                FROM sources s JOIN personalities p ON p.id=s.person_id ORDER BY slug""")
            ]
            select = "chunks.*"
        else:
            raise ValueError("Index version differs. Run 'agora ingest' to rebuild it.")
        selected = {
            s["slug"]: s
            for s in sources
            if (person is None or s["person_id"] == person)
            and (source_id is None or s["slug"] == source_id)
            and (kind is None or s["kind"] == kind)
        }
        if not selected:
            raise ValueError(f"No indexed sources for {source_id or person or kind}")
        join = ""
        if dense:
            from agora.dense import key_for

            key_for(meta)
            select += ", embedding"
            join = "LEFT JOIN vectors ON chunks.id=vectors.chunk_id"
        sql = f"SELECT {select} FROM chunks {join}"
        args = []
        if version == PIPELINE_VERSION and len(selected) < len(sources):
            args = list(selected)
            sql += " WHERE source_id IN (" + ",".join("?" for _ in args) + ")"
        rows = []
        for r in db.execute(sql + " ORDER BY chunks.id", args):
            s = selected[r["source_id"]]
            rows.append(
                {
                    **dict(r),
                    "original_url": s.get("original_url"),
                    **{
                        k: s[k]
                        for k in (
                            "person_id",
                            "personality",
                            "title",
                            "author",
                            "translator",
                            "published",
                            "url",
                            "kind",
                        )
                    },
                }
            )
    scoped = list(selected.values())
    if person or source_id or kind:
        meta["chunk_count"] = len(rows)
        meta["paragraph_count"] = sum(s["paragraph_count"] for s in scoped)
    return describe(meta, scoped), rows
