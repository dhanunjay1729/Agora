"""Run one bounded phase on the same frozen passages as 7.2."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor

from agora.personality import guided_system, voiced_system
from evaluation.memory.generation_compare import Budget
from evaluation.reasoning.compare import evaluate
from evaluation.reasoning.pilot import pairs
from evaluation.reasoning.profiles import OUTPUT


def jobs(stage):
    profiles = json.loads(OUTPUT.read_text())
    for pair in pairs():
        draft = pair["drafts"][0].copy()
        build = {"profile": guided_system, "voice": voiced_system, "strict": voiced_system}[stage]
        system = build(draft["system"], json.loads(draft["data"]), profiles)
        if system == draft["system"]:
            raise ValueError("Missing profile match")
        draft["system"] = system
        yield pair["id"], stage, draft


def run(stage):
    batch = list(jobs(stage))
    budget = Budget(cap=20_000_000, max_calls=20)
    with OUTPUT.with_name(f"{stage}.jsonl").open("x") as log, ThreadPoolExecutor(2) as pool:
        for row in pool.map(lambda job: evaluate(job, budget), batch):
            print(json.dumps(row, ensure_ascii=False), file=log, flush=True)
            print(row["key"], row["status"], flush=True)


if __name__ == "__main__":
    if sys.argv[1:] not in (["--live", "profile"], ["--live", "voice"], ["--live", "strict"]):
        raise SystemExit("Requires --live profile, voice or strict")
    run(sys.argv[2])
