"""Source-local speaker turns for the conversation index."""

import re
from dataclasses import astuple

from agora.catalog import DIALOGUES, SOURCES
from agora.ingest import extract_paragraphs
from agora.media import Media, Turn, signature, transcript

BOOKS = {e.slug: e for e in DIALOGUES if e.slug in {"crito", "euthyphro", "meno", "gorgias"}}
# Pin host text and boundaries too. The original media digest covers guest text only.
TRANSCRIPTS = {
    "interview-zhan": "0c8f61a5f80a804744a2edfe4eb34725d845c2bb1cee8c66cce3d9313358e97e",
    "podcast-dwarkesh": "79640b7058bf9504b17a4f5ed90e9c4dbc23434e9fea388c4fd40de6070b0a61",
    "podcast-no-priors": "1b48dded11197cf7507781514f35fb4039ea4e6e0796b9d86c2bf5dcc59b8466",
}


def dialogue(raw, edition):
    for line in extract_paragraphs(raw, edition):
        match = re.match(r"^([A-Z]+):\s*(.*)", line)
        if match:
            # A printed interjection can end an otherwise single-speaker paragraph.
            aside = re.search(r"\s+\(([A-Z]+): ([^()]+)\)$", match[2])
            body = match[2][: aside.start()] if aside else match[2]
            yield Turn(match[1].title(), None, body.strip())
            if aside:
                yield Turn(aside[1].title(), None, aside[2])
        else:
            yield Turn("", None, line)


def parse(slug, raw):
    source = SOURCES[slug]
    if slug in BOOKS:
        events = dialogue(raw, BOOKS[slug])
    elif isinstance(source.extract, Media) and source.extract.format in {"dw", "zhan", "no"}:
        source.extract.segments(raw)
        events = transcript(raw.decode("utf-8-sig").replace("\r\n", "\n"), source.extract.format)
    else:
        return []
    turns = []
    for event in events:
        if event.speaker:
            turns.append(event)
        elif turns:
            last = turns[-1]
            turns[-1] = Turn(last.speaker, last.start, (last.text + " " + event.text).strip())
    if any(not t.text for t in turns):
        raise ValueError(f"Empty turn in {slug}")
    if slug in TRANSCRIPTS and signature([astuple(t) for t in turns]) != TRANSCRIPTS[slug]:
        raise ValueError(f"Review changed speaker turns for {slug}")
    return turns


def prompt(encoder, parent, answer=None):
    """Preserve the complete evidence. Use the end of a long preceding turn."""
    tail = parent.split()
    suffix = "" if answer is None else " Answer: " + answer

    def candidate(n):
        return "Context: " + " ".join(tail[len(tail) - n :]) + suffix

    if encoder.count(candidate(len(tail))) <= encoder.limit:
        return candidate(len(tail))
    lo, hi = 0, len(tail)
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if encoder.count(candidate(mid)) <= encoder.limit:
            lo = mid
        else:
            hi = mid
    if lo:
        return candidate(lo)
    if answer is None:
        raise ValueError("Context exceeds encoder token budget")
    return answer
