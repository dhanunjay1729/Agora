"""Stage the English Haines correspondence without publishing any of it."""

import hashlib
import json
import re
from collections import Counter
from html.parser import HTMLParser

from agora.crawl import Web

ROOT = "https://readaurelius.org/fronto"
MARCUS = "Marcus Aurelius"
FRONTO = "Marcus Cornelius Fronto"


def evidence_role(subject, author, recipient):
    if not author or not recipient or author == recipient:
        return "uncertain"
    if author == subject:
        return "direct"
    if recipient == subject:
        return "contextual"
    return "other"


def clean(parts):
    return " ".join("".join(parts).split())


class Archive(HTMLParser):
    """Bind each index label to its own href, never to a list position."""

    def __init__(self):
        super().__init__()
        self.entries = {}
        self.number = None
        self.label = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            match = re.fullmatch(r"/fronto/([1-9]\d{0,2})", dict(attrs).get("href") or "")
            if match:
                self.number = int(match[1])
                self.label = []
        elif tag == "p" and self.number:
            match = re.fullmatch(r"Letter ([IVXLCDM]+) (.+)", " ".join(self.label))
            if not match or self.number in self.entries:
                raise ValueError("Ambiguous archive row")
            author, _, recipient = match[2].partition(" → ")
            self.entries[self.number] = (match[1], author, recipient)
            self.number = None

    def handle_data(self, data):
        if self.number and data.strip():
            self.label.append(data.strip())

    def handle_endtag(self, tag):
        if tag == "a":
            self.number = None


class Letter(HTMLParser):
    """Collect every passage section, excluding note markers, apparatus and controls."""

    def __init__(self):
        super().__init__()
        self.heading = []
        self.body = []
        self.depth = 0
        self.in_heading = False
        self.note = False
        self.sections = 0

    def handle_starttag(self, tag, attrs):
        if tag == "h1":
            self.in_heading = True
        if tag == "div":
            if self.depth:
                self.depth += 1
            elif "passage-body" in dict(attrs).get("class", "").split():
                self.depth = 1
                self.sections += 1
                self.body.append("\n")
        if tag == "sup":
            self.note = True
        if self.depth and tag in ("p", "br"):
            self.body.append("\n")

    def handle_endtag(self, tag):
        if tag == "div" and self.depth:
            self.depth -= 1
        if tag == "h1":
            self.in_heading = False
        if tag == "sup":
            self.note = False

    def handle_data(self, data):
        if self.in_heading:
            self.heading.append(data)
        if self.depth and not self.note:
            self.body.append(data)


def classify(raw, entry):
    roman, author, recipient = entry
    page = Letter()
    html = raw.decode("utf-8")
    page.feed(html)
    page.close()
    heading = clean(page.heading)
    text = "\n".join(
        " ".join(line.split()) for line in "".join(page.body).splitlines() if line.strip()
    )
    if not text or page.depth or "</html>" not in html.lower():
        raise ValueError("Missing or incomplete letter body")
    flags = []
    if not recipient:
        flags.append("missing_recipient")
    if heading != f"Letter {roman}: {author} to {recipient}":
        flags.append("heading_mismatch")
    # A salutation can contradict a label. Never use one to infer a missing author.
    opening = text[:150].lower()
    if author == MARCUS and re.match(r"(fronto to |to my lord\b|hail, my lord\b)", opening):
        flags.append("salutation_conflict")
    if author == FRONTO and re.match(r"(to my master\b|hail, my master\b)", opening):
        flags.append("salutation_conflict")
    role = "uncertain" if flags else evidence_role(MARCUS, author, recipient)
    if len(text.split()) < 30:
        flags.append("short_fragment")
    if re.search(r"\.(?:\s*\.){2,}|…", text):
        flags.append("possible_gap")
    return dict(
        heading=heading,
        role=role,
        flags=flags,
        text=text,
        words=len(text.split()),
        sections=page.sections,
        raw_sha256=hashlib.sha256(raw).hexdigest(),
        sha256=hashlib.sha256(" ".join(text.split()).encode()).hexdigest(),
    )


def process(folder, download=False):
    """Resume a bounded, sequential crawl or reprocess the local snapshot offline."""
    folder.mkdir(parents=True, exist_ok=True)
    web = Web()

    def cached(key, url):
        path = folder / f"{key}.html"
        if download and not path.exists():
            data, mime = web(url)
            if not mime.lower().startswith("text/html"):
                raise ValueError("Expected HTML")
            temp = path.with_suffix(".part")
            temp.write_bytes(data)
            temp.replace(path)
        return path.read_bytes()

    index = cached("index", ROOT)
    archive = Archive()
    archive.feed(index.decode("utf-8"))
    archive.close()
    if (
        set(archive.entries) != set(range(1, 214))
        or len({e[0] for e in archive.entries.values()}) != 213
    ):
        raise ValueError("Expected the reviewed 213-entry index; inspect changes")
    rows = []
    seen = {}
    for number, entry in sorted(archive.entries.items()):
        url = f"{ROOT}/{number}"
        row = dict(
            number=number,
            url=url,
            letter=entry[0],
            author=entry[1],
            recipient=entry[2],
            approved=False,
        )
        try:
            row.update(classify(cached(number, url), entry))
            digest = row["sha256"]
            if digest in seen:
                row["duplicate_of"] = seen[digest]
                row["flags"].append("duplicate")
            seen.setdefault(digest, number)
        except (ValueError, OSError) as exc:
            if str(exc) in {"HTTP 429", "HTTP 403", "robots.txt denied"}:
                raise
            row.update(role="failed", error=str(exc), flags=["failed"])
        rows.append(row)
    result = dict(
        index_sha256=hashlib.sha256(index).hexdigest(),
        source=ROOT,
        roles=Counter(r["role"] for r in rows),
        flags=Counter(f for r in rows for f in r["flags"]),
        words=sum(r.get("words", 0) for r in rows),
    )
    temp = folder / "letters.json.part"
    temp.write_text(json.dumps(dict(result, letters=rows), ensure_ascii=False, indent=2))
    temp.replace(folder / "letters.json")
    return result
