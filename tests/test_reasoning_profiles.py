import pytest

from evaluation.reasoning.extract import evidence


def test_evidence_integrity():
    rows = {
        n: dict(
            id=n,
            person_id="socrates",
            personality="Socrates",
            author="Plato",
            speaker=None,
            source_id="meno",
            paragraph=1,
            word_start=n,
            word_end=n + 2,
            text=f"passage {n}",
            title="Meno",
            url="test",
            kind="book",
        )
        for n in (1, 2, 4)
    }
    anchors = [(1, "passage"), (4, "passage")]
    refs = evidence("socrates", anchors, rows)
    assert all(r["author"] == "Plato" and r["attribution"] == "source account" for r in refs)
    with pytest.raises(ValueError, match="Repeated"):
        evidence("socrates", [(1, "passage"), (2, "passage")], rows)
    with pytest.raises(ValueError, match="Wrong person"):
        evidence("graham", anchors, rows)
    with pytest.raises(ValueError, match="Stale"):
        evidence("socrates", [(1, "missing")], rows)
    with pytest.raises(ValueError, match="two passages"):
        evidence("socrates", anchors[:1], rows)
    rows[4]["text"] = rows[1]["text"]
    with pytest.raises(ValueError, match="Repeated"):
        evidence("socrates", anchors, rows)


def test_saved_profiles():
    import json

    from evaluation.reasoning.extract import ANCHORS
    from evaluation.reasoning.profiles import OUTPUT, compile_profiles

    saved = json.loads(OUTPUT.read_text())
    support = {}
    assert len(saved) == 5
    for person, patterns in saved.items():
        support[person] = {}
        assert len(patterns) == 2
        for key, pattern in patterns.items():
            refs = pattern["evidence"]
            support[person][key] = refs
            assert pattern["kind"] == "interpretation"
            assert [(r["passage"], r["anchor"]) for r in refs] == ANCHORS[person][key]
            assert len({r["fingerprint"] for r in refs}) >= 2
            assert all(r["url"].startswith("https://") for r in refs)
            if person == "socrates":
                assert all(r["author"] == "Plato" for r in refs)
    assert compile_profiles(support) == saved
    support["tyson"].pop("analogy")
    with pytest.raises(ValueError, match="Pattern coverage"):
        compile_profiles(support)
    support.pop("tyson")
    with pytest.raises(ValueError, match="Person coverage"):
        compile_profiles(support)
