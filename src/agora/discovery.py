"""Plan narrow searches and stage untrusted documents outside the reviewed index."""

import hashlib
import json
import re
import unicodedata
from collections import Counter, deque
from heapq import nsmallest
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from agora.attribution import article_metadata, assess
from agora.catalog import SOURCES
from agora.crawl import MAX_BYTES, Web, canonical

PROFILES = {
    "socrates": ("Plato dialogues full text", "Xenophon Socratic writings full text"),
    "aurelius": ("Meditations full text translation", "letters Fronto correspondence full text"),
    "graham": ("official essay index", "books full text", "interview transcripts"),
    "karpathy": ("official blog articles", "lecture series transcripts", "interview transcripts"),
    "tyson": ("official essay archive", "StarTalk episodes transcripts", "oral history interviews"),
}


def plan(person, topics=()):
    person = " ".join(person.split())
    if not person:
        raise ValueError("Missing person")
    names = {s.person_id: s.personality for s in SOURCES.values()}
    key = next((k for k, v in names.items() if person.lower() in (k, v.lower())), person)
    name = names.get(key, person)
    categories = topics or PROFILES.get(
        key,
        (
            "official author archive essays signed articles -site:x.com",
            "keynote commencement speech full transcript speaker -site:youtube.com",
            "long form podcast interview full transcript speaker labels",
        ),
    )
    return [{"person": name, "category": c, "query": f'"{name}" {c}'} for c in categories]


class Page(HTMLParser):
    """Keep visible block boundaries, favor semantic article/main containers."""

    skip = {
        "style",
        "script",
        "svg",
        "nav",
        "footer",
        "aside",
        "template",
        "iframe",
        "noscript",
        "form",
    }
    blocks = set(
        "p div br li tr td article main section h1 h2 h3 h4 h5 h6 blockquote pre hr".split()
    )

    def __init__(self):
        super().__init__()
        self.hidden = []
        self.active = set()
        self.parts = {k: [] for k in ("title", "body", "main", "article")}
        self.links = []
        self.anchor = None

    def handle_starttag(self, tag, attrs):
        if tag in self.skip:
            self.hidden.append(tag)
        if self.hidden:
            return
        if tag in ("main", "article", "title", "head"):
            self.active.add(tag)
        if tag == "a" and (href := dict(attrs).get("href")):
            self.anchor = href
        if tag in self.blocks:
            self.handle_data("\n")

    def handle_endtag(self, tag):
        if self.hidden:
            if self.hidden[-1] == tag:
                self.hidden.pop()
            return
        if tag in self.blocks:
            self.handle_data("\n")
        if tag == "a":
            self.handle_data(" ")
            self.anchor = None
        self.active.discard(tag)

    def handle_data(self, data):
        if self.hidden:
            return
        if self.anchor and data.strip():
            self.links.append(self.anchor)
            self.anchor = None
        if "title" in self.active:
            self.parts["title"].append(data)
        elif "head" not in self.active:
            for k in ("body", "main", "article"):
                if k == "body" or k in self.active:
                    self.parts[k].append(data)


def extract(raw, mime):
    if not raw or len(raw) > MAX_BYTES or b"\0" in raw:
        raise ValueError("empty, binary or oversized")
    kind = mime.split(";")[0].strip().lower()
    if kind not in {"text/plain", "text/html", "application/xhtml+xml"}:
        raise ValueError("unsupported media type")
    charset = re.search(r'charset=["\x27]?([\w-]+)', mime.lower())
    encoding = charset[1] if charset else "utf-8-sig"
    if encoding not in {"utf-8-sig", "utf-8", "iso-8859-1", "windows-1252", "us-ascii"}:
        raise ValueError("unsupported encoding")
    flags = []
    source = raw.decode(encoding, errors="replace")
    if not charset and "\ufffd" in source and kind == "text/html":
        source = raw.decode("cp1252", errors="replace")
        flags.append("assumed_windows_1252")
    if kind == "text/plain":
        return "", source.strip(), [], []
    page = Page()
    page.feed(source)
    page.close()
    title = " ".join("".join(page.parts["title"]).split())
    text = next(
        (
            "".join(page.parts[k])
            for k in ("article", "main", "body")
            if "".join(page.parts[k]).strip()
        ),
        "",
    )
    text = "\n".join(" ".join(line.split()) for line in text.splitlines() if line.strip())
    if re.search(r"<html\b", source, re.I) and "</html>" not in source.lower():
        flags.append("possibly_truncated")
    if re.search(
        "403 forbidden|verifying connection|just a moment|access denied|404 not found",
        title + " " + text[:120],
        re.I,
    ):
        flags.append("blocked")
    return title, text, page.links, flags


