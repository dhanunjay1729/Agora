"""Reproduce the Musk replay and cross-guest controls from local crawl snapshots."""

import json
from pathlib import Path

from agora.attribution import assess
from agora.discovery import stage

ROOT = Path(".data/discovery669")
GUESTS = ["Elon Musk", "Sam Altman", "Jensen Huang", "Jeff Kaplan", "Larry Lawton", "Michael Levin"]


def main():
    old = json.loads(Path(".data/musk668/pages.json").read_text())
    replay = assess(old, GUESTS[0])
    reference = json.loads(Path(".data/musk668/selected.json").read_text())
    expected = {(r["url"], s) for r in reference for s in r["label_lines"]}
    actual = {(r["url"], s) for r in replay["evidence"] for s in r["label_lines"]}
    print(
        "matching label lines",
        len(expected & actual),
        "missing",
        len(expected - actual),
        "extra",
        len(actual - expected),
    )
    assert actual == expected and len(actual) == 329
    archive = "https://lexfridman.com/ai"

    def load(url):
        slug = "0" if url == archive else url.rstrip("/").split("/")[-1]
        return (ROOT / f"{slug}.html").read_bytes(), "text/html"

    pages = {}
    for guest in GUESTS:
        rows = stage([archive], load, limit=3 if guest == GUESTS[0] else 2, person=guest)
        for r in rows:
            if r["status"] == "failed":
                raise ValueError(r["url"])
            pages[r["url"]] = r
    assert len(pages) == 8
    combined = replay["pages"] + list(pages.values())
    for guest in GUESTS:
        result = assess(list(pages.values()), guest)
        expected_urls = {u for u in pages if guest.lower().replace(" ", "-") in u}
        assert expected_urls and {r["url"] for r in result["evidence"]} == expected_urls
        print(guest, [(r["url"].split("/")[-1], r["excerpts"]) for r in result["evidence"]])
    musk = assess(combined, "Elon Musk")
    (ROOT / "musk.json").write_text(json.dumps(musk, indent=2, ensure_ascii=False))
    print("total", len(musk["evidence"]), sum(r["words"] for r in musk["evidence"]))
    print(
        "other titles",
        [
            (r["title"][:48], r["attribution"])
            for r in musk["pages"]
            if r.get("title") and "Altman" in r["title"]
        ],
    )


if __name__ == "__main__":
    main()
