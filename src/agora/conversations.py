"""A derived search index for labeled conversations. Ordinary chunks stay intact."""

import re
import sqlite3
from contextlib import closing

import numpy as np

from agora.catalog import SOURCES
from agora.dense import validate
from agora.ingest import make_chunks
from agora.storage import cached_sources, read_index
from agora.turns import parse, prompt


def nonanswer(text):
    return bool(
        re.fullmatch(
            r"(?:i (?:do not|don['’]t) know|no idea|i(?: am|['’]m) not sure)[.!?]*",
            text.strip(),
            re.I,
        )
    )


def prepare(inputs, encoder, max_words, overlap):
    turns = {}
    answers = []
    parents = {}
    for slug, raw in sorted(inputs.items()):
        sequence = parse(slug, raw)
        target = SOURCES[slug].personality
        for i, turn in enumerate(sequence, 1):
            key = f"{slug}:{i}"
            prev = sequence[i - 2] if i > 1 else None
            parent = f"{slug}:{i - 1}" if prev and prev.speaker != turn.speaker else None
            turns[key] = (slug, i, turn, parent)
            if turn.speaker != target or nonanswer(turn.text):
                continue
            if parent:
                parents[parent] = prompt(encoder, prev.text)
            for c in make_chunks([turn.text], max_words, overlap, encoder=encoder):
                combined = prompt(encoder, prev.text, c.text) if parent else c.text
                answers.append((key, c, combined))
    if not answers:
        raise ValueError("No supported conversation sources indexed")
    return turns, answers, parents


def build(data_dir, encoder, progress=None):
    meta, _ = read_index(data_dir)
    inputs = cached_sources(data_dir, meta)
    turns, answers, parents = prepare(inputs, encoder, meta["max_words"], meta["overlap"])
    texts = set(parents.values())
    for _, c, combined in answers:
        texts.update((c.text, combined))
    ordered = sorted(texts, key=lambda t: (len(t), t))
    vectors = {}
    for i in range(0, len(ordered), 192):
        batch = ordered[i : i + 192]
        matrix = validate(encoder.encode(batch), len(batch))
        vectors.update((t, v.tobytes()) for t, v in zip(batch, matrix, strict=True))
        if progress:
            progress(len(vectors), len(ordered))
    with closing(sqlite3.connect(data_dir / "agora.db")) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        if dict(db.execute("SELECT slug,sha256 FROM sources")) != {
            s["slug"]: s["sha256"] for s in meta["sources"]
        }:
            raise ValueError("Collection changed during build. Retry agora conversations.")
        db.execute("DROP TABLE IF EXISTS answer_windows")
        db.execute("DROP TABLE IF EXISTS conversation_turns")
        db.execute("DROP TABLE IF EXISTS conversation_model")
        db.execute("CREATE TABLE conversation_model(version TEXT NOT NULL)")
        db.execute("INSERT INTO conversation_model VALUES (?)", (encoder.version,))
        db.execute("""CREATE TABLE conversation_turns(
            id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(slug),
            ordinal INTEGER NOT NULL, speaker TEXT NOT NULL, start_seconds INTEGER,
            body TEXT NOT NULL, parent_turn_id TEXT REFERENCES conversation_turns(id),
            context_vector BLOB, UNIQUE(source_id,ordinal))""")
        db.execute("""CREATE TABLE answer_windows(
            id INTEGER PRIMARY KEY,turn_id TEXT NOT NULL REFERENCES conversation_turns(id),
            word_start INTEGER NOT NULL, word_end INTEGER NOT NULL,
            answer_vector BLOB NOT NULL,combined_vector BLOB NOT NULL)""")
        db.executemany(
            "INSERT INTO conversation_turns VALUES (?,?,?,?,?,?,?,?)",
            (
                (
                    key,
                    slug,
                    i,
                    t.speaker,
                    t.start,
                    t.text,
                    parent,
                    vectors[parents[key]] if key in parents else None,
                )
                for key, (slug, i, t, parent) in turns.items()
            ),
        )
        db.executemany(
            "INSERT INTO answer_windows VALUES (?,?,?,?,?,?)",
            (
                (i, key, c.word_start, c.word_end, vectors[c.text], vectors[combined])
                for i, (key, c, combined) in enumerate(answers, 1)
            ),
        )
    return len(turns), len(answers), len(parents)


def matrix(blobs):
    from agora.dense import DIM

    if any(not isinstance(b, bytes) or len(b) != 4 * DIM for b in blobs):
        raise ValueError("Damaged conversation index. Run agora conversations.")
    return validate(np.frombuffer(b"".join(blobs), dtype="<f4").reshape(-1, DIM), len(blobs))


