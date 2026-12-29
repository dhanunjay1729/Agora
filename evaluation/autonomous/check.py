"""Save each paid search before crawling. Replay offline by default."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

from agora.autonomous import discover, query_for
from agora.crawl import Web
from agora.parallel import search

PEOPLE = [
    "Marie Curie",
    "Martin Luther King Jr.",
    "Tim Berners-Lee",
    "Patrick Collison",
    "Jane Goodall",
]
OUT = Path(".data/autonomous6611")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    web = Web()

    def fetch(url):
        key = OUT / sha256(url.encode()).hexdigest()
        meta = key.with_suffix(".json")
        if not meta.exists():
            if not args.live:
                raise RuntimeError("Missing capture")
            try:
                raw, mime = web(url)
                key.write_bytes(raw)
                record = dict(url=url, mime=mime)
            except (OSError, ValueError) as exc:
                record = dict(url=url, error=str(exc))
            meta.write_text(json.dumps(record))
        row = json.loads(meta.read_text())
        if "error" in row:
            raise ValueError(row["error"])
        return key.read_bytes(), row["mime"]

    for i, person in enumerate(PEOPLE):
        saved = OUT / f"search-{i}.json"
        if args.live and not saved.exists():
            result = search(query_for(person))
            with saved.open("x") as f:
                json.dump(result, f)
        result = json.loads(saved.read_text())
        assert result["person"] == person
        batch = discover(result, 8, fetch)
        (OUT / f"batch-{i}.json").write_text(json.dumps(batch, indent=2))
        print(
            person,
            result["charged_nano_usd"],
            len(batch["pages"]),
            batch["baseline"],
            len(batch["evidence"]),
            sum(d["words"] for d in batch["evidence"]),
            flush=True,
        )


if __name__ == "__main__":
    main()
