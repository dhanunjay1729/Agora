"""Offline replay. Verify the exact requests, validators and stored decisions."""

import json
from collections import Counter
from hashlib import sha256
from statistics import median

from evaluation.selection.run import MODELS, ROOT, SCREEN, cases, request_body, score


def read():
    data = cases()
    rows = {
        m: {p.stem: json.loads(p.read_text()) for p in (ROOT / "runs" / m).glob("*.json")}
        for m in MODELS
    }
    for m, items in rows.items():
        for k, row in items.items():
            if k in data:
                pair = data[k]
            else:
                g, key = k.split("-", 1)
                pair = data[key][0], json.loads(rows[g][key]["content"])["claims"]
            body, _ = request_body(m, pair)
            if sha256(body).hexdigest() != row["hash"] or score(*pair, row) != row["status"]:
                raise ValueError((m, k))
    return rows


def support(row):
    if row["status"] in ("1", "0"):
        return json.loads(row["content"])["checks"][0]["support"] == "supported"
    return None


def main():
    rows = read()
    for m, items in rows.items():
        drafts = [items[k] for k in SCREEN]
        print(m, dict(Counter(x["status"] for x in drafts)), median(x["seconds"] for x in drafts))
        for suffix in ("-supported", "-unsupported"):
            group = {k: support(v) for k, v in items.items() if k.endswith(suffix)}
            print(
                suffix, len(group), [k for k, v in group.items() if v != (suffix == "-supported")]
            )
        print(
            {
                k: v["status"]
                for k, v in items.items()
                if k.startswith("routing-") or k == "qwen-achilles"
            }
        )
        full = {k: v for k, v in items.items() if "-" not in k}
        if len(full) > 15:
            print(
                len(full),
                dict(Counter(x["status"] for x in full.values())),
                sum(x.get("cost", 0) for x in full.values()),
                median(x["seconds"] for x in full.values()),
            )
            print(
                "missing",
                [
                    (k, v["status"])
                    for k, v in full.items()
                    if int(k[-2:]) >= 19 and v["status"] != "insufficient"
                ],
            )
    for g in ("luna", "gemma", "gemini"):
        for m in ("luna", "gemma", "haiku"):
            group = {k: rows[m][g + "-" + k]["status"] for k in SCREEN if g + "-" + k in rows[m]}
            print(g, m, len(group), {k: v for k, v in group.items() if set(v) != {"1"}})
    print(
        "attempts",
        sum(map(len, rows.values())),
        "settled nano",
        sum(x.get("cost", 0) for r in rows.values() for x in r.values()),
    )


if __name__ == "__main__":
    main()
