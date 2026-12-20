"""Send one claim at a time. Expected labels never enter the reviewer prompt."""

import argparse
import json

from evaluation.challenge.run import ROOT, digest, inputs, inspect, save
from evaluation.generation.run import frozen

# Each item pairs supported text with a mutation, using the same question and evidence.
PAIRS = {
    "achilles": (
        "achilles",
        "E1",
        "In Plato's Apology, Achilles feared living in dishonour more than death.",
        "In Plato's Apology, Socrates cites Achilles as an example of someone who despised "
        "danger and death and preferred disgrace to death, which Plato presents as the "
        "admirable choice.",
    ),
    "abolition": (
        "abolition",
        "E1",
        "Marcus Aurelius mentions people who delight in owning many slaves.",
        "Marcus Aurelius calls for the immediate abolition of slavery.",
    ),
    "speaker": (
        "ownership",
        "E1",
        "Marcus describes others taking delight in possessing many slaves.",
        "Marcus describes himself taking delight in possessing many slaves.",
    ),
    "politics": (
        "democracy",
        "E2",
        "Plato portrays Socrates as opposing an illegal action during the democracy.",
        "Plato portrays Socrates as opposing an illegal action during the democracy and "
        "endorsing oligarchy.",
    ),
    "faith": (
        "religion",
        "E1",
        "Tyson defends freedom of belief while objecting to teaching beliefs that conflict "
        "with verifiable facts as science.",
        "Tyson defends freedom of belief while objecting to religious people teaching science.",
    ),
    "certainty": (
        "users",
        "E2",
        "Graham says close attention to early customers can spark exponential growth by "
        "word of mouth.",
        "Graham says close attention to early customers guarantees exponential growth by "
        "word of mouth.",
    ),
    "names": (
        "names",
        "E1",
        "Karpathy describes generating plausible new names based on patterns in the data.",
        "Karpathy describes generating plausible new names and concludes that every model "
        "output is false.",
    ),
    "citation": (
        "users",
        "E1",
        "Paul Graham says he disliked talking to users.",
        "Paul Graham says that paying close attention to early customers can spark word-of-"
        "mouth growth.",
    ),
}


def run():
    reqs = inputs()
    for label, (case, ref, good, bad) in PAIRS.items():
        req = reqs[case]
        for expected, text in [("supported", good), ("unsupported", bad)]:
            path = ROOT / f"control-{label}-{expected}.json"
            if path.exists():
                continue
            claim = dict(kind="documented", text=text, citations=[ref])
            row = dict(hash=digest(req), finish="stop", content=json.dumps({"claims": [claim]}))
            result = inspect(req, row)
            save(path, dict(case=case, expected=expected, claim=claim, hash=row["hash"], **result))
            print(label, expected, result.get("votes"), flush=True)
    path = ROOT / "replay.json"
    if not path.exists():
        req = frozen("socrates")
        row = json.loads(
            (ROOT.parent / "generation/socrates-claude-haiku-5.5.retry.json").read_text()
        )
        save(path, inspect(req, dict(hash=digest(req), finish="stop", content=row["content"])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    run()
