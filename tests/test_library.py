from dataclasses import replace
from unittest.mock import patch

import pytest

from agora import cli
from agora.catalog import SOURCES
from agora.editions import EditionText, digest, extract
from agora.media import attributed_post, interview, startalk
from agora.storage import read_index
from agora.turns import parse


def test_episode_local_identity():
    def cue(second, voice, line):
        return f"00:00:{second:02}.000 --> 00:00:59.000\n<v SPEAKER_{voice}>{line}\n"

    intro = "I'm your host, Neil deGrasse Tyson."
    captions = cue(1, 1, "Advertisement") + cue(5, 3, intro) + cue(9, 1, "Other speaker")
    captions += cue(12, 3, "A star.") + cue(44, 3, "A planet.")
    assert list(startalk(captions)) == [(5, intro + " A star."), (44, "A planet.")]
    with pytest.raises(ValueError, match="ambiguous"):
        list(startalk(captions + cue(50, 1, intro)))
    with pytest.raises(ValueError, match="Missing"):
        list(startalk(cue(1, 2, "I'm putting on my Neil deGrasse Tyson hat.")))


def test_guest_only():
    text = (
        "<p>Aaron : question</p><p>Paul : answer</p><p>continued</p>"
        "<p>Kat : host</p><p>Paul : second</p><p>Subscribe to Startup School</p>"
    )
    assert list(interview(text, "radio")) == [
        (None, "answer"),
        (None, "continued"),
        (None, "second"),
    ]
    assert parse("graham-radio", text.encode()) == []


def test_post_identity():
    page = (
        "<blockquote><p>Science</p><p>(@neiltyson) "
        '<a href="https://twitter.com/neiltyson/status/123?x">date</a></p></blockquote>'
    )
    url = "https://x.com/neiltyson/status/123"
    assert attributed_post(page, url) == [(None, "Science")]
    for bad in (page * 2, page.replace("neiltyson", "other"), page.replace("123", "1234")):
        with pytest.raises(ValueError):
            attributed_post(bad, url)


def test_edition_boundaries():
    raw = b'<font size="2" face="verdana">First<br><br>Second</font></td></tr></table>Promo'
    edition = EditionText("graham", digest(["First Second"]))
    assert edition(raw) == ["First Second"]
    with pytest.raises(ValueError, match="Changed"):
        edition(raw.replace(b"First", b"Changed"))
    with pytest.raises(ValueError, match="twelve"):
        extract(b"THE FIRST BOOK\nOnly one", "casaubon")
    with pytest.raises(ValueError, match="PDF"):
        extract(b"%PDF-unknown", "lisp")


def test_person_bulk_and_translations(tmp_path, monkeypatch, capsys):
    books = {
        k: replace(SOURCES[k], extract=lambda raw: ["virtue"])
        for k in ("meditations", "meditations-long")
    }
    books["meditations-long"] = replace(books["meditations-long"], url=books["meditations"].url)
    for key, book in books.items():
        monkeypatch.setitem(SOURCES, key, book)
    monkeypatch.setattr(cli, "SOURCES", {**books, "recipe": SOURCES["recipe"]})
    prefix = ["--data-dir", str(tmp_path)]
    with patch("agora.cli.download", return_value=b"edition") as fetch:
        assert cli.main([*prefix, "ingest", "--person", "aurelius"]) == 0
        fetch.assert_called_once()
    assert len(read_index(tmp_path)[1]) == 2
    capsys.readouterr()
    assert cli.main([*prefix, "search", "virtue"]) == 0
    assert "George Long" not in capsys.readouterr().out
    assert cli.main([*prefix, "search", "virtue", "--source", "meditations-long"]) == 0
    assert "George Long" in capsys.readouterr().out
