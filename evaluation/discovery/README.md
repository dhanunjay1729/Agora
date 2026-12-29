# 6.6.9 · Discovery and attribution checks

The previous experiment ranked passages in manually selected documents.
Readability alone cannot establish a speaker. Separate question planning,
URL selection and speaker evidence before indexing. Background reading includes
[STORM](https://aclanthology.org/2024.naacl-long.347/),
[Parallel source policies](https://docs.parallel.ai/resources/source-policy)
and [Article structured data](https://developers.google.com/search/docs/appearance/structured-data/article).

Run `.venv/bin/python -m evaluation.discovery.check` with the saved private
snapshots. The original 20 URLs are a development set. The three manually
selected transcripts supplied 329 label-line references. The generic parser
matched all 329 and added no extra lines. This measures agreement with the
conservative first-paragraph rule, not full coverage of speech.

A separate live [episode directory](https://lexfridman.com/ai) crawl used
six selected guest names present in the archive, seven transcript pages and
the index. Against expected guest URLs there were 7 matching pairs and 41
negative controls. Earlier versions mistook episode titles for speech.
The final version passed all 48 checks, including the index. The two new
Musk episodes supplied 479 excerpts matching the publisher's explicit HTML
speaker segments. This is one publisher and does not verify audio or identity.
Tesla robots retrieval returned 403. No Tesla essays were imported.

The experimental Musk collection grew from 3 to 5 documents and from
13,185 to 30,655 selected words. Eight original paragraph targets were
rechecked on the expanded corpus. BM25 retrieved 5/8 at three, dense 7/8
and hybrid 6/8, down from 6, 8 and 7 respectively. Dense ranks were
1, 1, 3, 3, 1, 1, 1, 5. Alternative supporting passages are not graded.
No model, search API or trusted corpus changes were needed for this run.
