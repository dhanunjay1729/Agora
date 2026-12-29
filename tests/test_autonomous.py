import pytest

from agora.autonomous import discover, query_for


def test_feed_budget_and_same_origin():
    calls = []

    def fetch(url):
        calls.append(url)
        if url.endswith("/feed"):
            return (
                f'<feed xmlns="http://www.w3.org/2005/Atom"><entry>'
                '<author><name>Jane Doe</name></author><link rel="alternate" href="/post"/>'
                f"<content>{'words ' * 90}</content></entry></feed>"
            ).encode(), "application/atom+xml"
        return (
            b'<link type="application/atom+xml" href="https://other.org/feed">'
            b'<link type="application/atom+xml" href="/feed"><body>Jane Doe</body>'
        ), "text/html"

    root = "https://example.org/"
    result = discover(dict(person="Jane Doe", urls=[root, root]), 2, fetch)
    assert calls == [root, root + "feed"]
    assert result["baseline"] == 0
    assert result["evidence"][0]["approved"] is False


def test_failures_are_cached_and_bounded():
    calls = []

    def fetch(url):
        calls.append(url)
        raise ValueError("denied")

    batch = discover(
        dict(person="Jane Doe", urls=["https://example.org/a", "https://example.org/b"]), 1, fetch
    )
    assert len(calls) == 1 and not batch["evidence"]
    assert batch["pages"][0]["error"] == "denied"
    with pytest.raises(ValueError):
        query_for(" ")


def test_labelled_child_keeps_parent_and_excludes_host():
    root = "https://example.org/"

    def fetch(url):
        if url == root:
            return b'<body><a href="/jane-doe-transcript">Interview</a></body>', "text/html"
        return (
            b"<title>Transcript</title><body><p>Jane Doe: These are my own words.</p>"
            b"<p>Host: Are they really?</p><p>Jane Doe: Yes, I said this.</p></body>",
            "text/html",
        )

    result = discover(dict(person="Jane Doe", urls=[root]), 2, fetch)
    assert result["baseline"] == 0
    (doc,) = result["evidence"]
    assert doc["parent"] == root and "Host" not in doc["text"]
    assert doc["attribution"] == "speaker_labels"


def test_no_paid_call_for_invalid_limit(monkeypatch):
    from argparse import Namespace

    from agora.autonomous import run

    monkeypatch.setattr("agora.parallel.search", lambda q: pytest.fail("unexpected charge"))
    with pytest.raises(ValueError):
        run(Namespace(person="Jane Doe", limit=51))
