"""Transactional, local-only indexing of complete experimental snapshots."""

import json
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from agora import dense
from agora.correspondence import MARCUS, ROOT, evidence_role
from agora.crawl import canonical
from agora.hybrid import fuse
from agora.ingest import make_chunks
from agora.lexical import VERSION, contributions
from agora.retrieval import tokenize

# Bump when the chunking policy changes. Embeddings are shared only within a model version.
CHUNKING = "letter-lines-180-30-v1"
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS documents(
    collection TEXT, url TEXT, role TEXT NOT NULL, metadata TEXT NOT NULL,
    signature TEXT NOT NULL, PRIMARY KEY(collection,url));
CREATE TABLE IF NOT EXISTS vectors(
    model TEXT, text TEXT, embedding BLOB NOT NULL, PRIMARY KEY(model,text));
CREATE TABLE IF NOT EXISTS passages(
    id INTEGER PRIMARY KEY, collection TEXT, url TEXT, paragraph INTEGER,
    word_start INTEGER, word_end INTEGER, model TEXT, text TEXT,
    FOREIGN KEY(collection,url) REFERENCES documents ON DELETE CASCADE,
    FOREIGN KEY(model,text) REFERENCES vectors);
CREATE INDEX IF NOT EXISTS by_document ON passages(collection,url);
CREATE INDEX IF NOT EXISTS by_vector ON passages(model,text);
CREATE TABLE IF NOT EXISTS postings(
    term TEXT, passage INTEGER REFERENCES passages ON DELETE CASCADE, weight REAL NOT NULL,
    PRIMARY KEY(term,passage));
