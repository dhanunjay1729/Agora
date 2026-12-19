from unittest.mock import patch

import pytest

from agora.ingest import APOLOGY, MAX_DOWNLOAD_BYTES, download, extract_paragraphs, make_chunks


def test_extraction_removes_editorial_text_and_license_but_keeps_work(edition_bytes):
    paragraphs = extract_paragraphs(edition_bytes)
    assert len(paragraphs) == 6
    assert paragraphs[0].startswith(APOLOGY.start)
    assert paragraphs[-1] == APOLOGY.end
    assert "editorial material" not in " ".join(paragraphs)
    assert "License material" not in " ".join(paragraphs)
    assert extract_paragraphs(b"\xef\xbb\xbf" + edition_bytes.replace(b"\n", b"\r\n")) == paragraphs


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b"Author: Plato", b"Author: Someone else"),
        (b"Translator: Benjamin Jowett", b"Translator: Someone else"),
        (b"[eBook #1656]", b"[eBook #999]"),
        (b"*** END OF THE PROJECT GUTENBERG", b"BROKEN"),
        (APOLOGY.end.encode(), b"Missing ending"),
    ],
)
def test_rejects_wrong_or_truncated_edition(edition_bytes, old, new):
    with pytest.raises(ValueError):
        extract_paragraphs(edition_bytes.replace(old, new))


def test_rejects_repeated_boundary_and_short_work(edition_bytes):
    with pytest.raises(ValueError, match="ambiguous"):
        extract_paragraphs(edition_bytes.replace(b"Why fear death", APOLOGY.start.encode()))
    raw = edition_bytes.replace(
        b"A neutral synthetic passage for validating extraction. " * 650, b"x"
    )
    with pytest.raises(ValueError, match="incomplete"):
        extract_paragraphs(raw)


def test_word_windows_preserve_every_word_and_traceable_offsets():
    words = [f"word{i}" for i in range(23)]
    chunks = make_chunks(["short paragraph", " ".join(words)], max_words=10, overlap=3)
    assert chunks[0].text == "short paragraph"
    windows = chunks[1:]
    assert [(c.word_start, c.word_end) for c in windows] == [(0, 10), (7, 17), (14, 23)]
    covered = set()
    for chunk in windows:
        assert chunk.paragraph == 2
        assert chunk.text.split() == words[chunk.word_start : chunk.word_end]
        covered.update(range(chunk.word_start, chunk.word_end))
    assert covered == set(range(len(words)))


@pytest.mark.parametrize(("size", "overlap"), [(0, 0), (10, 10), (10, -1)])
def test_invalid_window_settings(size, overlap):
    with pytest.raises(ValueError):
        make_chunks(["text"], size, overlap)


def test_download_rejects_oversized_source():
    with patch("agora.ingest.urlopen") as opener:
        opener.return_value.__enter__.return_value.read.return_value = b"x" * (
            MAX_DOWNLOAD_BYTES + 1
        )
        with pytest.raises(ValueError, match="download limit"):
            download(APOLOGY)
