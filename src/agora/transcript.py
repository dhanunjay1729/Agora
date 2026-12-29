"""References to prior assistant statements, separate from factual evidence."""


def reply_source(person, offset, index, text):
    ref = f"H{offset}C{index}"
    return dict(
        id=ref,
        source_id=ref,
        person_id=person,
        text=text,
        title=f"Assistant reply {offset} turn(s) earlier, claim {index}",
        author="Agora",
        speaker=None,
        attribution="transcript",
    )


def replies(request):
    result = {}
    history = request.get("conversation", {}).get("history", [])
    for offset, turn in enumerate(reversed(history), 1):
        if turn.get("status") not in ("answered", "partial"):
            continue
        for index, claim in enumerate(turn["assistant"], 1):
            source = reply_source(request["person"], offset, index, claim["text"])
            result[source["id"]] = source
    return result


INSTRUCTIONS = """
Only when asked what you previously said, answer that part separately as an
interpretation with a single history citation. Start with 'Earlier I said' or
'No, I said' and faithfully paraphrase that assistant claim. Do not endorse it
as true or add a new conclusion. H1C1 means the most recent assistant turn's
first claim, H2C1 the preceding turn's first claim, counting backwards.
History cannot establish any fact about the world or a person's views. Use
current passage citations for all other claims. Never mix the two in one claim.
Available history references: """
