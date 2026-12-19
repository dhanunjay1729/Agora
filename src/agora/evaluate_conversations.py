"""Replay provisional turn labels against a fixed, unfiltered conversation index."""

import csv
import json
from pathlib import Path
from statistics import mean

from agora.conversations import ConversationIndex
from agora.dense import Encoder, key_for

STRATEGIES = ("answer", "combined", "separate")


def main():
    root = Path("evaluation")
    data = Path(".data")
    index = ConversationIndex(data)
    encoder = Encoder(data, key=key_for({"encoder": index.version}))
    turns = {r["turn_id"] for r in index.rows}
    cases = []
    with (root / "conversation.tsv").open() as f:
        for case in csv.DictReader(f, delimiter="\t"):
            target = case["turn_id"]
            if target not in turns:
                raise ValueError(f"Missing {target}. Build the full conversation index first.")
            query = encoder.query(case["question"])
            ranks = {}
            for strategy in STRATEGIES:
                order = [r["turn_id"] for r in index.rank(query, strategy)]
                ranks[strategy] = order.index(case["turn_id"]) + 1
            slider = [
                [r["turn_id"] for r in index.rank(query, "separate", i / 10)].index(target) + 1
                for i in range(11)
            ]
            cases.append({**case, "ranks": ranks, "slider": slider})
    scores = {}
    for strategy in STRATEGIES:
        ranks = [c["ranks"][strategy] for c in cases]
        scores[strategy] = dict(
            mrr=round(mean(1 / r for r in ranks), 5), hits3=sum(r <= 3 for r in ranks)
        )
    report = dict(
        encoder=index.version,
        turns=len(turns),
        windows=len(index.rows),
        weight=0.3,
        scores=scores,
        cases=cases,
    )
    (root / "conversation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(scores)


if __name__ == "__main__":
    main()