class ConversationIndex:
    """Load one filtered snapshot and score each distinct parent only once."""

    def __init__(self, data_dir, person=None, source_id=None, kind=None):
        path = (data_dir / "agora.db").resolve()
        if not path.is_file():
            raise ValueError("Run agora ingest first.")
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN")
            if not db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='conversation_model'"
            ).fetchone():
                raise ValueError("Build the conversation index with 'agora conversations' first.")
            self.version = db.execute("SELECT version FROM conversation_model").fetchone()[0]
            sources = {
                r["slug"]: dict(r)
                for r in db.execute("SELECT * FROM sources")
                if (not person or r["person_id"] == person)
                and (not source_id or r["slug"] == source_id)
                and (not kind or r["kind"] == kind)
            }
            turns = {
                r["id"]: r
                for r in db.execute("SELECT * FROM conversation_turns")
                if r["source_id"] in sources
            }
            self.rows = []
            indices = []
            parent_indices = {}
            answers = []
            combined = []
            contexts = []
            for window in db.execute("SELECT * FROM answer_windows ORDER BY id"):
                if window["turn_id"] not in turns:
                    continue
                turn = turns[window["turn_id"]]
                source = sources[turn["source_id"]]
                pid = turn["parent_turn_id"]
                context = None
                if pid:
                    parent = turns[pid]
                    if pid not in parent_indices:
                        parent_indices[pid] = len(contexts)
                        contexts.append(parent["context_vector"])
                    context = dict(
                        speaker=parent["speaker"],
                        text=parent["body"],
                        start_seconds=parent["start_seconds"],
                    )
                indices.append(parent_indices.get(pid, -1))
                start, end = window["word_start"], window["word_end"]
                self.rows.append(
                    dict(
                        id=window["id"],
                        turn_id=turn["id"],
                        parent_turn_id=pid,
                        source_id=turn["source_id"],
                        speaker=turn["speaker"],
                        context=context,
                        start_seconds=turn["start_seconds"],
                        word_start=start,
                        word_end=end,
                        text=" ".join(turn["body"].split()[start:end]),
                        **{
                            k: source[k]
                            for k in ("title", "author", "kind", "url", "original_url", "person_id")
                        },
                    )
                )
                answers.append(window["answer_vector"])
                combined.append(window["combined_vector"])
        if not answers:
            raise ValueError("No conversational answers match these filters.")
        self.answers = matrix(answers)
        self.combined = matrix(combined)
        self.parents = matrix(contexts) if contexts else None
        self.indices = np.array(indices)

    def scores(self, query, strategy, weight=0.3):
        if not 0 <= weight <= 1:
            raise ValueError("Context weight must be between zero and one")
        if strategy == "combined":
            return self.combined @ query
        if strategy not in {"answer", "separate"}:
            raise ValueError("Unknown conversation strategy")
        scores = self.answers @ query
        if strategy == "separate" and self.parents is not None:
            parent_scores = self.parents @ query
            linked = self.indices >= 0
            scores[linked] = (1 - weight) * scores[linked] + weight * parent_scores[
                self.indices[linked]
            ]
        return scores

    def rank(self, query, strategy, weight=0.3, limit=None):
        scores = self.scores(query, strategy, weight)
        seen = set()
        hits = []
        for i in np.argsort(-scores, kind="stable"):
            row = self.rows[i]
            if row["turn_id"] in seen:
                continue
            seen.add(row["turn_id"])
            hits.append({**row, "score": float(scores[i])})
            if len(hits) == limit:
                break
        return hits


def search_conversations(args):
    import json

    from agora.dense import Encoder, key_for

    index = ConversationIndex(args.data_dir, args.person, args.source, args.kind)
    model = Encoder(args.data_dir, key=key_for({"encoder": index.version}))
    hits = (
        index.rank(model.query(args.question), args.strategy, args.context_weight, args.limit)
        if args.question.strip()
        else []
    )
    if args.as_json:
        print(
            json.dumps(
                dict(
                    strategy=args.strategy,
                    encoder=index.version,
                    context_weight=args.context_weight if args.strategy == "separate" else None,
                    results=hits,
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    for hit in hits:
        print(f"\n{hit['title']} | turn {hit['turn_id']} | {hit['score']:.4f}")
        print(hit["url"])
        if hit["original_url"]:
            print(hit["original_url"])
        for label, part in [("Context", hit["context"]), ("Evidence", hit)]:
            if part:
                start = part["start_seconds"]
                stamp = f" ({start}s)" if start is not None else ""
                print(f"{label} · {part['speaker']}{stamp}\n{part['text']}")
