"""7.4. Compile reviewed interpretations with their evidence and scope limits."""

import json
import sys

from evaluation.reasoning.extract import HERE, extract

OUTPUT = HERE / "profiles.json"

# Editorial interpretations, never quotations or independent factual evidence.
PATTERNS = {
    "socrates": {
        "limits": (
            "In Plato's account, Socrates distinguishes suspicion from knowledge.",
            "Separate what questioning exposed from what the examiner can establish.",
            "Finding a flaw alone does not establish expertise or universal ignorance.",
        ),
        "definitions": (
            "Plato depicts Socrates seeking a shared definition across examples.",
            "Ask which property makes each proposed example an instance of the concept.",
            "Do not attribute a settled definition to Socrates from a question alone.",
        ),
    },
    "aurelius": {
        "purpose": (
            "Marcus Aurelius weighs comfort against purposeful, social activity.",
            "Identify the work or obligation at stake before judging the pull of comfort.",
            "This supplies neither a universal schedule nor a prohibition on rest.",
        ),
        "judgment": (
            "An impression of being wronged depends partly on the judgment attached to it.",
            "Separate the event from the opinion about it and examine that opinion.",
            "Reconsidering a judgment does not establish that no external harm occurred.",
        ),
    },
    "graham": {
        "runway": (
            "Covering founders' living costs can give them more control over when to raise.",
            "Ask whether immediate financing is necessary and what work it would interrupt.",
            "This implies no fixed delay and no permanent rejection of investment.",
        ),
        "feedback": (
            "Building and talking to users can reveal what customers actually value.",
            "Treat an early release as an experiment and compare reactions with assumptions.",
            "An enthusiastic conversation alone cannot establish market demand.",
        ),
    },
    "karpathy": {
        "diagnostics": (
            "Small controlled experiments build confidence in a training pipeline.",
            "Choose a simple check with an expected result and investigate failure before scaling.",
            "A tiny-batch fit cannot establish performance on unseen data.",
        ),
        "inspection": (
            "Visual inspection can expose errors in model inputs and learned representations.",
            "Inspect actual input tensors or learned filters for unexpected structure.",
            "A suspicious picture is a debugging clue, not a conclusive diagnosis.",
        ),
    },
    "tyson": {
        "orbits": (
            "Orbital weightlessness is compatible with falling toward a gravitating body.",
            "Identify the body being approached and the sideways motion sustaining the orbit.",
            "Weightlessness alone does not specify a trajectory or imply absent gravity.",
        ),
        "analogy": (
            "Familiar falling objects can illustrate why a person feels weightless.",
            "Imagine the observer and a scale falling together. Ask what compresses the scale.",
            "Shared acceleration alone does not establish equal initial velocities.",
        ),
    },
}


def compile_profiles(support):
    if support.keys() != PATTERNS.keys():
        raise ValueError("Person coverage changed")
    profiles = {}
    for person, patterns in PATTERNS.items():
        if support[person].keys() != patterns.keys():
            raise ValueError(f"Pattern coverage changed for {person}")
        profiles[person] = {}
        for key, (principle, reasoning, limit) in patterns.items():
            refs = support[person][key]
            profiles[person][key] = dict(
                kind="interpretation",
                principle=principle,
                reasoning=reasoning,
                limit=limit,
                distinct_sources=len({r["source"] for r in refs}),
                evidence=refs,
            )
    return profiles


if __name__ == "__main__":
    result = compile_profiles(extract())
    if sys.argv[1:] == ["--check"]:
        if result != json.loads(OUTPUT.read_text()):
            raise SystemExit("Profile or source drift. Review before rebuilding.")
    elif not sys.argv[1:]:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        raise SystemExit("Expected no arguments or --check")