def fingerprint(text):
    """Bottom-k sample of five-word sequences for conservative similarity warnings."""
    words = text.casefold().split()
    hashes = {
        hashlib.blake2b(" ".join(words[i : i + 5]).encode(), digest_size=8).digest()
        for i in range(len(words) - 4)
    }
    return set(nsmallest(256, hashes))


def link_rank(parent, url, person=None):
    """Prefer document paths, leave menus and locale switches until last."""
    path = urlsplit(url).path.lower()
    base = urlsplit(parent).path.lower().rstrip("/")
    if (
        path in ("", "/", "/index.html")
        or re.search(r"/(help|buy|search|browse|login|privacy|contact|about|cart)([./-]|$)", path)
        or (base and path.endswith(base) and path != base)
    ):
        return 2
    if person:
        tokens = re.findall(r"\w+", person.casefold())
        slug = "-".join(tokens)
        if slug and re.search(r"(?:^|[-/])" + re.escape(slug) + r"(?:[-./]|$)", path):
            return -2 if "transcript" in path else -1
        if re.search(r"/(saml_login|terms|markets|events?|tedx|login)(?:/|$)", path):
            return 2
    if (base and path.startswith(base + "/")) or re.search(
        r"(/(letters?|books?|essays?|articles?|chapters?)/|meditations[.]\d|/\d+/?$)", path
    ):
        return 0
    return 1


class Frontier:
    """Seeds first. Within a depth, share document slots between parent pages."""

    def __init__(self, seeds, person=None):
        self.person = person
        self.seeds = deque(seeds)
        self.pending = {}
        self.visits = Counter()

    def __bool__(self):
        return bool(self.seeds or self.pending)

    def add(self, parent, level, children, limit):
        # Bound memory per parent, but rank ALL links before applying the cap.
        for child in nsmallest(limit, children, key=lambda c: link_rank(parent, c, self.person)):
            self.pending.setdefault(child, (level, link_rank(parent, child, self.person), parent))

    def pop(self):
        if self.seeds:
            return self.seeds.popleft(), 0, None

        def priority(url):
            level, rank, parent = self.pending[url]
            return level, rank == 2, self.visits[parent], rank

        url = min(self.pending, key=priority)
        level, _, parent = self.pending.pop(url)
        self.visits[parent] += 1
        return url, level, parent


