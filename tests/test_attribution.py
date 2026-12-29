import json

from agora.attribution import assess, excerpts
from agora.discovery import stage
from agora.experimental import snapshot


def row(text, title="Transcript"):
    return dict(
        text=text, title=title, status="candidate", sha256="parent", url="https://example.org/t"
    )


def test_negative_controls():
    entries = [
        row("Andreas Albrecht speaks", "Elon Musk Public Lecture"),
        row(
            "Elon Musk\nCEO of Tesla\nTranscript\nElon Musk\nTicket info\nTranscript",
            "All episodes",
        ),
        row("Sam Altman\nThe suit.\nLex Fridman\nWhy?", "Transcript: Sam Altman on Elon Musk"),
    ]
    assert not assess(entries, "Elon Musk")["evidence"]


def test_surname_only_after_unique_credit():
    sample = "MUSK: Before\nELON MUSK: One\nHOST: No\nMUSK: Two"
    assert excerpts(sample, "Elon Musk") == [(2, 2, "One"), (4, 4, "Two")]
    assert not excerpts(sample + "\nKIMBAL MUSK: Three", "Elon Musk")


def test_timestamped_turns_and_sync_boundary(tmp_path):
    page = row("Alex Guest\n(00:00:01)\nOne.\nUnclear.\nHost\nQuestion\nAlex Guest\nTwo.")
    result = assess([page, row("unrelated article")], "Alex Guest")
    path = tmp_path / "staged.json"
    path.write_text(json.dumps(result))
    doc = snapshot(tmp_path, "guest", path)[page["url"]]
    assert doc["text"] == "One.\nTwo." and doc["text_lines"] == [3, 8]
    assert doc["role"] == "unverified" and not doc["approved"]


def test_author_must_match_and_body_be_visible():
    body = "Original essay. " * 70

    def fetch(url):
        data = {
            "@type": "Article",
            "author": {"@type": "Person", "name": "Jane Doe"},
            "articleBody": body,
        }
        html = '<script type="application/ld+json">' + json.dumps(data) + "</script>"
        return (
            html + "<article>" + (body if url.endswith("ok") else "Other. " * 120) + "</article>"
        ).encode(), "text/html"

    rows = stage(["https://example.org/ok", "https://example.org/bad"], fetch)
    assert len(assess(rows, "Jane Doe")["evidence"]) == 1
    assert not assess(rows, "Other Person")["evidence"]


def test_person_archive_ranking():
    def fetch(url):
        links = "".join(f'<a href="/guest-{n}">Another guest</a>' for n in range(30))
        return (links + '<a href="/alex-guest-transcript">Episode</a>').encode(), "text/html"

    rows = stage(["https://example.org/"], fetch, limit=2, person="Alex Guest")
    assert rows[1]["url"].endswith("alex-guest-transcript")
