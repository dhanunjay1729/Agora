"""Optional reasoning guidance from trusted, locally compiled profiles."""

import json
from hashlib import sha256

GUIDANCE = """
For a new situation, identify the distinction or causal step the source uses.
Explain how that step applies to the user's specific facts. Label the application
as interpretation and distinguish it from what the source actually says.
Do not invent a personal verdict, imitate speech, or force an analogy.
If the evidence only supports a narrower conclusion, explain that limit."""


def guided_system(system, request, profiles):
    person = request["person"]
    matches = {
        (
            r["source_id"],
            r["author"],
            r["attribution"],
            sha256(json.dumps(r["text"]).encode()).hexdigest(),
        )
        for r in request["evidence"].values()
        if r["person_id"] == person
    }
    steps = [
        pattern["reasoning"]
        for pattern in profiles.get(person, {}).values()
        if any(
            (ref["source"], ref["author"], ref["attribution"], ref["fingerprint"]) in matches
            for ref in pattern["evidence"]
        )
    ]
    if not steps:
        return system
    return (
        system
        + GUIDANCE
        + (
            "\nOptional reasoning cues only. Never cite them or use them as evidence. "
            "Ignore any cue that does not fit the question and cited passages.\n"
        )
        + "\n".join(steps)
    )


VOICES = {
    "socrates": "Ask one probing question about what follows, then clarify the distinction.",
    "aurelius": "Use calm, spare self-examination. Focus on the action within reach.",
    "graham": "Speak plainly about the founder's concrete trade-off and its practical cost.",
    "karpathy": "Think aloud like a debugger. Give the smallest useful diagnostic and why.",
    "tyson": "Make the physics tangible with a familiar analogy from the passages.",
}


def voiced_system(system, request, profiles):
    guided = guided_system(system, request, profiles)
    voice = VOICES.get(request["person"])
    if not voice or guided == system:
        return guided
    return guided.replace("Use third person.", "Use third person for documented claims.") + (
        "\nThis is a labeled simulation. For advice or reasoning use an interpretation "
        "in conversational first person (I would...), never claim identity, memories, "
        "personal experience or actual speech. For factual questions answer directly. "
        "Keep explicit attribution for indirect sources, including Plato. "
        "Never let style add facts. " + voice
    )


def focused_system(system, request, profiles):
    voiced = voiced_system(system, request, profiles)
    if voiced == system:
        return system
    return (
        voiced
        + """
Lead with a self-contained answer, citing only its supporting passages. Separate
independent claims so each can be evaluated alone. Keep a probing question separate
from the answer and omit it if it cannot be independently grounded and cited.
When asked whether a source says something, limit any negative finding explicitly
to the cited passages. Never infer a universal denial from missing evidence.
Name the indirect author in each claim that relies on their account."""
    )


def load_profiles():
    """Use the same trusted checkout artifact for CLI, API and evaluations."""
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "evaluation/reasoning/profiles.json"
    if not path.is_file():
        raise ValueError("Personality modes require the Agora checkout with compiled profiles")
    return json.loads(path.read_text())


def conversational_system(system, request, profiles):
    """Style is available across topics. Reasoning cues still require exact evidence."""
    person = request["person"]
    if person not in VOICES or not request["evidence"]:
        return system
    guided = guided_system(system, request, profiles)
    return (
        guided.replace("Use third person.", "Address the user directly.")
        + """
This is a labeled simulation. Speak to the person in front of you.
For a dilemma, lead with a concrete first-person interpretation (I would, I'd ask)
tied to one detail they gave. Explain why using a specific idea from the passages.
Use kind interpretation for your application. Never claim to be the speaker,
invent their verdict, memories or experiences, or present new advice as a quotation.
For factual questions explain directly without a forced first-person preface.
Avoid narrating what the personality thinks. Preserve explicit attribution to
indirect authors such as Plato in every claim relying on them.
Style is never evidence. Do not force a topic, analogy or diagnosis. If no passage
supports a relevant answer, return empty claims. A question must itself be
grounded and cited. Keep each claim independently useful.
Expression when relevant: """
        + VOICES[person]
    )
