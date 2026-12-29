import json

import pytest

from agora import crawl
from agora.cli import main
from agora.discovery import extract, plan, stage


def test_personalized_offline_plan(capsys):
    assert main(["discover", "--person", "graham"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert len(rows) == 3 and rows[0]["query"] == '"Paul Graham" official essay index'
    assert plan("Paul Graham") == rows
    assert plan("New Author", ["letters"])[0]["category"] == "letters"
    assert "Plato" in plan("socrates")[0]["query"]


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "https://localhost",
        "https://x@a.org",
        "https://a.org:8800",
        "https://a.org\\evil",
    ],
)
def test_bad_url(url):
    with pytest.raises(ValueError):
        crawl.canonical(url)


@pytest.mark.parametrize("ip", ["127.0.0.1", "169.254.169.254", "10.0.0.1", "::1", "224.0.0.1"])
def test_private(monkeypatch, ip):
    monkeypatch.setattr(crawl.socket, "getaddrinfo", lambda *a, **kw: [(0, 0, 0, 0, (ip, 443))])
    with pytest.raises(ValueError):
        crawl.address("a.org")


def test_redirect_robots_and_cross_host(monkeypatch):
    def fake(url):
        if url.endswith("robots.txt"):
            return 200, {}, b"User-agent: *\nDisallow: /no"
        assert url.endswith("/ok")
        return 302, {"Location": target}, b""

    monkeypatch.setattr(crawl, "request", fake)
    monkeypatch.setattr(crawl.time, "sleep", lambda seconds: None)
    for target in ["/no", "//bad.org/"]:
        with pytest.raises(ValueError):
            crawl.Web()("https://a.org/ok")


def test_depth_and_duplicate_urls():
    visited = []

    def fetch(url):
        visited.append(url)
        return (
            b'<a href="/nav"><img></a><a href="/b">First</a><a href="/b#x">Again</a>'
            b'<a href="//other.org/a">Other</a><a href="/a">Second</a>' + b" word" * 20,
            "text/html",
        )

    rows = stage(["http://a.org"], fetch, 2)
    assert visited == ["https://a.org/", "https://a.org/b"]
    assert rows[1]["parent"] == visited[0]
    assert rows[1]["duplicate_of"] == visited[0]
    assert len(stage(["https://a.org"], fetch, depth=0)) == 1


def test_visible_text():
    title, text, _, flags = extract(
        b"<html><title>T</title><nav>Menu</nav><main>More<article>A <b>test</b>"
        b"<script>bad()</script><p>Next &amp; last</p></article></main>",
        "text/html",
    )
    assert (title, text, flags) == ("T", "A test\nNext & last", ["possibly_truncated"])
    with pytest.raises(ValueError):
        extract(b"%PDF", "application/pdf")


def test_flags_and_failure_isolation():
    def fetch(url):
        if url.endswith("/a"):
            raise OSError("timeout")
        if url.endswith("/b"):
            return b"<title>Verifying connection</title>", "text/html"
        return b"Download: here\n" + b"Aaron: hello\nPaul: yes\n" * 10, "text/plain"

    rows = stage(["https://a.org/" + k for k in "abc"], fetch)
    assert [r["status"] for r in rows] == ["failed", "unusable", "inspect"]
    assert "check_speakers" in rows[2]["flags"]


def test_similar_never_suppresses_changed_text():
    text = " ".join(f"term{i}" for i in range(400))
    items = iter([text, text.replace(" ", "  "), text + " added words"])
    rows = stage(
        ["https://a.org/" + k for k in "abc"], lambda u: (next(items).encode(), "text/plain")
    )
    assert [r["status"] for r in rows] == ["candidate", "duplicate", "inspect"]
    assert rows[2]["similar_to"] == rows[0]["url"]


def test_legacy_html():
    assert extract(b"<p>Paul\x92s</p>", "text/html")[1:] == ("Paul’s", [], ["assumed_windows_1252"])


def test_parallel_offline(monkeypatch, tmp_path):
    from datetime import datetime

    from agora import gateway, parallel

    class Clock:
        @staticmethod
        def now(tz):
            return datetime(2026, 12, 21, tzinfo=tz)

    monkeypatch.setattr(parallel, "datetime", Clock)
    monkeypatch.setattr(gateway, "LEDGER", tmp_path / "test.db")
    monkeypatch.setattr(gateway.Gateway, "checked_token", lambda self: "fake")

    def exchange(path, body, token):
        data = json.loads(body)
        assert data["tools"][0]["config"]["mode"] == "fast"
        assert data["model"] == gateway.LUNA
        return {
            "usage": {"prompt_tokens": 100, "completion_tokens": 10, "cost": 0.00002},
            "choices": [
                {"finish_reason": "stop", "message": {"content": "search_abc\nhttps://a.org"}}
            ],
        }

    monkeypatch.setattr(gateway, "exchange", exchange)
    result = parallel.search(plan("karpathy")[0])
    assert result["urls"] == ["https://a.org/"]
    assert result["charged_nano_usd"] == 20000


def test_replay_keeps_missing_positions(tmp_path):
    from agora.discovery import replay

    for i, person in enumerate(["aurelius", "graham", "karpathy", "socrates", "tyson"]):
        content = f"search_fixture\nhttps://example.org/{i}"
        data = {"response": {"choices": [{"message": {"content": content}}]}}
        (tmp_path / f"{person}.json").write_text(json.dumps(data))
        if i != 1:
            (tmp_path / f"{i}.html").write_text(f"<title>{i}</title>Transcript\n" + "word " * 200)
    results = replay(tmp_path)
    assert results[1]["status"] == "failed"
    assert results[2]["title"] == "2"
    assert results[2]["flags"] == ["check_speakers"]


def test_documents_after_navigation_and_archive_fairness():
    def fetch(url):
        site = url.split("/")[2]
        if url.endswith("/letters"):
            page = "".join(f'<a href="/help/{i}">help</a>' for i in range(12))
            page += "".join(f'<a href="/letters/{i}">letter</a>' for i in range(5))
            return (page + site).encode(), "text/html"
        return b"text " * 110, "text/plain"

    roots = ["https://a.org/letters", "https://b.org/letters"]
    rows = stage(roots, fetch, limit=6)
    assert [r["url"] for r in rows] == roots + [root + f"/{i}" for i in (0, 1) for root in roots]
