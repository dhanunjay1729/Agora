"""Replay stored decisions through chat retrieval with synthetic history and no live calls."""

import json
from contextlib import closing
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from agora.chat import ChatStore
from agora.chat_answer import respond
from agora.dense import Encoder
from agora.pilot import DATA, questions
from evaluation.memory.luna import HERE, payload, probes, records


class Replay:
    def __init__(self, expected, result):
        self.expected = expected
        self.result = result
        self.called = False

    def generate(self, *, system, data):
        if self.called:
            raise ValueError("Unexpected repeated call")
        self.called = True
        sent = json.loads(data)
        if self.result is None:
            ids = [r["id"] for r in sent["evidence"].values()]
            if self.expected is not None and ids != self.expected:
                raise ValueError("Retrieval drift")
            if self.expected is None and sent["conversation"]["history"]:
                raise ValueError("Standalone question retained old context")
            return {"claims": []}
        if sent != self.expected:
            raise ValueError("Resolver inputs changed")
        return self.result


def run():
    encoder = Encoder(DATA, key="e5")
    expected = json.loads((HERE / "luna-results.json").read_text())["top3"]
    people = {q["id"]: q["person"] for q in questions()}
    people.update(p1="karpathy", p2="socrates", p3="socrates", p4="graham", p5="tyson")
    timings = []
    clarified = 0
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "agora.db").symlink_to((DATA / "agora.db").resolve())
        store = ChatStore(root)
        for p, record in zip(probes(), records(), strict=True):
            key = p["id"]
            person = people[key]
            session = store.create(person)
            history = p["history"].split("|")
            # Seed synthetic dialogue directly. It must never become indexed evidence.
            with closing(store._connect()) as db, db:
                for i, text in enumerate(history, 1):
                    claims = [{"kind": "interpretation", "text": p["reply"], "citations": []}]
                    db.execute(
                        "INSERT INTO chat_turns VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
                        (session, i, text, text, "answered", json.dumps(claims)),
                    )
            resolve = Replay(json.loads(payload(p)), record["result"])
            draft = Replay(expected.get(key), None)
            start = perf_counter()
            result = respond(
                store,
                session,
                p["message"],
                encoder,
                draft=draft,
                reviewer=Replay(None, None),
                resolve_with=resolve,
            )
            elapsed = (perf_counter() - start) * 1000
            if not resolve.called or draft.called != (p["expected"] != "clarify"):
                raise ValueError("Unexpected provider path")
            if key in expected:
                timings.append(elapsed)
            elif p["expected"] == "clarify":
                if result["status"] != "clarify":
                    raise ValueError("Expected clarification")
                clarified += 1
            if len(store.history(session)["turns"]) != len(history) + int(draft.called):
                raise ValueError("Unexpected persistence")
    print(
        f"{len(timings)} rankings matched, {clarified} clarifications, 2 raw checks, "
        f"median local time {median(timings):.1f} ms"
    )


if __name__ == "__main__":
    run()
