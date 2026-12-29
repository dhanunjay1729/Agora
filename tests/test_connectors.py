import pytest

from agora.connectors import collect, lecture_pdf, written

URL = "https://example.org/posts.atom"


def feed(entries):
    return ('<feed xmlns="http://www.w3.org/2005/Atom">' + entries + "</feed>").encode()


def entry(author, url):
    return (
        f"<entry><author><name>{author}</name></author>"
        f'<link rel="alternate" href="{url}"/><content>{"word " * 100}</content></entry>'
    )


def test_feed_rejects_guests_and_external_urls_and_collapses_duplicate_bodies():
    raw = feed(
        entry("A Guest", "/a")
        + entry("Sam Altman", "https://elsewhere.org/b")
        + entry("Sam Altman", "/c")
        + entry("Sam Altman", "/d")
    )
    result = collect("Sam Altman", [URL], 1, lambda u: (raw, "application/atom+xml"))
    assert len(result["evidence"]) == 1
    doc = result["evidence"][0]
    assert doc["url"] == "https://example.org/c"
    assert doc["approved"] is False and doc["parent"] == URL


def test_unsafe_feed_is_reported():
    result = collect(
        "Sam Altman", [URL], 1, lambda u: (b"<!DOCTYPE feed>" + feed(""), "application/atom+xml")
    )
    assert result["pages"][0]["status"] == "failed"
    assert not result["evidence"]


def test_mention_is_not_signature():
    url = "https://www.apple.com/newsroom/letter/"
    text = "APPLE STATEMENT\nDate\nLetter from Steve Jobs\nBody\nSteve"
    assert written(url, "Steve Jobs", "", text)
    assert not written(url, "Steve Jobs", "", text.replace("from", "about"))
    assert not written(url, "Steve Jobs", "", text + " Smith")


def test_pdf_rejects_other_speaker(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(
        "agora.connectors.subprocess.run",
        lambda *a, **kw: SimpleNamespace(stdout=b"Other Speaker\nAlbert Einstein"),
    )
    with pytest.raises(ValueError, match="header"):
        lecture_pdf(b"%PDF-", "Albert Einstein")
