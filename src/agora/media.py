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


def conversation(text, format):
    """Keep only the guest's turns. Unrecognized content is guarded by a pinned digest."""
    if format == "no":
        parts = text.split("\n\n")
    else:
        parts = re.findall(r"<p\b[^>]*>(.*?)</p>", text, re.S)
    active = False
    time = None
    blocks = []
    for part in parts:
        if format == "no":
            line = " ".join(part.split())
            match = re.match(r"^\*\*([^*]+):\*\*\s*(.*)", line)
            if match:
                active = match[1] == NAME
                line = match[2]
        else:
            if "<h2" in part:
                continue
            line = plain(part)
            if line == "LATEST POSTS:":
                break
            if format == "dw":
                match = re.fullmatch(
                    r"(Andrej Karpathy|Dwarkesh Patel)(?: (\d\d:\d\d:\d\d))?", line
                )
                if match:
                    active = match[1] == NAME
                    time = seconds(match[2]) if match[2] else None
                    continue
            elif format == "zhan":
                match = re.match(r"^([A-Z ]+) \((\d\d:\d\d:\d\d) .*?\):\s*(.*)", line)
                if match:
                    active = match[1] == NAME.upper()
                    time = seconds(match[2])
                    line = match[3]
            elif format == "yc" and line.startswith("ANDREJ KARPATHY:"):
                active = True
                line = line.removeprefix("ANDREJ KARPATHY:").strip()
        if active and line:
            blocks.append((time, line))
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
