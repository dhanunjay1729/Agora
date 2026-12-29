"""7.3. Resolve human-selected textual anchors against the frozen search corpus."""

import json
from pathlib import Path

from agora.ask import context
from agora.encoder_pilot import passages
from agora.pilot import ROOT, digest

HERE = Path(__file__).parent
ANCHORS = {
    "socrates": {
        "limits": [(22, "wisdom which I find wanting"), (317, "although I have a suspicion")],
        "definitions": [(188, "a more precise answer"), (2863, "all a common nature")],
    },
    "aurelius": {
        "purpose": [(1974, "rational sociable creature"), (2037, "in a warm bed")],
        "judgment": [(1998, "Let opinion be taken away"), (2405, "Cast away from thee opinion")],
    },
    "graham": {
        "runway": [(6194, "you don't need it this month"), (8592, "interrupt working")],
        "feedback": [
            (6151, "making things and talking to users"),
            (8717, "let customers tell you"),
        ],
    },
    "karpathy": {
        "diagnostics": [(11372, "trust in its correctness"), (11381, "Overfit a single batch")],
        "inspection": [(11383, "decoding that raw tensor"), (11409, "first-layer weights")],
    },
    "tyson": {
        "orbits": [(12153, "sideways motion"), (12734, "free fall towards earth")],
        "analogy": [(12738, "elevator cable"), (13909, "squeezing the scale")],
    },
}


def evidence(person, anchors, index):
    rows = []
    for num, phrase in anchors:
        row = index[num]
        if phrase not in row["text"] or row["id"] != num:
            raise ValueError(f"Stale anchor {num}")
        for other in rows:
            same = (row["source_id"], row["paragraph"]) == (other["source_id"], other["paragraph"])
            overlap = max(row["word_start"], other["word_start"]) < min(
                row["word_end"], other["word_end"]
            )
            if (same and overlap) or row["text"].split() == other["text"].split():
                raise ValueError("Repeated evidence")
        rows.append(row)
    if len(rows) < 2:
        raise ValueError("Need two passages")
    checked = context(person, "Trace this pattern", rows)["evidence"]
    return [
        dict(
            passage=r["id"],
            source=r["source_id"],
            author=r["author"],
            attribution=r["attribution"],
            title=r["title"],
            url=r["url"],
            anchor=phrase,
            fingerprint=digest(r["text"]),
        )
        for r, (_, phrase) in zip(checked.values(), anchors, strict=True)
    ]


def extract():
    corpus = json.loads((ROOT / "runs.json").read_text())["corpus"]
    result = {}
    for person, patterns in ANCHORS.items():
        index = {r["id"]: r for r in passages(person, corpus[person])}
        result[person] = {k: evidence(person, anchors, index) for k, anchors in patterns.items()}
    return result


if __name__ == "__main__":
    print(json.dumps(extract(), ensure_ascii=False, indent=2))
