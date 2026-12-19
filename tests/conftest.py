import pytest

from agora.ingest import APOLOGY


@pytest.fixture
def edition_bytes() -> bytes:
    """Synthetic complete edition: tests need neither network access nor the real book."""
    paragraphs = [
        APOLOGY.start + ": I will tell you the truth.",
        "The oracle was asked whether anyone was wiser than Socrates.",
        "An unexamined life is not worth living.",
        "Why fear death when its nature is unknown?",
        "A neutral synthetic passage for validating extraction. " * 650,
        APOLOGY.end,
    ]
    text = (
        "Title: Apology\nAuthor: Plato\nTranslator: Benjamin Jowett\n[eBook #1656]\n"
        "*** START OF THE PROJECT GUTENBERG EBOOK APOLOGY ***\n"
        "Translator introduction: exclude this editorial material.\n\n"
        + "\n\n".join(paragraphs)
        + "\n*** END OF THE PROJECT GUTENBERG EBOOK APOLOGY ***\n"
        "License material: retain in raw file, exclude from search."
    )
    return text.encode("utf-8")
