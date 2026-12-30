"""Render the paired answers locally. Style markers do not measure correctness."""

import json
import re
from statistics import median

from evaluation.reasoning.dilemmas import LOG

FIRST = re.compile(r"\b(?:I|my|me|mine)\b", re.I)


def prose(result):
    return " ".join(c["text"] for c in result.get("claims", []))


def summary(rows):
    answers = [r.get("result", {}) for r in rows]
    return (
        len(rows),
        sum(bool(prose(a)) for a in answers),
        sum(bool(FIRST.search(prose(r.get("draft", {})))) for r in rows),
        sum(bool(FIRST.search(prose(a))) for a in answers),
        sum("error" in r for r in rows),
        median(sum(c["ms"] for c in r["calls"]) for r in rows) / 1000,
        sum(c["cost"] for r in rows for c in r["calls"]) / 1e9,
    )


def report(rows):
    pairs = {(r["key"], r["mode"]): r for r in rows}
    keys = sorted({r["key"] for r in rows})
    if len(keys) != 15 or len(pairs) != len(rows) or len(rows) != 30:
        raise ValueError("Expected 15 complete pairs")
    yield "# Agora · Voice comparison"
    yield "**Known error:** Socrates-2 (new) misattributes the recollection to Cebes."
    yield "Same questions and E5 passages within each pair. One generation per mode."
    yield "First-person markers count I, me, my or mine. They do not establish fidelity."
    table = (
        "| Mode | Cases | Delivered | First person in draft | First person delivered "
        "| Errors | Median provider seconds | USD |\n|---|---|---|---|---|---|---|---|"
    )
    for mode in ("old", "new"):
        values = summary([r for r in rows if r["mode"] == mode])
        table += f"\n| {mode} | " + " | ".join(map(str, values)) + " |"
    yield table
    for key in keys:
        old, new = (pairs[key, mode] for mode in ("old", "new"))
        if old["question"] != new["question"]:
            raise ValueError("Unpaired questions")
        yield f"## {key} · {old['question']}"
        for row in (old, new):
            result = row.get("result", {})
            yield f"**{row['mode']} · {result.get('status', 'error')}**"
            yield prose(result) or row.get("error", "No answer delivered.")
            for ref, source in result.get("sources", {}).items():
                yield f"- {ref} · {source['title']} · passage {source['id']}"


if __name__ == "__main__":
    print("\n\n".join(report(list(map(json.loads, LOG.read_text().splitlines())))))
