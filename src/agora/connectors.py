"""Publisher adapters for unapproved experimental documents. No inference calls."""

import json
import re
import subprocess
import unicodedata
from collections import deque
from hashlib import sha256
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET

from agora.crawl import Web, canonical
from agora.discovery import extract

# Starting points are curated. Only descendants are discoveries.
NOBEL = "www.nobelprize.org"
ROOTS = {
    "Richard Feynman": ["https://www.nobelprize.org/prizes/physics/1965/feynman/lecture/"],
    "Steve Jobs": ["https://www.apple.com/newsroom/2011/08/24Letter-from-Steve-Jobs/"],
    "Sam Altman": ["https://blog.samaltman.com/posts.atom"],
    "Warren Buffett": ["https://www.berkshirehathaway.com/letters/letters.html"],
    "Albert Einstein": [
        "https://www.gutenberg.org/ebooks/5001",
        "https://www.nobelprize.org/prizes/physics/1921/einstein/lecture/",
    ],
}


def same_name(label, person):
    """Permit an additional middle initial, never match a surname alone."""
    words = label.casefold().replace(".", "").split()
    target = person.casefold().split()
    return len(target) >= 2 and (
        words == target or (len(words) == 3 and len(words[1]) == 1 and words[::2] == target)
    )


def document(url, person, kind, title, text, parent=None, **extra):
    text = unicodedata.normalize("NFC", text.strip())
    if len(text.split()) < 60 or "�" in text:
        raise ValueError("Short or damaged body")
    return dict(
        url=url,
        person=person,
        title=title,
        attribution=kind,
        text=text,
        words=len(text.split()),
        parent=parent,
        approved=False,
        status="inspect",
        sha256=sha256(" ".join(text.split()).encode()).hexdigest(),
        **extra,
    )


def atom(raw, url, person):
    # Require per-entry bylines. Never infer authorship from the owner of the feed.
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("Unexpected XML declaration")
    try:
        root = ET.fromstring(raw.decode("utf-8"))
    except ET.ParseError as exc:
        raise ValueError("Invalid feed") from exc
    ns = "{http://www.w3.org/2005/Atom}"
    if root.tag != ns + "feed":
        raise ValueError("Expected Atom feed")
    for entry in root.findall(ns + "entry"):
        authors = entry.findall(ns + "author")
        content = entry.find(ns + "content")
        link = entry.find(ns + "link[@rel='alternate']")
        if (
            len(authors) != 1
            or not same_name(authors[0].findtext(ns + "name", ""), person)
            or content is None
            or not content.text
            or link is None
            or not link.get("href")
        ):
            continue
        try:
            child = canonical(urljoin(url, link.get("href")))
            if urlsplit(child).netloc != urlsplit(url).netloc:
                continue
            kind = content.get("type", "text")
            if kind not in ("html", "text"):
                continue
            _, body, _, flags = extract(
                content.text.encode(), "text/plain" if kind == "text" else "text/html"
            )
            if not set(flags) & {"blocked", "possibly_truncated"}:
                yield document(
                    child,
                    person,
                    "atom_byline",
                    entry.findtext(ns + "title", ""),
                    body,
                    url,
                    published=entry.findtext(ns + "published"),
                )
        except ValueError:
            continue


def written(url, person, title, text):
    """Return the publication body only when the publisher's attribution is present."""
    host = urlsplit(url).netloc
    lines = text.splitlines()
    if not lines:
        return None
    if host == "www.berkshirehathaway.com":
        greeting = re.search(r"(?im)^To the (?:stock|share)holders of Berkshire Hathaway.*?:", text)
        sig = re.search(r"(?im)^([^,\n]+),\s*Chairman\s*\n[^\n]{1,40}$", text)
        if greeting and sig and same_name(sig[1], person):
            return "signed_letter", text[greeting.start() : sig.start()], {}
    if host == "www.apple.com" and len(person.split()) >= 2:
        if (
            lines[0] == "APPLE STATEMENT"
            and len(lines) > 4
            and re.fullmatch(r"Letter from (?:Apple CEO )?" + re.escape(person), lines[2], re.I)
            and lines[-1] in (person, person.split()[0])
        ):
            return "signed_letter", "\n".join(lines[3:-1]), {}
    if host == NOBEL and same_name(lines[0], person) and lines[1:2] == ["Nobel Prize lecture"]:
        start = re.search(r"(?m)^Nobel Lecture, [^\n]+\n", text)
        if start and "\nGo to the top of the page" in text:
            return "nobel_lecture", text[start.end() :].split("\nGo to the top of the page")[0], {}
    if host == "www.gutenberg.org":
        author = re.search(r"(?m)^Author: ([^\n(]+)", text[:1800])
        start = text.find("\nPART I\n")
        end = text.find("\nAPPENDIX I\n")
        if (
            author
            and same_name(author[1], person)
            and 0 < start < end
            and "*** START OF THE PROJECT GUTENBERG" in text[:start]
        ):
            translator = re.search(
                r"(?im)^(?:Translator: |Authorised Translation by\n)([^\n]+)", text[:start]
            )
            return (
                "book_main_parts",
                re.sub(r"\[Contents ?\]", "", text[start:end]),
                {
                    "translator": translator[1] if translator else None,
                    "limitations": "Front matter and appendices excluded. Review math, notes.",
                },
            )
    return None


