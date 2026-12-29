"""Separate speaker-labelled excerpts from the much wider set of discovery leads."""

import json
import re
import unicodedata
from hashlib import sha256
from html.parser import HTMLParser

# A transcript can have both standalone labels and "NAME: answer" paragraphs.
CLOCK = re.compile(r"\(?\d{1,2}:\d{2}(?::\d{2})?\)?")
LABEL = re.compile(r"([\w.'’ -]{1,55}):\s+(.+)")
NAME = re.compile(r"(?:[A-Z][\w.'’-]* ){1,3}[A-Z][\w.'’-]*")


class ArticleData(HTMLParser):
    """Read article metadata, never execute scripts or follow author URLs."""

    def __init__(self):
        super().__init__()
        self.ld = False
        self.articles = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.ld = dict(attrs).get("type") == "application/ld+json"

    def handle_endtag(self, tag):
        if tag == "script":
            self.ld = False

    def handle_data(self, data):
        if not self.ld:
            return
        try:
            root = json.loads(data)
        except (ValueError, RecursionError):
            return
        nodes = root.get("@graph", [root]) if isinstance(root, dict) else root
        if not isinstance(nodes, list):
            return
        for item in nodes:
            if not isinstance(item, dict) or item.get("@type") not in (
                "Article",
                "NewsArticle",
                "BlogPosting",
            ):
                continue
            author = item.get("author")
            if isinstance(author, list) and len(author) == 1:
                author = author[0]
            if isinstance(author, dict) and author.get("@type") == "Person":
                author = author.get("name")
            if isinstance(author, str):
                self.articles.append((author, item.get("articleBody")))


def article_metadata(raw, text):
    parser = ArticleData()
    parser.feed(raw.decode("utf-8", errors="replace"))
    parser.close()
    if len(parser.articles) != 1:
        return {}
    author, body = parser.articles[0]
    result = {"byline": author}
    if isinstance(body, str):
        body = " ".join(body.split())
        if len(body.split()) >= 100 and body in " ".join(text.split()):
            result["visible_article"] = body
    return result


def excerpts(text, person):
    """Only consume the first explicitly bounded paragraph, never guess a continuation."""
    lines = text.splitlines()
    name = person.casefold()
    if len(name.split()) < 2:
        return []
    surname = name.split()[-1]
    # Permit a short label only after a full speaker credit and without a namesake.
    labels = {m[1].casefold() for s in lines if (m := LABEL.fullmatch(s))}
    ambiguous = any(x.endswith(" " + surname) and x != name for x in labels)
    full_seen = False
    found = []
    for i, line in enumerate(lines):
        match = LABEL.fullmatch(line)
        if match:
            who = match[1].casefold()
            if who == name:
                full_seen = True
            elif who != surname or not full_seen or ambiguous or match[1] != match[1].upper():
                continue
            paragraph = match[2]
            start = i
        elif line.casefold() == name:
            start = i + 1
            if start < len(lines) and CLOCK.fullmatch(lines[start]):
                start += 1
            if start >= len(lines):
                continue
            paragraph = lines[start]
            if (not paragraph.endswith(".") and NAME.fullmatch(paragraph)) or paragraph in {
                "Moderator",
                "Host",
                "Interviewer",
            }:
                continue
        else:
            continue
        if not paragraph.strip() or CLOCK.fullmatch(paragraph) or LABEL.fullmatch(paragraph):
            continue
        found.append((i + 1, start + 1, paragraph))
    # Single name mentions and pull quotes are common in articles about someone.
    return found if len(found) >= 2 else []


def assess(rows, person):
    """Preserve raw pages for audit. Only labelled excerpts enter the export."""
    evidence = []
    pages = []
    for original in rows:
        row = dict(original, person=person, approved=False)
        pages.append(row)
        if row["status"] not in ("candidate", "inspect"):
            row["attribution"] = "unavailable"
            continue
        text = row["text"]
        # Episode lists also repeat guest names. Require evidence of transcript format.
        title = row.get("title") or ""
        transcript = (
            re.search(r"\btranscript\b", title, re.I)
            or len(re.findall(r"(?im)^transcript$", text)) == 1
            or len(re.findall(r"(?m)^\(\d+:\d+:\d+\)$", text)) >= 3
        )
        hits = excerpts(text, person) if transcript else []
        row["quality_status"] = row["status"]
        row["status"] = "inspect"
        if hits:
            row["attribution"] = "speaker_labels"
            row["excerpts"] = len(hits)
            selected = "\n".join(hit[2] for hit in hits)
            normalized = " ".join(unicodedata.normalize("NFC", selected).split())
            evidence.append(
                dict(
                    row,
                    text=selected,
                    words=len(selected.split()),
                    parent_sha256=row["sha256"],
                    sha256=sha256(normalized.encode()).hexdigest(),
                    speaker_label=person,
                    label_lines=[h[0] for h in hits],
                    text_lines=[h[1] for h in hits],
                )
            )
        elif (
            not transcript
            and row.get("byline", "").casefold() == person.casefold()
            and row.get("visible_article")
            and row["visible_article"] in " ".join(text.split())
            and "check_speakers" not in row.get("flags", [])
        ):
            row["attribution"] = "signed_article"
            selected = row["visible_article"]
            evidence.append(
                dict(
                    row,
                    text=selected,
                    words=len(selected.split()),
                    parent_sha256=row["sha256"],
                    sha256=sha256(unicodedata.normalize("NFC", selected).encode()).hexdigest(),
                )
            )
        elif row.get("byline", "").casefold() == person.casefold() or re.search(
            r"(?im)^by\s+" + re.escape(person) + r"\s*$", text[:800]
        ):
            row["attribution"] = "byline_review"
        elif person.casefold() in (title + " " + text).casefold():
            row["attribution"] = "mention_only"
        else:
            row["attribution"] = "no_match"
    return {"pages": pages, "evidence": evidence}
