"""Deterministic extractors for the reviewed 5.5 catalogue."""

import html
import re
import subprocess
from dataclasses import dataclass
from hashlib import sha256


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def group(parts, limit=130):
    block = []
    for part in parts:
        words = part.split()
        if block and len(words) + len(block) > limit:
            yield " ".join(block)
            block = []
        block.extend(words)
    if block:
        yield " ".join(block)


def graham(raw):
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    # Yahoo Store wraps each essay and the translation links in different tables.
    body = text.partition('<font size="2" face="verdana">')[2]
    body = body.partition("</font></td></tr></table>")[0].partition("</body>")[0]
    body = re.sub(r"<table\b.*?</table>", " ", body, flags=re.I | re.S)
    body = re.sub(r"<(script|style)\b.*?</\1>", " ", body, flags=re.I | re.S)
    return list(
        group(clean(p) for p in re.split(r"(?:<br\s*/?>\s*){2,}|<p\b[^>]*>", body, flags=re.I))
    )


def tyson(raw):
    text = raw.decode()
    body = text.partition('class="entry-content"')[2].partition("</article>")[0]
    body = re.sub(r"<blockquote\b.*?</blockquote>", "", body, flags=re.S)
    parts = re.findall(r'<p class="wp-block-paragraph[^"]*"[^>]*>(.*?)</p>', body, re.S)
    return list(group(clean(p) for p in parts))


def meditations(raw, version):
    text = raw.decode("utf-8-sig").replace("\r\n", "\n")
    if version == "letters":
        if "\nAPPENDIX\n" not in text:
            raise ValueError("Missing letters appendix")
        appendix = text.split("\nAPPENDIX\n")[-1]
        selections = [
            ("This is how I have past", "writing this late at night."),
            ("MY DEAREST MASTER,--I am well", "more than Rome itself."),
            ("MY BELOVED MASTER,-I am well", "while far away."),
            ("M. CÆSAR to his MASTER M. FRONTO", "flowing and bubbling. Good-bye."),
        ]
        for start, end in selections:
            a = appendix.index(start)
            b = appendix.index(end, a) + len(end)
            yield " ".join(re.sub(r"\[\d+\]", "", appendix[a:b]).split())
        return
    if version == "long":
        text = text.split("THE THOUGHTS\n")[-1].split("\nINDEXES.")[0]
        pattern = r"^([IVX]+)\.$"
    else:
        text = text.split("\nAPPENDIX\n")[0]
        pattern = r"^THE ([A-Z]+) BOOK$"
    sections = re.split(pattern, text, flags=re.M)[1:]
    if len(sections) != 24:
        raise ValueError("Expected twelve books")
    for i in range(12):
        body = sections[2 * i + 1]
        if version == "long":
            body = re.sub(r"(?m)^    .*?$", "", body)
            body = re.sub(r"\[[A-Z]\]", "", body)
        for block in group(re.split(r"\n\s*\n", body)):
            yield f"Book {i + 1}. {block}"


def lisp(raw):
    if (
        sha256(raw).hexdigest()
        != "09918af3f18a2a7866ef77d24f4611870ad2030ae4eb70308aaa822bf17f54a6"
    ):
        raise ValueError("Expected On Lisp PDF")
    try:
        pages = (
            subprocess.run(
                ["pdftotext", "-enc", "UTF-8", "-", "-"],
                input=raw,
                capture_output=True,
                check=True,
                timeout=45,
            )
            .stdout.decode()
            .split("\f")
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("On Lisp requires pdftotext (poppler-utils)") from exc
    if len(pages) != 427 or "The Extensible Language" not in pages[13]:
        raise ValueError("Unexpected On Lisp edition")
    for page in pages[4:10] + pages[13:426]:
        if page.strip():
            yield " ".join(page.split())


def extract(raw, adapter):
    if adapter == "cbs":
        body = (
            raw.decode()
            .partition('From: "Dark Energy"')[2]
            .partition('From "Astrophysics for People')[0]
        )
        return list(
            group(
                clean(p)
                for p in re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S)
                if not clean(p).startswith("From:")
            )
        )
    if adapter == "graham":
        return graham(raw)
    if adapter == "tyson":
        return tyson(raw)
    if adapter == "lisp":
        return list(lisp(raw))
    if adapter in ("long", "casaubon", "letters"):
        return list(meditations(raw, adapter))
    raise ValueError("Unknown edition")


def digest(parts):
    return sha256("\n".join(parts).encode()).hexdigest()


@dataclass(frozen=True)
class EditionText:
    adapter: str
    expected: str

    def __call__(self, raw):
        parts = extract(raw, self.adapter)
        if not parts or digest(parts) != self.expected:
            raise ValueError(f"Changed {self.adapter} text. Review source before reindexing.")
        return parts
