"""Reviewed sources. A personality groups evidence, it does not assert who spoke."""

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from html.parser import HTMLParser

from agora.ingest import APOLOGY, extract_paragraphs

RECIPE_TITLE = "A Recipe for Training Neural Networks"
RECIPE_URL = "https://karpathy.github.io/2019/04/25/recipe/"
RECIPE_DIGEST = "0f33064d08a2310930e269eab45fcba70ce1a868e6e8290e2505a7cb5e456bd5"


class ArticleBlocks(HTMLParser):
    """Preserve inline text and list items in this reviewed article's markup."""

    def __init__(self):
        super().__init__()
        self.blocks = []
        self.parts = []

    def flush(self):
        text = " ".join("".join(self.parts).split())
        if text:
            self.blocks.append(text)
        self.parts.clear()

    def handle_data(self, data):
        self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in {"li", "p", "pre", "h2", "h4"}:
            self.flush()


def recipe_paragraphs(raw: bytes) -> list[str]:
    html = raw.decode("utf-8-sig").replace("\r\n", "\n")
    header, marker, rest = html.partition('<article class="post-content">')
    body, end, _ = rest.partition("</article>")
    if (
        not marker
        or not end
        or html.count("<article") != 1
        or f"<h1>{RECIPE_TITLE}</h1>" not in header
        or "Apr 25, 2019" not in header
        or "karpathy.github.io/2019/04/25/recipe/" not in header
        or sha256(body.encode()).hexdigest() != RECIPE_DIGEST
    ):
        raise ValueError("Unexpected Karpathy article or changed body. Review the edition.")
    parser = ArticleBlocks()
    parser.feed(body)
    parser.close()
    parser.flush()
    return parser.blocks


@dataclass(frozen=True)
class Source:
    person_id: str
    personality: str
    kind: str
    title: str
    author: str
    url: str
    extract: Callable[[bytes], list[str]]
    translator: str | None = None
    published: str | None = None


SOURCES = {
    "apology": Source(
        "socrates",
        APOLOGY.personality,
        "book",
        APOLOGY.title,
        APOLOGY.author,
        APOLOGY.url,
        extract_paragraphs,
        translator=APOLOGY.translator,
    ),
    "recipe": Source(
        "karpathy",
        "Andrej Karpathy",
        "article",
        RECIPE_TITLE,
        "Andrej Karpathy",
        RECIPE_URL,
        recipe_paragraphs,
        published="2019-04-25",
    ),
}
