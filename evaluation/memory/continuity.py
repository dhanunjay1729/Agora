"""Probe the production resolver boundary without using a chat database or paid calls."""

import json
from pathlib import Path

from agora.chat_answer import recent
from agora.resolver import SYSTEM, prompt

CASES = json.loads(Path(__file__).with_suffix(".json").read_text())


def history_for(pairs):
    return recent(
        [
            dict(
                user_message=user,
                status="answered" if reply else "insufficient",
                claims=[dict(kind="interpretation", text=reply)] if reply else [],
            )
            for user, reply in pairs
        ]
    )


def baseline(history, message):
    reply = " ".join(c["text"] for c in history[-1]["assistant"])
    return SYSTEM, dict(history=[t["user"] for t in history], reply=reply, message=message)


def missing(build):
    """Missing literal anchors diagnose information loss, not resolver accuracy."""
    return [
        person
        for person, action, anchor, message, *pairs in CASES
        if action == "reply"
        and anchor not in json.dumps(build(history_for(pairs), message)[1]).lower()
    ]


if __name__ == "__main__":
    print("Missing reply anchors before:", missing(baseline))
    print("Missing reply anchors after:", missing(prompt))
