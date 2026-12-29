import json

import pytest

from agora.correspondence import FRONTO, MARCUS, Archive, classify, evidence_role, process


def sample(heading, body="To my master."):
    return (
        f'<html><h1>{heading}</h1><div class="passage-body"><p>{body}</p>'
        '<p>First<sup>1</sup> paragraph</p></div><div class="footnotes">Unrelated</div>'
        '<div class="passage-body"><p>Second section</p></div></html>'
    ).encode()


def test_index_binds_by_link_and_rejects_duplicates():
    parser = Archive()
    row = f'<a href="/fronto/3"><div>Letter III</div><div>{MARCUS} → {FRONTO}</div><p>...</p></a>'
    parser.feed('<a href="/ru/fronto/3">translation</a>' + row)
    assert parser.entries == {3: ("III", MARCUS, FRONTO)}
    with pytest.raises(ValueError, match="Ambiguous"):
        parser.feed(row)


def test_role_depends_on_direction():
    assert evidence_role(MARCUS, MARCUS, FRONTO) == "direct"
    assert evidence_role(MARCUS, FRONTO, MARCUS) == "contextual"
    assert evidence_role(MARCUS, FRONTO, "Lucius Verus") == "other"
    assert evidence_role(MARCUS, FRONTO, "") == "uncertain"
    assert evidence_role(MARCUS, MARCUS, MARCUS) == "uncertain"


def test_sections_and_conflicts():
    title = f"Letter III: {MARCUS} to {FRONTO}"
    entry = ("III", MARCUS, FRONTO)
    row = classify(sample(title), entry)
    assert row["role"] == "direct" and row["sections"] == 2
    assert row["text"] == "To my master.\nFirst paragraph\nSecond section"
    assert classify(sample(title), ("II", MARCUS, FRONTO))["role"] == "uncertain"
    assert classify(sample(title, "Fronto to his Lord."), entry)["role"] == "uncertain"
    with pytest.raises(ValueError, match="incomplete"):
        classify(sample(title)[:-7], entry)


def test_archive_fails_closed(tmp_path):
    (tmp_path / "index.html").write_text("<html>challenge</html>")
    with pytest.raises(ValueError, match="213"):
        process(tmp_path)


def test_offline_resume_and_exact_duplicates(tmp_path):
    # Unique Roman labels in a synthetic manifest isolate the indexing and storage behavior.
    index = "".join(
        f'<a href="/fronto/{i}"><div>Letter {"I" * i}</div>'
        f"<div>{FRONTO} → {MARCUS}</div><p>preview</p></a>"
        for i in range(1, 214)
    )
    (tmp_path / "index.html").write_text(index)
    for i in (1, 2):
        (tmp_path / f"{i}.html").write_bytes(
            sample(f"Letter {'I' * i}: {FRONTO} to {MARCUS}", "To my Lord.")
        )
    summary = process(tmp_path)
    assert summary["roles"] == {"contextual": 2, "failed": 211}
    rows = json.loads((tmp_path / "letters.json").read_text())["letters"]
    assert rows[1]["duplicate_of"] == 1
    assert not any(r["approved"] for r in rows)


def test_generic_discovery_does_not_trust_a_letter_heading():
    from agora.discovery import stage

    raw = sample(f"Letter III: {MARCUS} to {FRONTO}", "word " * 120)
    row = stage(["https://example.org/3"], lambda url: (raw, "text/html"))[0]
    assert row["status"] == "inspect"
    assert "verify_correspondents" in row["flags"]
