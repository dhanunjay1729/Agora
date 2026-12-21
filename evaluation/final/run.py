"""Complete missing reviewer cells against frozen drafts only."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from evaluation.selection.report import read
from evaluation.selection.run import call, cases, rates

PAIRS = (("luna", "luna"), ("luna", "haiku"), ("qwen", "luna"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    rows = read()
    data = cases()
    token = next(
        s.split("=", 1)[1].strip('"')
        for s in Path(".env.agora.local").read_text().splitlines()
        if s.startswith("VERCEL_OIDC_TOKEN=")
    )
    if not token:
        raise ValueError("Missing token")
    prices = {m: rates(m) for m in ("luna", "haiku")}
    if any(p != (100, 500) for p in prices.values()):
        raise ValueError("Pricing changed")

    def review(job):
        gen, model, key = job
        claims = json.loads(rows[gen][key]["content"])["claims"]
        return call(model, gen + "-" + key, (data[key][0], claims), prices[model], token)

    jobs = [
        (g, m, k)
        for k in sorted(data)
        if "-" not in k
        for g, m in PAIRS
        if rows[g][k]["status"] == "answered" and g + "-" + k not in rows[m]
    ]
    with ThreadPoolExecutor(3) as pool:
        for i in range(0, len(jobs), 6):
            if "error" in list(pool.map(review, jobs[i : i + 6])):
                break


if __name__ == "__main__":
    main()
