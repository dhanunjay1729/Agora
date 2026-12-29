"""Replay the frozen publisher experiment without network access."""

import json
from pathlib import Path

from agora.attribution import assess
from agora.connectors import ROOTS, collect
from agora.discovery import stage
from agora.experimental import snapshot
from agora.ingest import make_chunks
from agora.retrieval import search

PROBES = {
    "Richard Feynman": (
        "Why do scientific papers leave out wrong ideas and blind alleys?",
        "blind alleys",
    ),
    "Steve Jobs": ("Who should succeed Steve Jobs as CEO?", "Tim Cook"),
    "Sam Altman": ("What does it mean to compound yourself?", "compound yourself"),
    "Warren Buffett": ("What were operating earnings for 1977 per share?", "22.54"),
    "Albert Einstein": (
        "What is the physical meaning of geometrical propositions?",
        "geometrical propositions",
    ),
}

OUT = Path(".data/connectors")
REFERENCE = json.loads(Path(__file__).with_name("reference.json").read_text())


def main():
    cache = {}
    for path in OUT.glob("[0-9]*.json"):
        record = json.loads(path.read_text())
        cache[record["url"]] = (path.with_suffix(".raw"), record)

    def fetch(url):
        if url not in cache:
            raise ValueError("Outside captured sample")
        path, r = cache[url]
        if "error" in r:
            raise ValueError(r["error"])
        return path.read_bytes(), r["mime"]

    report = {}
    for name, urls in REFERENCE.items():
        before = assess(stage(urls, fetch, 2, 0, person=name), name)
        after = collect(name, urls, 3, fetch)
        expanded = collect(name, ROOTS[name], 4, fetch)
        print(
            name, len(before["evidence"]), [(r["status"], r.get("error")) for r in after["pages"]]
        )
        print("direct", [(r["attribution"], r["words"]) for r in after["evidence"]])
        print(
            "expanded",
            len(expanded["evidence"]),
            sum(x["words"] for x in expanded["evidence"]),
            [r["status"] for r in expanded["pages"]],
        )
        docs = {r["sha256"]: r for r in after["evidence"] + expanded["evidence"]}
        slug = name.lower().replace(" ", "-")
        (OUT / f"{slug}.json").write_text(json.dumps({"evidence": list(docs.values())}, indent=2))
        snapshot(OUT.parent, slug, OUT / f"{slug}.json")
        wrong = [
            other
            for other in ROOTS
            if other != name and collect(other, ROOTS[name], 4, fetch)["evidence"]
        ]
        rows = []
        for doc in docs.values():
            for chunk in make_chunks([" ".join(doc["text"].split())]):
                rows.append(dict(id=len(rows), text=chunk.text))
        question, phrase = PROBES[name]
        hits = search(rows, question)
        found = any(phrase.casefold() in hit["text"].casefold() for hit in hits)
        print("unique", len(docs), "wrong", wrong, "probe", found)
        report[name] = dict(
            wrong_names=wrong,
            question=question,
            phrase_found=found,
            baseline=len(before["evidence"]),
            direct=after["pages"],
            expanded=expanded["pages"],
            documents=[{k: v for k, v in r.items() if k != "text"} for r in docs.values()],
        )
    for i, name in [
        (14, "Albert Einstein"),
        (16, "Steve Jobs"),
        (25, "Richard Feynman"),
        (23, "Steve Jobs"),
    ]:
        url = json.loads((OUT / f"{i}.json").read_text())["url"]
        result = collect(name, [url], 1, fetch)
        assert result["pages"][0]["status"] != "failed" and bool(result["evidence"]) == (i == 23), (
            result["pages"]
        )
    (OUT / "report.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
