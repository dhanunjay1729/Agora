"""Parse reviewed, public transcripts and attributed X excerpts."""

import html
import json
import re
from dataclasses import dataclass
from hashlib import sha256

NAME = "Andrej Karpathy"
Segment = tuple[int | None, str]


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def seconds(clock):
    h, m, s = map(int, clock.split(":"))
    return 3600 * h + 60 * m + s


def lecture(text):
    """Whisper TSV cues are in milliseconds. Group consecutive cues for context."""
    header, *lines = text.splitlines()
    if header != "start\tend\ttext":
        raise ValueError("Expected timestamped lecture")
    blocks = []
    pending = []
    count = 0
    first = 0
    last = -1
    for line in lines:
        start, end, body = line.split("\t", 2)
        start, end = int(start), int(end)
        if start < last or start < 0 or end < start:
            raise ValueError("Invalid cue times")
        last = start
        words = body.split()
        if not words:
            continue
        if pending and count + len(words) > 125:
            blocks.append((first, " ".join(pending)))
            pending = []
            count = 0
        if not pending:
            first = start // 1000
        pending.extend(words)
        count += len(words)
    if pending:
        blocks.append((first, " ".join(pending)))
    return blocks


@dataclass(frozen=True)
class Turn:
    speaker: str
    start: int | None
    text: str


def transcript(text, fmt):
    """Emit a boundary for each speaker label, then continuation paragraphs."""
    parts = text.split("\n\n") if fmt == "no" else re.findall(r"<p\b[^>]*>(.*?)</p>", text, re.S)
    for part in parts:
        if "<h2" in part:
            continue
        line = " ".join(part.split()) if fmt == "no" else plain(part)
        if line == "LATEST POSTS:":
            break
        if fmt == "no":
            match = re.match(r"^\*\*([^*]+):\*\*\s*(.*)", line)
            if match:
                yield Turn(match[1], None, match[2])
                continue
        elif fmt == "dw":
            match = re.fullmatch(r"(Andrej Karpathy|Dwarkesh Patel)(?: (\d\d:\d\d:\d\d))?", line)
            if match:
                yield Turn(match[1], seconds(match[2]) if match[2] else None, "")
                continue
        elif fmt == "zhan":
            match = re.match(r"^([A-Z ]+) \((\d\d:\d\d:\d\d) .*?\):\s*(.*)", line)
            if match:
                yield Turn(match[1].title(), seconds(match[2]), match[3])
                continue
        if line:
            yield Turn("", None, line)


def conversation(text, format):
    """The ordinary corpus still exposes only guest paragraphs."""
    if format == "yc":
        active = False
        blocks = []
        for part in re.findall(r"<p\b[^>]*>(.*?)</p>", text, re.S):
            if "<h2" in part:
                continue
            line = plain(part)
            if line == "LATEST POSTS:":
                break
            if line.startswith("ANDREJ KARPATHY:"):
                active = True
                line = line.removeprefix("ANDREJ KARPATHY:").strip()
            if active and line:
                blocks.append((None, line))
        return blocks
    speaker = None
    start = None
    blocks = []
    for event in transcript(text, format):
        if event.speaker:
            speaker, start = event.speaker, event.start
        if speaker == NAME and event.text:
            blocks.append((start, event.text))
    return blocks


def excerpt(text, post_id):
    quotes = re.findall(
        r'<blockquote cite="https://(?:twitter|x)\.com/karpathy/status/(\d+)">(.*?)</blockquote>',
        text,
        re.S,
    )
    if len(quotes) != 1 or quotes[0][0] != post_id:
        raise ValueError("Unexpected X post attribution")
    return [(None, plain(quotes[0][1]).removeprefix("[on GitHub Copilot] "))]


def signature(blocks):
    return sha256(json.dumps(blocks).encode()).hexdigest()


@dataclass(frozen=True)
class Media:
    format: str
    original: str
    digest: str

    def segments(self, raw: bytes) -> list[Segment]:
        text = raw.decode("utf-8-sig").replace("\r\n", "\n")
        if self.format == "tsv":
            blocks = lecture(text)
        elif self.format == "x":
            blocks = excerpt(text, self.original.rsplit("/", 1)[1])
        else:
            blocks = conversation(text, self.format)
        if not blocks or signature(blocks) != self.digest:
            raise ValueError(f"Changed media content. Review {self.original}")
        return blocks

    def __call__(self, raw):
        return [body for _, body in self.segments(raw)]
