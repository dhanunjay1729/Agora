"""Run with `agora ingest` and `agora search 'Why fear death?'`."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from urllib.error import URLError

from agora.hybrid import CONSTANT, DEPTH, hybrid_search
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
    from agora.dense import MODELS

    embed = commands.add_parser("embed", help="Build local passage embeddings")
    embed.add_argument("--model", choices=MODELS, default="e5", help="Embedding model (default e5)")
    find.add_argument("--method", choices=["bm25", "dense", "hybrid"], default="bm25")
    find.add_argument(
        "--depth", type=positive_int, help="Candidates per hybrid ranking (default 10)"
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
        hybrid = args.command == "search" and args.method == "hybrid"
        if args.command == "search" and args.depth and not hybrid:
            parser.error("--depth applies only to hybrid search")
        if hybrid and args.limit > (args.depth or DEPTH):
            parser.error("Set --depth at least as high as --limit")
        dense = args.command == "search" and args.method != "bm25"
        metadata, rows = read_index(args.data_dir, dense=dense)
        if args.command == "embed":
            from hashlib import sha256

            from agora.dense import Encoder

            raw = (args.data_dir / metadata["raw_file"]).read_bytes()
            if sha256(raw).hexdigest() != metadata["sha256"]:
                raise ValueError("Source checksum mismatch. Run agora ingest again.")
            encoder = Encoder(args.data_dir, download=True, key=args.model)
            saved = ingest(
                raw, args.data_dir, metadata["max_words"], metadata["overlap"], encoder=encoder
            )
            print(f"Embedded {saved['chunk_count']} passages with {saved['encoder']}")
            return 0
        if args.command == "info":
            print(json.dumps(metadata, indent=2, ensure_ascii=False))
            return 0
        if dense:
            from agora.dense import Encoder, dense_search, key_for, unpack

            matrix = unpack(rows)
            model = Encoder(args.data_dir, key=key_for(metadata))
            if hybrid:
                results = hybrid_search(
                    rows, matrix, model, args.question, args.limit, depth=args.depth or DEPTH
                )
            else:
                results = dense_search(rows, matrix, model, args.question, args.limit)
        else:
            results = search(rows, args.question, args.limit)
        metric = {"hybrid": "RRF", "dense": "Cosine", "bm25": "BM25"}[args.method]
        if args.as_json:
            payload = {"source": metadata, "results": results}
            if hybrid:
                payload["rrf"] = {"depth": args.depth or DEPTH, "constant": CONSTANT}
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0
        print(
            f"{metadata['title']} | {metadata['author']} | translated by {metadata['translator']}"
        )
        print(metadata["url"])
        if not results:
            print("No matches. Try different wording.")
        for rank, result in enumerate(results, 1):
            print(
                f"\n#{rank} | chunk {result['id']} | paragraph {result['paragraph']} | "
                f"words [{result['word_start']}:{result['word_end']}] | "
                f"{metric} {result['score']:.4f}"
            )
            if hybrid:
                ranks = result["ranks"]
                print(f"BM25 rank {ranks.get('bm25', '—')} | Dense rank {ranks.get('dense', '—')}")
            if not dense:
                print("Matched terms: " + ", ".join(result["matched_terms"]))
            print(result["text"])
        return 0
    except (OSError, ValueError, sqlite3.Error, URLError) as exc:
        print(f"agora: {exc}", file=sys.stderr)
        return 1
