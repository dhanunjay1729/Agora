"""Run with `agora ingest` and `agora search 'Why fear death?'`."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from urllib.error import URLError

from agora.catalog import SOURCES
from agora.hybrid import CONSTANT, DEPTH, hybrid_search
from agora.ingest import download
from agora.lexical import indexed, rebuild, search_scope
from agora.storage import cached_sources, ingest, read_index


def positive_int(value: str) -> int:
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be positive")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Agora: retrieve evidence from the local collection"
    )
    parser.add_argument("--data-dir", type=Path, default=Path(".data"))
    commands = parser.add_subparsers(dest="command", required=True)
    load = commands.add_parser("ingest", help="Download the reviewed edition and build an index")
    target = load.add_mutually_exclusive_group()
    target.add_argument("--source", choices=SOURCES, metavar="SLUG", default="apology")
    target.add_argument("--all", action="store_true", help="Add all missing catalogue entries")
    commands.add_parser("lexical", help="Build BM25 postings for an existing index")
    commands.add_parser("catalog", help="List available sources without downloading")
    find_persons = sorted({s.person_id for s in SOURCES.values()})
    target.add_argument("--person", choices=find_persons, help="Add missing sources for one person")
    load.add_argument("--file", type=Path, help="Use a previously downloaded complete edition")
    load.add_argument("--max-words", type=positive_int)
    load.add_argument("--overlap", type=int)
    find = commands.add_parser(
        "search", help="Print ranked source passages, without LLM generation"
    )
    from agora.dense import MODELS

    conv = commands.add_parser("conversations", help="Build a separate speaker-turn index")
    conv.add_argument("--model", choices=MODELS, default="e5")
    mode = find.add_mutually_exclusive_group()
    mode.add_argument(
        "--conversation",
        dest="strategy",
        action="store_const",
        const="separate",
        help="Search labeled turns with separate scoring",
    )
    mode.add_argument(
        "--strategy",
        choices=["answer", "combined", "separate"],
        help="Search labeled conversations with dense ranking",
    )
    find.add_argument(
        "--context-weight", type=float, help="Parent weight for separate scoring (0.3)"
    )
    embed = commands.add_parser("embed", help="Build local passage embeddings")
    embed.add_argument("--model", choices=MODELS, default="e5", help="Embedding model (default e5)")
    find.add_argument("--person", choices=find_persons)
    find.add_argument("--kind", choices=sorted({s.kind for s in SOURCES.values()}))
    find.add_argument("--source", choices=SOURCES, metavar="SLUG", help="Rank only this work")
    find.add_argument("--method", choices=["bm25", "dense", "hybrid"])
    find.add_argument(
        "--dense-weight", type=float, help="Dense vote weight in hybrid search (default 1)"
    )
    find.add_argument("--parallel", action="store_true", help="Overlap hybrid search branches")
    find.add_argument(
        "--depth", type=positive_int, help="Candidates per hybrid ranking (default 10)"
    )
    find.add_argument("question")
    find.add_argument("--limit", type=positive_int, default=3)
    find.add_argument("--json", action="store_true", dest="as_json")
    commands.add_parser("info", help="Show source provenance and chunking configuration")
    chat = commands.add_parser("chat", help="Start or resume a conversation", allow_abbrev=False)
    identity = chat.add_mutually_exclusive_group(required=True)
    identity.add_argument("--person", choices=find_persons, help="Start a new session")
    identity.add_argument("--resume", metavar="ID", help="Resume a saved session")
    chat.add_argument("--live", action="store_true", help="Pay for Luna answers and review")
    chat.add_argument("--voice", action="store_true", help="Experimental simulated voice")
    chat.add_argument("--resolve", action="store_true", help="Use paid Luna follow-up resolution")
    ask = commands.add_parser("ask", help="Preview the evidence for a question offline")
    ask.add_argument("--person", required=True, choices=find_persons)
    ask.add_argument("--rerank", action="store_true")
    ask.add_argument(
        "--expand",
        action="store_true",
        help="Keep E5 top three and add up to three hybrid or reranked passages",
    )
    ask.add_argument("--live", action="store_true", help="Send evidence to paid Gateway")
    ask.add_argument("question")
    discover = commands.add_parser("discover", help="Plan searches or stage untrusted pages")
    discover.add_argument("--person")
    discover.add_argument("--topic", action="append")
    mode = discover.add_mutually_exclusive_group()
    mode.add_argument(
        "--parallel", action="store_true", help="Paid Luna + Parallel Fast search and crawl"
    )
    mode.add_argument("--seed", action="append", help="Fetch this URL and same-host links")
    mode.add_argument("--replay", type=Path, help="Replay the saved Parallel pilot offline")
    mode.add_argument("--from-pages", type=Path, help="Reassess saved discovery pages offline")
    discover.add_argument(
        "--podcast-archive", action="store_true", help="Include Lex Fridman's public episode index"
    )
    discover.add_argument("--limit", type=positive_int, default=10)
    discover.add_argument("--depth", type=int, choices=[0, 1, 2], default=1)
    archive = commands.add_parser("fronto", help="Stage the 213-entry correspondence archive")
    archive.add_argument("--download", action="store_true", help="Fetch missing public HTML")
    from agora import experimental

    experimental.register(commands, positive_int)
    collect = commands.add_parser("collect", help="Stage unapproved publisher and Atom sources")
    collect.add_argument("--person", required=True)
    collect.add_argument("--seed", action="append")
    collect.add_argument("--limit", type=positive_int, default=5)
    auto = commands.add_parser("onboard", help="Paid name-only discovery into unapproved JSON")
    auto.add_argument("--person", required=True)
    auto.add_argument("--parallel", action="store_true", required=True, help="Pay for one search")
    auto.add_argument("--limit", type=positive_int, default=8)
    args = parser.parse_args(argv)
    try:
        if args.command == "onboard":
            from agora.autonomous import run

            print(json.dumps(run(args), ensure_ascii=False, indent=2))
            return 0
        if args.command == "collect":
            from agora.connectors import run

            print(run(args))
            return 0
        if args.command == "experiment":
            print(json.dumps(experimental.run(args), indent=2, ensure_ascii=False))
            return 0
        if args.command == "fronto":
            from agora.correspondence import process

            print(json.dumps(process(args.data_dir / "fronto-stage", args.download), indent=2))
            return 0
        if args.command == "discover":
            from agora.discovery import run

            print(json.dumps(run(args), indent=2, ensure_ascii=False))
            return 0
        if args.command == "chat":
            from agora.chat_cli import run

            return run(args)
        if args.command == "ask":
            from agora.ask import retrieve

            request = retrieve(
                args.data_dir, args.person, args.question, rerank=args.rerank, expand=args.expand
            )
            if args.live:
                from agora.ask import answer
                from agora.gateway import Gateway

                gateway = Gateway(luna=True, contract="draft")
                reviewer = Gateway(luna=True, contract="review")
                payload = answer(request, gateway, reviewer=reviewer)
                payload["billing"] = {
                    "model": gateway.model,
                    "reviewer": reviewer.model,
                    "charged_nano_usd": sum(
                        g.billing["charged_nano_usd"] for g in (gateway, reviewer)
                    ),
                    "calls": gateway.billing["calls"] + reviewer.billing["calls"],
                }
            else:
                payload = {"status": "preview", **request}
            print(json.dumps(payload, indent=2, ensure_ascii=False))
            return 0
        if args.command == "lexical":
            rebuild(args.data_dir)
            print("Built BM25 index.")
            return 0
        if args.command == "catalog":
            for slug, source in sorted(SOURCES.items()):
                print(f"{source.person_id} | {slug} | {source.title} | {source.url}")
            return 0
        if args.command == "ingest":
            bulk = args.all or args.person
            if bulk and args.file:
                raise ValueError("--file requires a single source")
            previous = {}
            if (args.data_dir / "agora.db").is_file():
                previous, _ = read_index(args.data_dir)
            max_words = args.max_words or previous.get("max_words", 180)
            overlap = previous.get("overlap", 30) if args.overlap is None else args.overlap
            if not 0 <= overlap < max_words:
                raise ValueError("Require 0 <= overlap < max_words")
            skip = None if bulk else args.source
            raw = cached_sources(args.data_dir, previous, skip=skip) if previous else {}
            if bulk:
                missing = [
                    slug
                    for slug, source in SOURCES.items()
                    if slug not in raw and (not args.person or source.person_id == args.person)
                ]
                if not missing and (max_words, overlap) == (
                    previous["max_words"],
                    previous["overlap"],
                ):
                    print("All selected sources are already indexed.")
                    return 0
                downloads = {}
                for slug in missing:
                    print(f"Fetching {slug}...", file=sys.stderr)
                    source = SOURCES[slug]
                    if source.url not in downloads:
                        downloads[source.url] = download(source)
                    raw[slug] = downloads[source.url]
            else:
                raw[args.source] = (
                    args.file.read_bytes() if args.file else download(SOURCES[args.source])
                )
            metadata = ingest(raw, args.data_dir, max_words, overlap)
            print(
                f"Indexed {metadata['paragraph_count']} paragraphs as "
                f"{metadata['chunk_count']} chunks in {args.data_dir / 'agora.db'}"
            )
            print(f"{len(raw)} sources indexed. Run agora embed for dense search.")
            return 0
        if args.command == "conversations":
            from agora.conversations import build
            from agora.dense import Encoder

            stats = build(
                args.data_dir,
                Encoder(args.data_dir, key=args.model, download=True),
                lambda done, total: print(f"Encoded {done}/{total}", file=sys.stderr),
            )
            print(f"{stats[0]} turns, {stats[1]} answer windows, {stats[2]} parent vectors")
            return 0
        if args.command == "search":
            if args.dense_weight is not None and args.method != "hybrid":
                parser.error("--dense-weight requires --method hybrid")
            if args.parallel and args.method != "hybrid":
                parser.error("--parallel requires --method hybrid")
            if args.context_weight is not None and args.strategy != "separate":
                raise ValueError("--context-weight requires --strategy separate")
            if args.strategy:
                from agora.conversations import search_conversations

                if args.method not in (None, "dense") or args.depth:
                    raise ValueError("Conversation strategies use dense search only")
                if args.context_weight is None:
                    args.context_weight = 0.3
                if not 0 <= args.context_weight <= 1:
                    raise ValueError("Context weight must be between zero and one")
                search_conversations(args)
                return 0
            args.method = args.method or "bm25"
        hybrid = args.command == "search" and args.method == "hybrid"
        if args.command == "search" and args.depth and not hybrid:
            parser.error("--depth applies only to hybrid search")
        if hybrid and args.limit > (args.depth or DEPTH):
            parser.error("Set --depth at least as high as --limit")
        dense = args.command == "search" and args.method != "bm25"
        metadata, rows = read_index(
            args.data_dir,
            dense=dense,
            person=getattr(args, "person", None),
            source_id=getattr(args, "source", None),
            kind=getattr(args, "kind", None),
        )
        if args.command == "embed":
            from agora.dense import Encoder

            raw = cached_sources(args.data_dir, metadata)
            encoder = Encoder(args.data_dir, download=True, key=args.model)
            saved = ingest(
                raw, args.data_dir, metadata["max_words"], metadata["overlap"], encoder=encoder
            )
            print(f"Embedded {saved['chunk_count']} passages with {saved['encoder']}")
            return 0
        if args.command == "info":
            print(json.dumps(metadata, indent=2, ensure_ascii=False))
            return 0
        rows = search_scope(rows, args.source)
        lexical = indexed(args.data_dir, metadata, args.person, args.source, args.kind)
        if dense:
            from agora.dense import Encoder, dense_search, key_for, unpack

            matrix = unpack(rows)
            model = Encoder(args.data_dir, key=key_for(metadata))
            if hybrid:
                results = hybrid_search(
                    rows,
                    matrix,
                    model,
                    args.question,
                    args.limit,
                    depth=args.depth or DEPTH,
                    lexical=lexical,
                    parallel=args.parallel,
                    dense_weight=1.0 if args.dense_weight is None else args.dense_weight,
                )
            else:
                results = dense_search(rows, matrix, model, args.question, args.limit)
        else:
            results = lexical(rows, args.question, args.limit)
        metric = {"hybrid": "RRF", "dense": "Cosine", "bm25": "BM25"}[args.method]
        if args.as_json:
            payload = {"source": metadata, "results": results}
            if hybrid:
                payload["rrf"] = {"depth": args.depth or DEPTH, "constant": CONSTANT}
                if args.dense_weight is not None:
                    payload["rrf"]["dense_weight"] = args.dense_weight
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 0
        if not results:
            print("No matches. Try different wording.")
        for rank, result in enumerate(results, 1):
            print(
                f"\n#{rank} | chunk {result['id']} | paragraph {result['paragraph']} | "
                f"words [{result['word_start']}:{result['word_end']}] | "
                f"{metric} {result['score']:.4f}"
            )
            print(f"{result['personality']} | {result['title']} by {result['author']}")
            if result["translator"]:
                print("Translated by", result["translator"])
            if result["published"]:
                print("Published", result["published"])
            if result.get("original_url"):
                print("Format", result["kind"])
                if result.get("speaker"):
                    print("Attributed speaker", result["speaker"])
                start = result.get("start_seconds")
                original = result["original_url"]
                if start is not None:
                    print("Block or turn starts at", start, "seconds")
                    if original.startswith("https://www.youtube.com/watch?v="):
                        original += f"&t={start}s"
                print("Original", original)
                print("Indexed edition", result["url"])
            else:
                print(result["url"])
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
