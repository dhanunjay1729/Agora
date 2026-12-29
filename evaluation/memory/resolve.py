"""Experimental extractive resolution for search only. No access to evidence or labels."""

import re

REFERENCE = re.compile(
    r"\b(it|its|this|that|these|those|they|them|their|he|him|his|former|latter|first|second)\b",
    re.I,
)
FILLER = set(
    "a an the i we you me us to about in on is are can could would please explain tell "
    "elaborate more say go keep going continue expand again further simpler terms do "
    "give suggest pick another topic something for little unpack bit details".split()
)


def content(text):
    return [w for w in re.findall(r"[a-z]+", REFERENCE.sub(" ", text.lower())) if w not in FILLER]


def resolve(history, reply, message):
    """Return route and query. Preserve the original question, including negation."""
    if not message.strip():
        raise ValueError("Empty question")
    if not history or (not REFERENCE.search(message) and len(content(message)) >= 4):
        return "raw", message
    if re.search(r"\b(another|suggest|pick|new topic)\b", history[-1], re.I):
        history = history[-1:]
    for text in reversed(history[-4:]):
        if not content(text):
            continue
        if re.search(r"\b(and|or|versus)\b", text, re.I) and re.search(
            r"\b(it|that)\b", message, re.I
        ):
            return "clarify", None
        return "user", text + " " + message
    if reply and content(reply):
        return "reply", reply + " " + message
    return "clarify", None
