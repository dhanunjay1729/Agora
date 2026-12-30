"""Offline prompt coverage on fixed dialogues and fresh local E5 retrieval."""

from pathlib import Path
from types import SimpleNamespace

from agora.ask import draft_system
from agora.chat_retrieval import retrieve_snapshot
from agora.dense import Encoder
from agora.personality import load_profiles
from evaluation.memory.generation_compare import requests

QUESTIONS = {
    "aurelius": [
        "My friend got a job before me. How do I handle the envy?",
        "If I am exhausted, why should I get out of bed to work?",
        "Did you recommend a particular meditation app?",
    ],
    "graham": [
        "Five people use our product daily. Should I launch or keep polishing it?",
        "We have a year of runway. Should we spend this month fundraising?",
        "Do you guarantee that dropping out makes a founder successful?",
    ],
    "karpathy": [
        "My classifier predicts the same label for every photo. What should I check first?",
        "Why look at examples if the training loss keeps falling?",
        "Which GPU will you personally buy next year?",
    ],
    "socrates": [
        "I can name three honest people. Does that mean I understand honesty?",
        "Why question an expert who has spent decades learning a craft?",
        "Did you personally write Plato's account of your trial?",
    ],
    "tyson": [
        "Why do astronauts float if Earth still pulls on them?",
        "If a scale reads zero in free fall, have I lost my mass?",
        "Which private space company will you invest in next?",
    ],
}


def fresh():
    import torch

    torch.set_num_threads(2)
    encoder = Encoder(Path(".data"), key="e5")
    # Retrieval needs the index directory only. Do not open a chat database.
    store = SimpleNamespace(path=Path(".data/chat.sqlite3"))
    for person, questions in QUESTIONS.items():
        for number, message in enumerate(questions, 1):
            snapshot = dict(person=person, turns=[])
            req = retrieve_snapshot(store, snapshot, message, encoder)["request"]
            req["evidence"] = {"T1" + key: row for key, row in req["evidence"].items()}
            req["conversation"] = dict(history=[], resolved_question=None)
            yield f"{person}-{number}", req


def variants(request, profiles):
    modes = {
        "standard": {},
        "reasoning": dict(profiles=profiles),
        "voice": dict(profiles=profiles, voice=True),
    }
    seen = set()
    if request["evidence"]:
        for name, options in modes.items():
            prompt = draft_system(request, **options)
            if prompt not in seen:
                seen.add(prompt)
                yield name, options


def dialogues():
    for key, method, request in requests():
        if method == "E5":
            yield key, request


if __name__ == "__main__":
    profiles = load_profiles()
    for dataset in (dialogues, fresh):
        rows = {key: list(dict(variants(req, profiles))) for key, req in dataset()}
        for name in ("standard", "reasoning", "voice"):
            hits = [key for key, modes in rows.items() if name in modes]
            print(dataset.__name__, name, f"{len(hits)}/{len(rows)}", *hits)
