import pytest

from agora.retrieval import search, tokenize


def rows(*passages):
    return [{"id": i, "text": passage} for i, passage in enumerate(passages, 1)]


def test_bm25_ranks_relevant_evidence_and_exposes_matches():
    corpus = rows(
        "The oracle at Delphi was asked about wisdom.",
        "Ships carry food across the sea.",
        "The oracle answered the question.",
        "A horse runs across a field.",
        "Examine your life and your beliefs.",
    )
    results = search(corpus, "What did the oracle at Delphi say?", limit=2)
    assert [r["id"] for r in results] == [1, 3]
    assert results[0]["score"] > results[1]["score"]
    assert results[0]["matched_terms"] == ["delphi", "oracle"]


def test_zero_or_negative_scores_still_return_real_matches_in_small_corpus():
    result = search(rows("wisdom wisdom"), "wisdom")
    assert len(result) == 1
    assert result[0]["id"] == 1


def test_ties_are_stable_and_unmatched_chunks_are_excluded():
    corpus = [{"id": 8, "text": "fear death"}, {"id": 2, "text": "fear death"}]
    assert [r["id"] for r in search(corpus, "death")] == [2, 8]
    assert search(corpus, "mortality") == []


@pytest.mark.parametrize("query", ["", "?!", "what is the", "quantumcomputing"])
def test_empty_stopword_and_unseen_queries_have_no_results(query):
    assert search(rows("wisdom and truth"), query) == []


def test_tokenization_keeps_counts_and_normalizes_case_and_apostrophes():
    assert tokenize("WISDOM, wisdom! Socrates’s life.") == [
        "wisdom",
        "wisdom",
        "socrates's",
        "life",
    ]
    assert search([], "wisdom") == []
    assert search(rows("the and"), "wisdom") == []
    with pytest.raises(ValueError):
        search(rows("wisdom"), "wisdom", limit=0)
