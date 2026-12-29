"""Show reviewed answers beside their cited text without variant labels."""

import json
import random

from evaluation.reasoning.compare import LOG
from evaluation.reasoning.pilot import pairs


def masked(rows, cases):
    rows = list(rows)
    index = {(r["key"], r["variant"]): r for r in rows}
    cases = list(cases)
    expected = {(case["id"], i) for case in cases for i in range(2)}
    if len(index) != len(rows) or set(index) != expected:
        raise ValueError("Missing, extra or duplicated answers")
    rng = random.Random(721)
    for case in cases:
        request = json.loads(case["drafts"][0]["data"])
        order = [0, 1]
        rng.shuffle(order)
        print(case["id"], request["question"])
        for label, variant in zip("AB", order, strict=True):
            row = index[case["id"], variant]
            print(label, row["status"])
            for claim in row["claims"]:
                print(claim["kind"], claim["text"])
            for ref, source_id in row.get("sources", {}).items():
                source = request["evidence"][ref]
                if source["id"] != source_id:
                    raise ValueError("Evidence changed")
                print(ref, source["author"], source["text"])


if __name__ == "__main__":
    masked(map(json.loads, LOG.read_text().splitlines()), pairs())