def lecture_pdf(raw, person):
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Expected a PDF")
    try:
        result = subprocess.run(
            ["pdftotext", "-enc", "UTF-8", "-", "-"],
            input=raw,
            capture_output=True,
            timeout=15,
            check=True,
        )
    except subprocess.SubprocessError as exc:
        raise ValueError("PDF extraction failed") from exc
    text = result.stdout.decode()
    first, _, body = text.strip().partition("\n")
    if first.replace(" ", "").casefold() != person.replace(" ", "").casefold():
        raise ValueError("PDF header does not match person")
    return body.strip()


def collect(person, seeds, limit=5, fetch=None, *, expand=None):
    if not 1 <= limit <= 50 or not seeds or not person.strip():
        raise ValueError("Specify an archive seed and a limit of 1–50")
    fetch = fetch or Web()
    pending = deque((canonical(u), None) for u in seeds)
    seen = set()
    pages = []
    evidence = {}
    while pending and len(seen) < limit:
        url, parent = pending.popleft()
        if url in seen:
            continue
        seen.add(url)
        row = dict(url=url, parent=parent, status="review")
        pages.append(row)
        try:
            raw, mime = fetch(url)
            host = urlsplit(url).netloc
            row["raw_sha256"] = sha256(raw).hexdigest()
            if urlsplit(url).path.endswith(".atom") or "application/atom+xml" in mime:
                for item in atom(raw, url, person):
                    evidence.setdefault(item["url"], item)
                row["status"] = "feed"
                continue
            if host == NOBEL and parent and url.endswith(".pdf"):
                evidence[url] = document(
                    url,
                    person,
                    "lecture_pdf",
                    person + " Nobel lecture",
                    lecture_pdf(raw, person),
                    parent,
                    limitations="Check OCR, formulas and page headers",
                )
                row["status"] = "extracted"
                continue
            title, text, links, flags = extract(raw, mime)
            row["title"] = title
            if set(flags) & {"blocked", "possibly_truncated"}:
                raise ValueError("Blocked or incomplete page")
            match = written(url, person, title, text)
            if match:
                kind, body, extra = match
                evidence[url] = document(url, person, kind, title, body, parent, **extra)
                row["status"] = "extracted"
                continue
            if parent:
                continue
            if expand and "html" in mime.lower():
                for child in expand(url, raw, links):
                    if child not in seen:
                        pending.append((child, url))
                        row["status"] = "index"
            for href in links:
                try:
                    child = canonical(urljoin(url, href))
                except ValueError:
                    continue
                parts = urlsplit(child)
                if parts.netloc != host:
                    continue
                if (
                    (
                        host == "www.berkshirehathaway.com"
                        and re.fullmatch(r"/letters/\d{4}\.html", parts.path)
                    )
                    or (
                        host == "www.gutenberg.org"
                        and re.fullmatch(r"/cache/epub/\d+/pg\d+-images\.html", parts.path)
                    )
                    or (
                        host == NOBEL
                        and same_name(text.split("\n")[0], person)
                        and "\nNobel Prize lecture\n" in text
                        and re.fullmatch(r"/uploads/\d{4}/\d{2}/[a-z-]+-lecture\.pdf", parts.path)
                    )
                ):
                    pending.append((child, url))
                    row["status"] = "index"
        except (OSError, ValueError) as exc:
            row.update(status="failed", error=str(exc))
    unique = {}
    for item in evidence.values():
        unique.setdefault(item["sha256"], item)
    return dict(person=person, pages=pages, evidence=list(unique.values()))


def run(args):
    names = {k.casefold(): k for k in ROOTS}
    person = names.get(args.person.casefold(), args.person.strip())
    return json.dumps(
        collect(person, args.seed or ROOTS.get(person), args.limit), ensure_ascii=False, indent=2
    )