def stage(seeds, fetch, limit=10, depth=1, *, person=None):
    if not 1 <= limit <= 50 or depth not in (0, 1, 2):
        raise ValueError("Use 1–50 pages and depth 0–2")
    known = {canonical(s.url) for s in SOURCES.values()}
    seen = set()
    digests = {}
    samples = {}
    queue = Frontier(seeds, person)
    rows = []
    while queue and len(rows) < limit:
        url, level, parent = queue.pop()
        row = {"url": url, "parent": parent, "depth": level}
        try:
            url = canonical(url)
            if url in seen:
                continue
            seen.add(url)
            row.update(url=url, registered=url in known)
            raw, mime = fetch(url)
            title, text, links, flags = extract(raw, mime)
            if re.match(r"Letter [IVXLCDM]+:", title) or re.search(
                r"(?m)^Letter [IVXLCDM]+: .+ to .+", text
            ):
                # Only the archive adapter can corroborate a page with its index.
                flags.append("verify_correspondents")
            if b"application/ld+json" in raw and "html" in mime.lower():
                row.update(article_metadata(raw,text))
            norm = " ".join(unicodedata.normalize("NFC", text).split())
            words = len(norm.split())
            if words < 100:
                flags.append("short_or_index")
            if "\ufffd" in text:
                flags.append("encoding_loss")
            labels = Counter(
                re.findall(r"(?m)^([A-Z][a-zA-Z'-]+(?: [A-Z][a-zA-Z'-]+){0,2}) *: *", text)
            )
            short_names = Counter(re.findall(r"(?m)^([A-Z][a-z]{1,5})\. ", text))
            if (
                sum(n >= 2 for n in labels.values()) >= 2
                and sum(labels.values()) > words / 50
                or sum(n >= 3 for n in short_names.values()) >= 2
            ):
                flags.append("check_speakers")
            if re.search(r"(?im)^transcript\s*$", text) and "check_speakers" not in flags:
                flags.append("check_speakers")
            if (len(links) >= 10 and words < len(links) * 60) or text.count("→") >= 5:
                flags.append("link_index")
            if re.search("catalog record|if you are not immediately redirected", text[:250], re.I):
                flags.append("catalog_or_redirect")
            digest = hashlib.sha256(norm.encode()).hexdigest()
            row.update(
                title=title,
                text=text,
                words=words,
                flags=flags,
                sha256=digest,
                raw_sha256=hashlib.sha256(raw).hexdigest(),
                mime=mime,
            )
            if words < 10 or "blocked" in flags:
                row["status"] = "unusable"
            elif digest in digests:
                row.update(status="duplicate", duplicate_of=digests[digest])
            else:
                if 100 <= words <= 150000:
                    sample = fingerprint(norm)
                    for other, previous in samples.items():
                        if len(sample) >= 60 and len(sample & previous) >= 0.85 * len(
                            sample | previous
                        ):
                            flags.append("similar_text")
                            row["similar_to"] = other
                            break
                    samples[url] = sample
                digests[digest] = url
                row["status"] = "inspect" if flags else "candidate"
            if level < depth and row["status"] not in ("duplicate", "unusable"):
                children = {}
                for href in links:
                    try:
                        child = canonical(urljoin(url, href))
                    except ValueError:
                        continue
                    if person and url.rstrip("/") == "https://lexfridman.com/ai":
                        # A guest directory contains thousands of unrelated episodes.
                        if link_rank(url,child,person) != -2:
                            continue
                    if urlsplit(child).netloc == urlsplit(url).netloc and child not in seen:
                        children[child] = None
                queue.add(url, level + 1, children, limit)
        except (OSError, ValueError) as exc:
            row.update(status="failed", error=str(exc))
        rows.append(row)
    return rows


def replay(folder):
    """The pilot numbered snapshots by sorted response filename, then URL order."""
    rows = []
    index = 0
    for key in ("aurelius", "graham", "karpathy", "socrates", "tyson"):
        data = json.loads((folder / f"{key}.json").read_text())
        content = data["response"]["choices"][0]["message"]["content"]
        seeds = content.splitlines()[1:]
        files = {}
        for url in seeds:
            files[canonical(url)] = folder / f"{index}.html"
            index += 1

        def cached(url, files=files):
            return files[url].read_bytes(), "text/html"

        rows.extend(dict(row, person=key) for row in stage(seeds, cached, 50, 0))
    return rows


def run(args):
    if args.replay:
        return replay(args.replay)
    if not args.person:
        raise ValueError("Specify --person")
    queries = plan(args.person, args.topic)
    person = queries[0]["person"]
    if args.from_pages:
        saved = json.loads(args.from_pages.read_text())
        return assess(saved["pages"] if isinstance(saved, dict) else saved, person)
    results = []
    seeds = list(args.seed or [])
    if args.parallel:
        from agora.parallel import search

        if len(queries) > 3 or args.limit > 50:
            raise ValueError("Maximum three search topics and 50 pages per run")
        for query in queries:
            results.append(search(query))
        # Interleave categories so a small budget still reaches each one.
        for i in range(5):
            seeds.extend(r["urls"][i] for r in results if len(r["urls"]) > i)
    if args.podcast_archive:
        seeds.insert(0, "https://lexfridman.com/ai")
    if not seeds and not args.parallel:
        return queries
    pages = stage(seeds, Web(), args.limit, args.depth, person=person)
    return dict(searches=results, **assess(pages, person))
