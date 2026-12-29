import re
from unittest.mock import patch

import numpy as np
import pytest

from agora import chat_answer, chat_cli, chat_retrieval
from agora.chat import ChatStore
from agora.cli import main
from agora.dense import DIM, version_for


@pytest.fixture
def console(tmp_path, monkeypatch, capsys):
    class Encoder:
        version = version_for("e5")

        def __init__(self, directory, *, key):
            assert directory == tmp_path and key == "e5"

        def fits_query(self, question):
            return True

        def query(self, question):
            return np.eye(1, DIM, dtype="<f4")[0]

    def index(path, *, person, dense=False):
        assert person == "tyson" and path == tmp_path
        row = dict(
            person_id=person,
            personality="Tyson",
            author="Tyson",
            speaker=None,
            source_id="book",
            kind="book",
            id=42,
            text="A passage.",
            url="local",
        )
        if dense:
            row["embedding"] = np.eye(1, DIM, dtype="<f4").tobytes()
        return {"encoder": Encoder.version}, [row]

    monkeypatch.setattr(chat_cli, "Encoder", Encoder)
    monkeypatch.setattr(chat_retrieval, "read_index", index)
    monkeypatch.setattr(chat_answer, "read_index", index)
    monkeypatch.setattr(chat_cli, "Gateway", lambda **kw: pytest.fail("Unexpected paid route"))

    def run(args, *lines):
        with patch("builtins.input", side_effect=[*lines, EOFError()]):
            code = main(["--data-dir", str(tmp_path), "chat", *args])
        out, err = capsys.readouterr()
        return code, out, err

    return run


def test_offline_preview_and_reset(console, tmp_path):
    code, out, err = console(
        ["--person", "tyson"],
        "",
        "/help",
        "/oops",
        "Dark energy?",
        "Why?",
        "/history",
        "/new",
        "Why?",
        "/exit",
    )
    assert code == 0 and not err
    assert "Unknown command" in out and "No saved turns" in out
    assert "Search query · Dark energy? Why?" in out
    assert "Search query · Why?" in out
    ids = re.findall(r"Session (\w+)", out)
    assert len(set(ids)) == 2
    assert all(not ChatStore(tmp_path).history(key)["turns"] for key in ids)


def test_explicit_live_only(console, tmp_path):
    assert console(["--person", "tyson", "--resolve"])[0] == 1
    assert not (tmp_path / "chat.sqlite3").exists()
    for args in [["--resume", "id", "--person", "tyson"], ["--person", "tyson", "--liv"], []]:
        with pytest.raises(SystemExit):
            console(args)
    assert console(["--resume", "missing"])[0] == 1


def test_live_review_resume_sources_and_clarification(console, monkeypatch, tmp_path):
    calls = []

    class Fake:
        def __init__(self, *, luna, contract=None):
            assert luna
            self.contract = contract
            self.billing = {"charged_nano_usd": 0}

        def generate(self, *, system, data):
            calls.append(self.contract)
            self.billing["charged_nano_usd"] += 123
            if self.contract == "draft":
                return dict(claims=[dict(kind="documented", text="An answer.", citations=["T1E1"])])
            if self.contract == "review":
                return dict(checks=[dict(id=1, reason="OK", support="supported", role="answer")])
            return dict(action="clarify", question="")

    monkeypatch.setattr(chat_cli, "Gateway", Fake)
    code, out, err = console(
        ["--person", "tyson", "--live", "--resolve"], "/invalid", "Dark energy?", "Which?", "/exit"
    )
    assert code == 0 and not err and calls == ["draft", "review", None]
    assert "An answer. [T1E1]" in out and "Please rephrase" in out
    assert "0.000000246" in out and "0.000000123" in out
    key = re.search(r"Session (\w+)", out)[1]
    code, out, err = console(
        ["--resume", key],
        "/history",
        "/sources x",
        "/sources 2",
        "/sources 1",
        "Why?",
        KeyboardInterrupt(),
    )
    assert code == 0 and "Unknown chat turn" in err
    assert "An answer. [1]" in out and "Usage" in out and "Turn 1 · citation 1" in out
    assert "A passage." in out and "Search query · Dark energy? Why?" in out
    assert len(ChatStore(tmp_path).history(key)["turns"]) == 1
    assert calls == ["draft", "review", None]


def test_gateway_failure_does_not_retry_or_save(console, monkeypatch, tmp_path):
    attempts = []

    class Failing:
        def __init__(self, **kwargs):
            self.billing = {"charged_nano_usd": 0}

        def generate(self, **kwargs):
            attempts.append(1)
            raise ValueError("Failed request")

    monkeypatch.setattr(chat_cli, "Gateway", Failing)
    code, out, err = console(["--person", "tyson", "--live"], "Question?", "/history")
    assert code == 0 and attempts == [1]
    assert "outstanding hold" in err and "Failed request" in err
    assert "No saved turns." in out
    key = re.search(r"Session (\w+)", out)[1]
    assert not ChatStore(tmp_path).history(key)["turns"]


def test_simulation_is_explicit(console):
    assert console(["--person", "tyson", "--voice"])[0] == 1
    code, out, _ = console(["--person", "tyson", "--live", "--voice"], "/history", "/exit")
    assert code == 0 and "AI simulation" in out and "simulated first-person" in out
