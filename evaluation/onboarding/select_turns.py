"""Reproduce the assisted pilot from saved discovery JSON. No network or approval."""

import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

# Manual source selection and speaker aliases, not automatic identity verification.
SOURCES = {
    "cheekypint.transistor.fm/21/transcript": ("Elon Musk",),
    "elonmuskarchive.org/video/g20-innovation-ministerial-2026": ("Elon Musk",),
    (
        "www.cnbc.com/2014/06/18/first-on-cnbc-cnbc-transcript-spacex-ceo-"
        "elon-musk-speaks-with-cnbcs-closing-bell.html"
    ): (
        "ELON MUSK:",
        "MUSK:",
    ),
}


def first_paragraphs(text, labels):
    lines = text.splitlines()
    for i, line in enumerate(lines):
        for label in labels:
            if label.endswith(":") and line.startswith(label):
                content = line[len(label) :].strip()
            elif line == label and i + 1 < len(lines):
                content = lines[i + 1].strip()
            else:
                continue
            if content and not re.search(
                r"^(Moderator|Dwarkesh Patel|John Collison|Elon Musk)$", content
            ):
                yield i + 1, content


def select(rows):
    output = []
    for row in rows:
        labels = SOURCES.get(row["url"].removeprefix("https://"))
        if not labels:
            continue
        turns = list(first_paragraphs(row["text"], labels))
        if not turns:
            raise ValueError("Expected labeled speech")
        text = "\n".join(p for _, p in turns)
        norm = " ".join(unicodedata.normalize("NFC", text).split())
        output.append(
            dict(
                row,
                person="Elon Musk",
                speaker_label="Elon Musk",
                text=text,
                words=len(text.split()),
                parent_sha256=row["sha256"],
                label_lines=[n for n, _ in turns],
                sha256=hashlib.sha256(norm.encode()).hexdigest(),
                extraction="first paragraph after explicit label only",
                approved=False,
            )
        )
    if len(output) != len(SOURCES):
        raise ValueError("Missing pilot sources")
    return output


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    docs = select(json.loads((folder / "pages.json").read_text()))
    (folder / "selected.json").write_text(json.dumps(docs, ensure_ascii=False, indent=2))
    for doc in docs:
        print(doc["url"], len(doc["label_lines"]), doc["words"])
