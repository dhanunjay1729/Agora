"""Terminal conversation loop. Only explicitly live questions can reach the Gateway."""

import json
import sys
from pathlib import Path

from agora.chat import ChatStore
from agora.chat_answer import recover_sources, respond
from agora.chat_retrieval import retrieve_snapshot
from agora.dense import Encoder
from agora.gateway import Gateway

HELP = "/history   /sources N   /new   /help   /exit"


def clean(text):
    """Keep terminal controls out of displayed model, user and source text."""
    return "".join(c if c.isprintable() else " " for c in str(text))


def show_source(label, row):
    print(f"[{label}] {clean(row.get('title') or row['source_id'])} · {clean(row['author'])}")
    print(clean(row.get("original_url") or row.get("url") or row["source_id"]))
    print(clean(row["text"]))


def show_turn(number, turn):
    print(f"Turn {number} · {turn['status']}")
    if not turn["claims"]:
        print(
            "No answer passed review."
            if turn["status"] == "withheld"
            else "Insufficient evidence for an answer."
        )
    index = 0
    for claim in turn["claims"]:
        labels = []
        for ref in claim["citations"]:
            index += 1
            labels.append(str(index) if isinstance(ref, dict) else ref)
        print(f"{clean(claim['kind'])} · {clean(claim['text'])} [{', '.join(labels)}]")


def live_turn(store, session, message, encoder, resolve, profiles=None):
    providers = dict(
        draft=Gateway(luna=True, contract="draft"), reviewer=Gateway(luna=True, contract="review")
    )
    if resolve:
        providers["resolve_with"] = Gateway(luna=True)
    try:
        result = respond(
            store,
            session,
            message,
            encoder,
            profiles=profiles,
            voice=profiles is not None,
            **providers,
        )
    except (ValueError, OSError, KeyboardInterrupt):
        print("Live turn interrupted. Check billing for any outstanding hold.", file=sys.stderr)
        raise
    finally:
        charged = sum(p.billing["charged_nano_usd"] for p in providers.values())
        print(f"Settled this turn USD {charged / 1_000_000_000:.9f}")
    if result["status"] == "clarify":
        print(result["message"], "Please rephrase the full question.")
        return
    show_turn(result["turn"], result)
    for ref, source in result["sources"].items():
        print(
            f"[{ref}] {clean(source.get('title') or source['source_id'])} · "
            f"{clean(source.get('original_url') or source.get('url') or source['source_id'])}"
        )


def run(args):
    if args.resolve and not args.live:
        raise ValueError("--resolve requires --live")
    profiles = None
    if args.voice:
        if not args.live:
            raise ValueError("--voice requires --live")
        path = Path(__file__).resolve().parents[2] / "evaluation/reasoning/profiles.json"
        if not path.is_file():
            raise ValueError("--voice requires the Agora checkout with compiled profiles")
        profiles = json.loads(path.read_text())
        print("AI simulation · first-person advice is an interpretation, never actual speech.")
    store = ChatStore(args.data_dir)
    session = store.create(args.person) if args.person else args.resume
    snapshot = store.history(session, limit=1)
    person = snapshot["person"]
    mode = "Live · paid Luna generation and review" if args.live else "Offline · previews unsaved"
    print(mode + (" + paid follow-up resolution" if args.resolve else ""))
    print(f"{person} · Session {session}")
    print(HELP)
    encoder = None
    while True:
        try:
            message = input("You> ").strip()
            if not message:
                continue
            if message == "/exit":
                break
            if message == "/help":
                print(HELP)
            elif message == "/new":
                session = store.create(person)
                snapshot = store.history(session, limit=1)
                print(f"{person} · Session {session}")
            elif message == "/history":
                print("AI conversation history · may contain simulated first-person advice.")
                turns = store.history(session)["turns"]
                if not turns:
                    print("No saved turns.")
                for turn in turns:
                    print(f"You · {clean(turn['user_message'])}")
                    show_turn(turn["number"], turn)
            elif message.split()[0] == "/sources":
                parts = message.split()
                if (
                    len(parts) != 2
                    or not parts[1].isascii()
                    or not parts[1].isdigit()
                    or len(parts[1]) > 18
                ):
                    print("Usage: /sources N")
                    continue
                number = int(parts[1])
                sources = recover_sources(store, session, number)
                if not sources:
                    print("No citations for this turn.")
                for i, source in enumerate(sources, 1):
                    show_source(f"Turn {number} · citation {i}", source)
            elif message.startswith("/"):
                print("Unknown command.", HELP)
            else:
                if encoder is None:
                    encoder = Encoder(args.data_dir, key="e5")
                if args.live:
                    live_turn(store, session, message, encoder, args.resolve, profiles)
                else:
                    preview = retrieve_snapshot(store, snapshot, message, encoder)
                    print("Search query ·", clean(preview["retrieval_query"]))
                    for ref, row in preview["request"]["evidence"].items():
                        show_source(ref, row)
                    snapshot["turns"] = [dict(number=0, user_message=message)]
        except (EOFError, KeyboardInterrupt):
            print()
            break
        except (ValueError, OSError) as exc:
            print(f"agora: {clean(exc)}", file=sys.stderr)
    return 0
