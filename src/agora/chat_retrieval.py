"""Local follow-up retrieval. History can affect ranking, never supply evidence."""

from agora.ask import context
from agora.dense import dense_search, key_for, unpack
from agora.lexical import search_scope
from agora.storage import read_index


def window_query(message, turns, size, encoder):
    """Keep the newest contiguous suffix of whole messages that fits E5."""
    if type(size) is not int or size < 0:
        raise ValueError("Invalid history window")
    if not message.strip():
        raise ValueError("Question cannot be blank")
    if not encoder.fits_query(message):
        raise ValueError("Current question exceeds the encoder limit")
    query = message
    for turn in reversed(turns[-size:] if size else []):
        candidate = turn["user_message"] + " " + query
        if not encoder.fits_query(candidate):
            break
        query = candidate
    return query


def blend(primary, secondary):
    """Reserve one slot for the other query and fill overlaps in rank order."""
    ordered = primary[:2] + secondary[:1] + primary[2:] + secondary[1:]
    return list(dict.fromkeys(ordered))[:3]


def retrieve_turn(store, session, message, encoder):
    """Return fresh evidence and a version for ChatStore.append. Never write history."""
    history = store.history(session, limit=1)
    return retrieve_snapshot(store, history, message, encoder)


def retrieve_snapshot(store, history, message, encoder, *, resolved=None):
    """Use the same snapshot for resolution, retrieval and optimistic append."""
    person, turns = history["person"], history["turns"]
    query = (
        window_query(message, turns, 1, encoder)
        if resolved is None
        else window_query(resolved, [], 0, encoder)
    )
    meta, rows = read_index(store.path.parent, person=person, dense=True)
    if key_for(meta) != "e5" or encoder.version != meta["encoder"]:
        raise ValueError("Chat requires matching E5 embeddings")
    rows = search_scope(rows)
    matrix = unpack(rows)
    hits = dense_search(rows, matrix, encoder, query)
    if resolved is None and query != message:
        raw = dense_search(rows, matrix, encoder, message)
        by_id = {r["id"]: r for r in raw + hits}
        ids = blend([r["id"] for r in hits], [r["id"] for r in raw])
        hits = [by_id[i] for i in ids]
    # Scores from different queries cannot be interpreted as one ranked scale.
    for hit in hits:
        hit.pop("score", None)
    return {
        "expected_turn": turns[-1]["number"] if turns else 0,
        "retrieval_query": query,
        "request": context(person, message, hits),
    }
