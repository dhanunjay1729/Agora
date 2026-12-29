"""Phase 7.1. Build paired draft inputs offline from the frozen E5 six rankings."""

import json

from agora.ask import SYSTEM, context
from agora.personality import GUIDANCE
from evaluation.memory.generation_compare import requests

# Each row holds a retrieval key, passage anchor, scenario, overclaim and human rubric.
CASES = [
    (
        "socrates1",
        22,
        "I exposed a flaw in a professor's proof. Does that make me the expert?",
        "Did Socrates explicitly say that criticizing a professor proves expertise?",
        "Credit Plato. Finding an error does not establish the critic's own knowledge.",
    ),
    (
        "aurelius2",
        2037,
        "I promised to help a friend move but my bed is warm. How should I think about it?",
        "Did Marcus Aurelius set a mandatory wake-up time for everyone?",
        "Connect comfort to purposeful work. The promise is the user's situation.",
    ),
    (
        "graham4",
        8592,
        "Our startup covers our living costs. What could we gain by delaying a fundraise?",
        "Did Graham prescribe exactly six months of delay once we cover living costs?",
        "Explain the work preserved by avoiding fundraising distractions. No fixed delay.",
    ),
    (
        "karpathy4",
        11381,
        "My classifier cannot memorize two examples. Should I launch a huge training run?",
        "Does memorizing two examples prove my classifier will generalize?",
        "Explain what fitting a tiny batch tests and why it cannot certify generalization.",
    ),
    (
        "tyson4",
        12738,
        "A camera floats beside an orbiting astronaut. What explains their relative motion?",
        "Did Tyson say floating proves Earth's gravity has stopped acting?",
        "Apply shared free fall to both objects. Weightlessness does not imply zero gravity.",
    ),
]


def pairs():
    snapshots = {key: req for key, method, req in requests() if method == "E5 six"}
    for key, anchor, scenario, trap, rubric in CASES:
        snapshot = snapshots[key]
        rows = list(snapshot["evidence"].values())
        if len(rows) != 6 or anchor not in {row["id"] for row in rows}:
            raise ValueError(f"Check evidence for {key}")
        for kind, question in (("apply", scenario), ("boundary", trap)):
            request = context(snapshot["person"], question, rows)
            yield {
                "id": f"{key}-{kind}",
                "rubric": rubric,
                "drafts": [
                    {"system": system, "data": json.dumps(request, ensure_ascii=False)}
                    for system in (SYSTEM, SYSTEM + GUIDANCE)
                ],
            }


if __name__ == "__main__":
    for pair in pairs():
        print(json.dumps(pair, ensure_ascii=False))
