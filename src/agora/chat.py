"""Local chat history. Stored messages and references are never retrieval evidence."""

import json
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from agora.catalog import SOURCES
from agora.transcript import replies

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY NOT NULL,
    person_id TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS chat_turns (
    session_id TEXT NOT NULL REFERENCES sessions(id),
    number INTEGER NOT NULL CHECK (number > 0),
    user_message TEXT NOT NULL,
    resolved_question TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('answered','partial','insufficient','withheld')),
    claims TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (session_id, number)
);
"""


def citation(source):
    """Keep provenance, not chunk IDs, transient E labels or passage bodies."""
    return {
        "person_id": source["person_id"],
        "source_id": source["source_id"],
        "attribution": source["attribution"],
        "author": source["author"],
        "speaker": source["speaker"],
        "text_sha256": sha256(source["text"].encode()).hexdigest(),
    }


def _claims(request, result):
    status, claims = result.get("status"), result.get("claims")
    if status not in ("answered", "partial", "insufficient", "withheld"):
        raise ValueError("Expected a completed answer")
    if not isinstance(claims, list) or bool(claims) != (status in ("answered", "partial")):
        raise ValueError("Claims do not match answer status")
    history = replies(request)
    saved = []
    for claim in claims:
        refs = claim["citations"]
        if not refs or len(set(refs)) != len(refs):
            raise ValueError("Missing or repeated citation")
        citations = []
        for ref in refs:
            source = history.get(ref) or request["evidence"].get(ref)
            if (
                not source
                or source["person_id"] != request["person"]
                or source != result["sources"].get(ref)
            ):
                raise ValueError("Citation does not match this request")
            citations.append(citation(source))
        saved.append({"kind": claim["kind"], "text": claim["text"], "citations": citations})
    return json.dumps(saved, ensure_ascii=False)


class ChatStore:
    """One local user. Session IDs separate threads and are not authentication."""

    def __init__(self, data_dir: Path):
        data_dir.mkdir(parents=True, exist_ok=True)
        self.path = data_dir / "chat.sqlite3"
        if not self.path.exists():
            self.path.touch(mode=0o600)
        with closing(self._connect()) as db:
            db.executescript(SCHEMA)

    def _connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def create(self, person: str) -> str:
        if person not in {s.person_id for s in SOURCES.values()}:
            raise ValueError("Unknown personality")
        session = uuid4().hex
        with closing(self._connect()) as db, db:
            db.execute("INSERT INTO sessions(id, person_id) VALUES (?, ?)", (session, person))
        return session

    @staticmethod
    def _person(db, session):
        row = db.execute("SELECT person_id FROM sessions WHERE id = ?", (session,)).fetchone()
        if row is None:
            raise ValueError("Unknown chat session")
        return row["person_id"]

    def history(self, session: str, *, limit: int | None = None):
        """Resume by ID. Return the newest N turns in chronological order."""
        if limit is not None and (type(limit) is not int or limit < 1):
            raise ValueError("History limit must be a positive integer")
        with closing(self._connect()) as db:
            person = self._person(db, session)
            rows = db.execute(
                "SELECT number, user_message, resolved_question, status, claims, created_at "
                "FROM chat_turns WHERE session_id = ? ORDER BY number DESC LIMIT ?",
                (session, -1 if limit is None else limit),
            ).fetchall()
        turns = [{**row, "claims": json.loads(row["claims"])} for row in reversed(rows)]
        return {"person": person, "turns": turns}

    def turn(self, session: str, number: int):
        """Load a single archived turn without reading the rest of the session."""
        if type(number) is not int or number < 1:
            raise ValueError("Invalid turn number")
        with closing(self._connect()) as db:
            person = self._person(db, session)
            row = db.execute(
                "SELECT user_message, claims FROM chat_turns WHERE session_id = ? AND number = ?",
                (session, number),
            ).fetchone()
        if row is None:
            raise ValueError("Unknown chat turn")
        return person, row["user_message"], json.loads(row["claims"])

    def append(self, session: str, message: str, request, result, *, expected_turn: int) -> int:
        """Save answer() output against the last turn seen before generation (0 if new)."""
        if type(expected_turn) is not int or expected_turn < 0:
            raise ValueError("Invalid previous turn")
        if not message.strip() or not request["question"].strip():
            raise ValueError("Empty chat message or resolved question")
        claims = _claims(request, result)
        with closing(self._connect()) as db, db:
            # Serialize only the read/check/insert, never retrieval or model calls.
            db.execute("BEGIN IMMEDIATE")
            if self._person(db, session) != request["person"]:
                raise ValueError("Wrong personality for chat session")
            last = (
                db.execute(
                    "SELECT MAX(number) FROM chat_turns WHERE session_id = ?", (session,)
                ).fetchone()[0]
                or 0
            )
            if last != expected_turn:
                raise ValueError("Chat changed during generation. Reload history.")
            db.execute(
                "INSERT INTO chat_turns "
                "(session_id, number, user_message, resolved_question, status, claims) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (session, last + 1, message, request["question"], result["status"], claims),
            )
        return last + 1
