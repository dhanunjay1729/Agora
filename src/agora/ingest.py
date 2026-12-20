"""Download and validate a reviewed edition, then make traceable word chunks."""

import re
from dataclasses import dataclass
from urllib.request import Request, urlopen

MAX_DOWNLOAD_BYTES = 2_000_000
LEGACY_VERSION = "apology-word-windows-v1"
PIPELINE_VERSION = "multi-source-v2"


@dataclass(frozen=True)
class Edition:
    slug: str
    personality: str
    title: str
    author: str
    translator: str
    number: int
    start: str
    end: str
    body_sha256: str | None = None

    @property
    def url(self) -> str:
        return f"https://www.gutenberg.org/cache/epub/{self.number}/pg{self.number}.txt"


APOLOGY = Edition(
    slug="apology",
    personality="Socrates",
    title="Apology",
    author="Plato",
    translator="Benjamin Jowett",
    number=1656,
    start="How you, O Athenians, have been affected",
    end="Which is better God only knows.",
)


@dataclass(frozen=True)
class Chunk:
    paragraph: int
    word_start: int
    word_end: int
    text: str


def download(edition) -> bytes:
    request = Request(edition.url, headers={"User-Agent": "Agora/0.1 (local research index)"})
    with urlopen(request, timeout=30) as response:
        raw = response.read(MAX_DOWNLOAD_BYTES + 1)
    if len(raw) > MAX_DOWNLOAD_BYTES:
        raise ValueError("Source exceeds the 2 MB download limit")
    return raw


def extract_paragraphs(raw: bytes, edition: Edition = APOLOGY) -> list[str]:
    """Exclude the translator's introduction and Gutenberg's license from search."""
    text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    header, marker, body = text.partition("*** START OF THE PROJECT GUTENBERG")
    expected = (
        f"Title: {edition.title}",
        f"Author: {edition.author}",
        f"Translator: {edition.translator}",
    )
    if (
        not marker
        or any(line not in header.splitlines() for line in expected)
        or not re.search(rf"\[ebook #{edition.number}\]", header, flags=re.IGNORECASE)
    ):
        raise ValueError("Unexpected source edition or missing attribution")
    body, marker, _ = body.partition("*** END OF THE PROJECT GUTENBERG")
    if not marker or body.count(edition.start) != 1 or body.count(edition.end) != 1:
        raise ValueError("Missing or ambiguous work boundaries")
    start, end = body.index(edition.start), body.index(edition.end) + len(edition.end)
    if end <= start:
        raise ValueError("Work boundaries are reversed")
    content = body[start:end]
    # Edition-specific sanity check; not a substitute for completeness verification.
    if edition.body_sha256:
        from hashlib import sha256

        if sha256(content.encode()).hexdigest() != edition.body_sha256:
            raise ValueError(f"Changed dialogue text for {edition.title}. Review the edition.")
    elif len(content) < 30_000:
        raise ValueError("Source appears incomplete")
    return [" ".join(p.split()) for p in re.split(r"\n\s*\n", content) if p.strip()]


def make_chunks(
    paragraphs: list[str], max_words: int = 180, overlap: int = 30, *, encoder=None
) -> list[Chunk]:
    """Keep paragraph boundaries; long paragraphs use bounded overlapping windows."""
    if max_words <= 0 or not 0 <= overlap < max_words:
        raise ValueError("Require max_words > 0 and 0 <= overlap < max_words")
    chunks = []
    for paragraph, text in enumerate(paragraphs, 1):
        words = text.split()
        start = 0
        while start < len(words):
            end = min(start + max_words, len(words))
            if encoder:
                # Respect the shared window budget and the model input limit.
                while end > start and not encoder.fits(" ".join(words[start:end])):
                    end -= 1
                if end == start:
                    raise ValueError("A single word exceeds the model token budget")
            chunks.append(Chunk(paragraph, start, end, " ".join(words[start:end])))
            if end == len(words):
                break
            start = max(start + 1, end - overlap)
    return chunks
