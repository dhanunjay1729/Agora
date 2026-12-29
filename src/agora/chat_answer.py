"""One reviewed chat exchange with optional resolution and optimistic persistence."""

import json
import re

from agora import resolver
from agora.ask import answer, context
from agora.chat import citation
from agora.chat_retrieval import retrieve_snapshot, window_query
from agora.lexical import search_scope
from agora.storage import read_index
from agora.transcript import reply_source


def recent(turns):
    """Keep whole messages, without evidence, citation maps or old search rewrites."""
    kept = []
    for turn in reversed(turns[-4:]):
        item = {
            "user": turn["user_message"],
            "assistant": [{"kind": c["kind"], "text": c["text"]} for c in turn["claims"]],
            "status": turn["status"],
        }
        if len(json.dumps([item, *kept]).encode()) > 6000:
            break
        kept.insert(0, item)
    return kept


def respond(
    store,
    session,
    message,
    encoder,
    *,
    draft,
    reviewer,
    resolve_with=None,
    profiles=None,
    voice=False,
):
    """Providers are explicit. A clarification is a prompt to rephrase, not a saved answer."""
    if reviewer is None or reviewer is draft:
        raise ValueError("Chat requires a separate reviewer")
    snapshot = store.history(session, limit=4)
    history = recent(snapshot["turns"])
    window_query(message, [], 0, encoder)
    resolved = None
    if resolve_with is not None and history:
        reply = " ".join(c["text"] for c in history[-1]["assistant"])
        data = dict(history=[t["user"] for t in history], reply=reply, message=message)
        decision = resolve_with.generate(system=resolver.SYSTEM, data=json.dumps(data))
        resolver.validate(decision, message)
        if decision["action"] == "clarify":
            return {"status": "clarify", "message": "Which topic or claim do you mean?"}
        if decision["action"] == "reply" and not reply:
            raise ValueError("No previous reply to resolve")
        resolved = decision["question"]
        if decision["action"] == "raw":
            history = []

    turn = retrieve_snapshot(store, snapshot, message, encoder, resolved=resolved)
    request = turn["request"]
    number = turn["expected_turn"] + 1
    request["evidence"] = {f"T{number}{k}": v for k, v in request["evidence"].items()}
    request["conversation"] = {"history": history, "resolved_question": resolved}
    result = answer(request, draft, reviewer=reviewer, profiles=profiles, voice=voice)
    saved = store.append(
        session,
        message,
        {**request, "question": resolved or message},
        result,
        expected_turn=turn["expected_turn"],
    )
    return {"turn": saved, **result}


def recover_sources(store, session, number):
    """Recover an entire turn's references or fail closed on missing/ambiguous matches."""
    person, message, claims = store.turn(session, number)
    wanted = [ref for claim in claims for ref in claim["citations"]]
    if not wanted:
        return []
    matches = {}
    slugs = {ref["source_id"] for ref in wanted if ref["attribution"] != "transcript"}
    rows = read_index(store.path.parent, person=person)[1] if slugs else []
    for ref in wanted:
        if ref["attribution"] != "transcript":
            continue
        match = re.fullmatch(r"H([1-4])C([1-9][0-9]*)", ref["source_id"])
        if not match:
            raise ValueError("Invalid history reference")
        offset, index = map(int, match.groups())
        _, _, previous = store.turn(session, number - offset)
        if index <= len(previous):
            prior = reply_source(person, offset, index, previous[index - 1]["text"])
            matches[tuple(sorted(citation(prior).items()))] = [prior]
    for row in search_scope(rows):
        if row["source_id"] not in slugs or row["speaker"] not in (None, row["personality"]):
            continue
        source = context(person, message, [row])["evidence"]["E1"]
        key = tuple(sorted(citation(source).items()))
        matches.setdefault(key, []).append(source)
    recovered = []
    for ref in wanted:
        found = matches.get(tuple(sorted(ref.items())), [])
        if len(found) != 1:
            raise ValueError("Original citation missing, changed or ambiguous")
        recovered.append(found[0])
    return recovered