CREATE INDEX IF NOT EXISTS by_passage ON postings(passage);
"""


def snapshot(data_dir, collection, path):
    """Incomplete runs must never be interpreted as intentional removals."""
    letters = collection == "fronto"
    if letters and path is None:
        path = data_dir / "fronto-stage" / "letters.json"
    if path is None:
        raise ValueError("Specify --input for a named discovery collection")
    payload = json.loads(path.read_text())
    if isinstance(payload, dict):
        if not letters and "evidence" in payload:
            payload = payload["evidence"]
        else:
            payload = payload.get("letters" if letters else "pages")
    if not isinstance(payload, list) or not payload:
        raise ValueError("Expected a nonempty snapshot")
    docs = {}
    for row in payload:
        if not isinstance(row, dict) or not isinstance(row.get("url"), str):
            raise ValueError("Invalid document")
        url = canonical(row["url"])
        if url in docs:
            raise ValueError(f"Duplicate URL: {url}")
        text = row.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Missing text for {url}")
        normalized = text if letters else unicodedata.normalize("NFC", text)
        digest = sha256(" ".join(normalized.split()).encode()).hexdigest()
        if digest != row.get("sha256"):
            raise ValueError(f"Staging checksum mismatch: {url}")
        if letters:
            role = row.get("role")
            if (
                url != f"{ROOT}/{row.get('number')}"
                or role not in ("direct", "contextual", "other", "uncertain")
                or role != "uncertain"
                and role != evidence_role(MARCUS, row.get("author"), row.get("recipient"))
            ):
                raise ValueError(f"Invalid correspondence attribution: {url}")
        else:
            if row.get("status") not in ("candidate", "inspect", "duplicate"):
                raise ValueError(f"Invalid discovery status: {url}")
            role = "unverified"
        docs[url] = {**row, "role": role, "url": url, "approved": False}
    if letters and docs.keys() != {f"{ROOT}/{i}" for i in range(1, 214)}:
        raise ValueError("Incomplete Fronto snapshot; expected 213 letters")
    return docs


def sync(data_dir, collection, docs, *, prune=False, encoder_factory=dense.Encoder):
    if not docs:
        raise ValueError("Refusing empty import")
    model = dense.version_for("e5")
    data_dir.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(data_dir / "experimental.sqlite3")) as db, db:
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        old = {
            url: (role, sig)
            for url, role, sig in db.execute(
                "SELECT url,role,signature FROM documents WHERE collection=?", (collection,)
            )
        }
        removed = old.keys() - docs.keys()
        if removed and not prune:
            raise ValueError(
                f"{len(removed)} missing URLs; check snapshot or explicitly use --prune"
            )
        changed = {}
        for url, doc in docs.items():
            sig = sha256(
                json.dumps([doc, model, CHUNKING, VERSION], sort_keys=True).encode()
            ).hexdigest()
            if url not in old or old[url][1] != sig:
                changed[url] = sig
        report = dict(
            collection=collection,
            documents=len(docs),
            added=len(docs.keys() - old.keys()),
            updated=len(changed.keys() & old.keys()),
            removed=len(removed),
            unchanged=len(docs) - len(changed),
            encoded=0,
            refreshed=[],
        )
        affected = set()
        for url in removed | changed.keys():
            if url in old:
                affected.add(old[url][0])
                db.execute("DELETE FROM documents WHERE collection=? AND url=?", (collection, url))
        pending = []
        encoder = None
        for url, sig in changed.items():
            meta = docs[url].copy()
            text = meta.pop("text")
            affected.add(meta["role"])
            db.execute(
                "INSERT INTO documents VALUES(?,?,?,?,?)",
                (collection, url, meta["role"], json.dumps(meta), sig),
            )
            if encoder is None:
                encoder = encoder_factory(data_dir, key="e5")
                if encoder.version != model:
                    raise ValueError("Unexpected encoder version")
            for c in make_chunks(text.splitlines(), encoder=encoder):
                pending.append(
                    (collection, url, c.paragraph, c.word_start, c.word_end, model, c.text)
                )
        missing = [
            t
            for t in dict.fromkeys(p[-1] for p in pending)
            if not db.execute(
                "SELECT 1 FROM vectors WHERE model=? AND text=?", (model, t)
            ).fetchone()
        ]
        if missing:
            matrix = dense.validate(encoder.encode(missing), len(missing))
            db.executemany(
                "INSERT INTO vectors VALUES(?,?,?)",
                ((model, t, v.tobytes()) for t, v in zip(missing, matrix, strict=True)),
            )
            report["encoded"] = len(missing)
        db.executemany("INSERT INTO passages VALUES(NULL,?,?,?,?,?,?,?)", pending)
        if affected:
            db.execute("""DELETE FROM vectors WHERE NOT EXISTS
                (SELECT 1 FROM passages p WHERE p.model=vectors.model AND p.text=vectors.text)""")
        for role in sorted(affected):
            group = db.execute(
                """SELECT id,text FROM passages JOIN documents USING(collection,url)
                WHERE collection=? AND role=? ORDER BY id""",
                (collection, role),
            ).fetchall()
            db.executemany("DELETE FROM postings WHERE passage=?", ((i,) for i, _ in group))
            db.executemany("INSERT INTO postings VALUES(?,?,?)", contributions(group))
            report["refreshed"].append(role)
        report["passages"] = db.execute(
            "SELECT count(*) FROM passages WHERE collection=?", (collection,)
        ).fetchone()[0]
        return report


def search(data_dir, collection, role, question, method, limit):
    path = (data_dir / "experimental.sqlite3").resolve()
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        columns = ",embedding" if method != "bm25" else ""
        rows = []
        for record in db.execute(
            f"""SELECT id,paragraph,word_start,word_end,text,model,metadata
            {columns} FROM passages JOIN documents USING(collection,url)
            JOIN vectors USING(model,text) WHERE collection=? AND role=? ORDER BY id""",
            (collection, role),
        ):
            row = dict(record)
            if row.pop("model") != dense.version_for("e5"):
                raise ValueError("Re-sync with current E5 model")
            rows.append({**json.loads(row.pop("metadata")), **row})
        if not rows:
            raise ValueError("No experimental passages for that collection and role")
        scores = defaultdict(float)
        if method != "dense":
            for term, count in Counter(tokenize(question)).items():
                for i, w in db.execute(
                    """SELECT passage,weight FROM postings
                    JOIN passages ON id=passage JOIN documents USING(collection,url)
                    WHERE term=? AND collection=? AND role=?""",
                    (term, collection, role),
                ):
                    scores[i] += count * w
    if method != "bm25":
        matrix = dense.unpack(rows)
    lexical = sorted(
        ({**r, "score": scores[r["id"]]} for r in rows if r["id"] in scores),
        key=lambda r: (-r["score"], r["id"]),
    )
    if method == "bm25":
        return lexical[:limit]
    semantic = dense.dense_search(
        rows, matrix, dense.Encoder(data_dir, key="e5"), question, max(10, limit)
    )
    if method == "dense":
        return semantic[:limit]
    return fuse(lexical[: max(10, limit)], semantic)[:limit]


def register(commands, positive_int):
    sub = commands.add_parser("experiment", help="Isolated, unapproved local indexes")
    actions = sub.add_subparsers(dest="action", required=True)
    load = actions.add_parser("sync", help="Incrementally index staged documents with local E5")
    load.add_argument("--input", type=Path)
    load.add_argument("--prune", action="store_true", help="Remove absent URLs in this collection")
    find = actions.add_parser("search")
    for cmd in (load, find):
        cmd.add_argument("--collection", default="fronto")
    find.add_argument(
        "--role", choices=("direct", "contextual", "other", "uncertain", "unverified")
    )
    find.add_argument("--method", choices=("bm25", "dense", "hybrid"), default="bm25")
    find.add_argument("--limit", type=positive_int, default=3)
    find.add_argument("question")


def run(args):
    if args.action == "sync":
        return sync(
            args.data_dir,
            args.collection,
            snapshot(args.data_dir, args.collection, args.input),
            prune=args.prune,
        )
    role = args.role or ("direct" if args.collection == "fronto" else "unverified")
    return dict(
        experimental=True,
        collection=args.collection,
        role=role,
        results=search(
            args.data_dir, args.collection, role, args.question, args.method, args.limit
        ),
    )
