"""Run with `agora ingest` and `agora search 'Why fear death?'`."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from urllib.error import URLError

from agora.ingest import APOLOGY, download
from agora.retrieval import search
from agora.storage import ingest, read_index


def positive_int(value: str) -> int:
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agora: retrieve evidence from Plato's Apology")
    parser.add_argument("--data-dir", type=Path, default=Path(".data"))
    commands = parser.add_subparsers(dest="command", required=True)
    load = commands.add_parser("ingest", help="Download the reviewed edition and build an index")
    load.add_argument("--file", type=Path, help="Use a previously downloaded complete edition")
    load.add_argument("--max-words", type=positive_int, default=180)
    load.add_argument("--overlap", type=int, default=30)
    find = commands.add_parser(
        "search", help="Print ranked source passages, without LLM generation"
    )
    find.add_argument("question")
    find.add_argument("--limit", type=positive_int, default=3)
    find.add_argument("--json", action="store_true", dest="as_json")
    commands.add_parser("info", help="Show source provenance and chunking configuration")
    args = parser.parse_args(argv)
    try:
        if args.command == "ingest":
            if not 0 <= args.overlap < args.max_words:
                raise ValueError("Require 0 <= overlap < max_words")
            raw = args.file.read_bytes() if args.file else download(APOLOGY)
            metadata = ingest(raw, args.data_dir, args.max_words, args.overlap)
            print(
                f"Indexed {metadata['paragraph_count']} paragraphs as "
                f"{metadata['chunk_count']} chunks in {args.data_dir / 'agora.db'}"
            )
            print(f"{APOLOGY.title} | {APOLOGY.author} | translated by {APOLOGY.translator}")
            return 0
        metadata, rows = read_index(args.data_dir)
        if args.command == "info":
            print(json.dumps(metadata, indent=2, ensure_ascii=False))
            return 0
        results = search(rows, args.question, args.limit)
        if args.as_json:
            print(
                json.dumps({"source": metadata, "results": results}, ensure_ascii=False, indent=2)
            )
            return 0
        print(
            f"{metadata['title']} | {metadata['author']} | translated by {metadata['translator']}"
        )
        print(metadata["url"])
        if not results:
            print("No matching keywords. Try different wording; semantic search comes next.")
        for rank, result in enumerate(results, 1):
            print(
                f"\n#{rank} | chunk {result['id']} | paragraph {result['paragraph']} | "
                f"words [{result['word_start']}:{result['word_end']}] | "
                f"BM25 {result['score']:.4f}"
            )
            print("Matched terms: " + ", ".join(result["matched_terms"]))
            print(result["text"])
        return 0
    except (OSError, ValueError, sqlite3.Error, URLError) as exc:
        print(f"agora: {exc}", file=sys.stderr)
        return 1
