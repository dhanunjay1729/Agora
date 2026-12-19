import json
import sqlite3
from dataclasses import replace

import pytest

from agora.audit import audit
from agora.catalog import SOURCES
from agora.cli import main
from agora.media import Media, conversation, excerpt, lecture, signature
from agora.storage import ingest, read_index


def test_lecture_groups_cues_and_rejects_time_reversal():
    cue = "start\tend\ttext\n0\t1000\tHello\n1000\t2000\tworld\n"
    assert lecture(cue) == [(0, "Hello world")]
    assert lecture(cue + "3500\t4400\t" + "a " * 124)[1][0] == 3
    with pytest.raises(ValueError, match="cue"):
        lecture(cue + "200\t300\tearlier")


@pytest.mark.parametrize(
    ("fmt", "text", "expected"),
    [
        (
            "dw",
            "<p>Intro</p><p>Dwarkesh Patel 00:00:01</p><p>question</p>"
            "<p><strong>Andrej Karpathy</strong> 00:01:02</p><p>reply</p>"
            "<p>Dwarkesh Patel</p><p>another question</p><p>Andrej Karpathy</p><p>yes</p>",
            [(62, "reply"), (None, "yes")],
        ),
        (
            "no",
            "**Sarah Guo:** question\n\n**Andrej Karpathy:** reply\n\nmore\n\n"
            "**Sarah Guo:** new question\n\ncontinued",
            [(None, "reply"), (None, "more")],
        ),
        (
            "zhan",
            "<p>STEPHANIE ZHAN (00:00:01 – 00:00:43): question</p>"
            "<p>ANDREJ KARPATHY (00:00:44 – 00:00:46): reply</p>"
            "<p><h2>skip</h2></p><p>STEPHANIE ZHAN (00:00:47 – 00:00:55): thanks</p>",
            [(44, "reply")],
        ),
        (
            "yc",
            "<p>SPEAKER: welcome</p><p>ANDREJ KARPATHY: Talk</p><p>LATEST POSTS:</p><p>news</p>",
            [(None, "Talk")],
        ),
    ],
)
def test_only_attributed_answers(fmt, text, expected):
    assert conversation(text, fmt) == expected
    source = Media(fmt, "https://example.org", signature(expected))
    assert source.segments(text.encode()) == expected
    with pytest.raises(ValueError, match="Changed"):
        source.segments(text.replace(expected[0][1], "changed").encode())


def test_x_attribution():
    markup = (
        "<p>Commentary</p>"
        '<blockquote cite="https://x.com/karpathy/status/123"><p>A &amp; B</p></blockquote>'
    )
    assert excerpt(markup, "123") == [(None, "A & B")]
    for bad in [markup.replace("karpathy", "another"), markup.replace("123", "321"), markup * 2]:
        with pytest.raises(ValueError, match="attribution"):
            excerpt(bad, "123")


def test_scoped_media_citations_and_audit(tmp_path, lecture_data, monkeypatch, capsys):
    raw, blocks = lecture_data
    source = SOURCES["micrograd"]
    monkeypatch.setitem(
        SOURCES,
        "micrograd",
        replace(source, extract=replace(source.extract, digest=signature(blocks))),
    )
    ingest({"micrograd": raw}, tmp_path, max_words=3, overlap=1)
    rows = read_index(tmp_path, kind="lecture")[1]
    assert len(rows) == 2
    assert all(r["start_seconds"] == 4 and r["speaker"] == "Andrej Karpathy" for r in rows)
    assert (
        main(["--data-dir", str(tmp_path), "search", "gradients", "--kind", "lecture", "--json"])
        == 0
    )
    hit = json.loads(capsys.readouterr().out)["results"][0]
    assert hit["original_url"] == source.extract.original
    assert hit["url"] == source.url
    with pytest.raises(ValueError, match="podcast"):
        read_index(tmp_path, kind="podcast")
    assert audit(tmp_path)[0]["words"] == 5
    with sqlite3.connect(tmp_path / "agora.db") as db:
        db.execute("UPDATE chunks SET start_seconds=55")
    with pytest.raises(ValueError, match="attribution"):
        audit(tmp_path)


@pytest.fixture
def lecture_data():
    raw = b"start\tend\ttext\n4100\t6800\tgradients flow through the graph"
    return raw, lecture(raw.decode())
