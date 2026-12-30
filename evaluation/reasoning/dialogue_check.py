"""Reviewer-only replay of both saved Socrates drafts for each dilemma."""

import json
import sys

from agora.ask import validate_draft
from evaluation.memory.generation_compare import Budget, Meter
from evaluation.reasoning.dilemmas import LOG, jobs


class DialogueReviewer:
    """Experimental only. The extra instruction failed the attribution control."""

    def __init__(self, provider):
        self.provider = provider

    def generate(self, *, system, data):
        passages = json.loads(data)["passages"]
        if any(p["attribution"] == "source account" for p in passages.values()):
            system += """
For dialogue, trace who says each sentence. A named speaker may be replying to a
different speaker in the same passage. A name on a short reply or closing question
does not identify the speaker of the intervening explanation. Mark a named
attribution unsupported if the cited text leaves that speaker ambiguous."""
        return self.provider.generate(system=system, data=data)


def replay():
    requests = {key: req for key, _, req, _ in jobs() if key.startswith("socrates-")}
    budget = Budget(cap=15_000_000, max_calls=6)
    with LOG.with_suffix(".review.jsonl").open("x") as output:
        for row in map(json.loads, LOG.read_text().splitlines()):
            if row["key"] not in requests:
                continue
            calls = []
            request = requests[row["key"]]
            if request["question"] != row["question"]:
                raise ValueError("Question changed")
            for ref, passage in row["result"]["sources"].items():
                if request["evidence"][ref]["text"] != passage["text"]:
                    raise ValueError("Evidence changed")
            result = validate_draft(
                request, row["draft"], DialogueReviewer(Meter(budget, "review", calls))
            )
            record = dict(
                key=row["key"],
                mode=row["mode"],
                before=row["result"]["status"],
                after=result["status"],
                calls=calls,
            )
            print(json.dumps(record), file=output, flush=True)
            print(record["key"], record["mode"], record["before"], record["after"])


if __name__ == "__main__" and sys.argv[1:] == ["--live"]:
    replay()
