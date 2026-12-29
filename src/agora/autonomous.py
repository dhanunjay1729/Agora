"""Name-only discovery with one metered search and a shared page budget."""

from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from agora.attribution import assess
from agora.connectors import collect
from agora.crawl import Web, canonical
from agora.discovery import link_rank, plan, stage

TOPIC = (
    "primary sources full text speeches interviews transcripts "
    "speaker labels or original essays author archive"
)


def query_for(person):
    if not 1 < len(person.split()) <= 8 or len(person) > 100:
        raise ValueError("Supply a full name")
    return plan(person, [TOPIC])[0]


class Feeds(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and a.get("type") == "application/atom+xml" and a.get("href"):
            self.links.append(a["href"])


def discover(result, limit=8, fetch=None):
    if not 1 <= limit <= 50:
        raise ValueError("Use 1–50 pages")
    person = result["person"]
    roots = list(dict.fromkeys(canonical(u) for u in result["urls"]))
    if not roots:
        return dict(searches=[result], pages=[], evidence=[], baseline=0)
    fetch = fetch or Web()
    cache = {}

    def read(url):
        if url not in cache:
            try:
                cache[url] = fetch(url)
            except (OSError, ValueError) as exc:
                cache[url] = str(exc)
        value = cache[url]
        if isinstance(value, str):
            raise ValueError(value)
        return value

    roots.sort(key=lambda u: link_rank("", u, person))

    def expand(url, raw, links):
        feeds = Feeds()
        feeds.feed(raw.decode(errors="replace"))
        children = {}
        for href in feeds.links + links:
            try:
                child = canonical(urljoin(url, href))
            except ValueError:
                continue
            rank = link_rank(url, child, person)
            if urlsplit(child).path.endswith(".pdf"):
                continue
            if urlsplit(child).netloc == urlsplit(url).netloc:
                if href in feeds.links:
                    children[child] = -3
                elif rank <= 0:
                    children.setdefault(child, rank)
        return sorted(children, key=children.get)[:limit]

    batch = collect(person, roots, limit, read, expand=expand)
    pages = batch["pages"]
    baseline = assess(stage(roots, read, limit, 0, person=person), person)
    rows = assess(stage([p["url"] for p in pages], read, limit, 0, person=person), person)
    by_url = {p["url"]: p for p in pages}
    docs = {d["sha256"]: d for d in batch["evidence"]}
    for row in rows["pages"]:
        page = by_url[row["url"]]
        if page["status"] in ("review", "index"):
            page["attribution"] = row["attribution"]
    for doc in rows["evidence"]:
        page = by_url[doc["url"]]
        if page["status"] in ("review", "index") and "possibly_truncated" not in doc["flags"]:
            doc["parent"] = page["parent"]
            docs.setdefault(doc["sha256"], doc)
    return dict(
        searches=[result],
        pages=pages,
        evidence=list(docs.values()),
        baseline=len(baseline["evidence"]),
    )


def run(args):
    from agora.parallel import search

    if not 1 <= args.limit <= 50:
        raise ValueError("Use 1–50 pages")
    return discover(search(query_for(args.person)), args.limit)
