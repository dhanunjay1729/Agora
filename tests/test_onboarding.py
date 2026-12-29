import pytest

from evaluation.onboarding.select_turns import first_paragraphs, select


def test_pilot_standalone_and_inline_labels():
    transcript = (
        "Moderator\nQuestion\nElon Musk\nAnswer\nUncertain continuation\nElon Musk\nModerator"
    )
    assert list(first_paragraphs(transcript, ("Elon Musk",))) == [(3, "Answer")]
    inline = "EVANS: Question\nMUSK: Reply\nELON MUSK: More\nOTHER: End"
    assert list(first_paragraphs(inline, ("MUSK:", "ELON MUSK:"))) == [(2, "Reply"), (3, "More")]


def test_pilot_rejects_missing_sources():
    with pytest.raises(ValueError, match="Missing pilot sources"):
        select([])
