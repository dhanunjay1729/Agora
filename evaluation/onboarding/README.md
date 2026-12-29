# 6.6.8 · Elon Musk onboarding pilot

The generic planner issued three Parallel Fast + Luna requests for writings,
lectures and interview transcripts. Ledger tickets 1406–1408 settled for
$0.00110895 total. The 11 seed URLs and 9 expansions took 88 seconds including
search. Six pages failed (four robots denials, one HTTP 403 and one cross-host
redirect). Four pages passed generic checks but were an event named after Musk,
two unrelated events and a podcast index. All three useful transcripts came
from the ten pages marked for inspection. No accessible original writing was
identified. None of the material is approved.

## Assisted run

The pilot manually selected Cheeky Pint episode 21, the June 2014 CNBC interview
and a third-party G20 transcript. The speaker labels were not checked against
recordings. The pilot keeps only the first paragraph directly associated with
each selected label. This loses continuations and context. It does not validate
all speaker boundaries. The paragraph number in search maps to the one-based
label line via label_lines[paragraph - 1] in selected.json.

The three sources contributed 285, 38 and 6 labeled excerpts respectively.
13,185 words yielded 335 passages and 328 unique embeddings. Initial indexing
took 36.51 s. A second sync encoded nothing. This is a narrow, uneven collection,
unsuitable for personality simulation.

## Reproduce from private local artifacts

```bash
.venv/bin/python -m evaluation.onboarding.select_turns .data/musk668
.venv/bin/agora experiment sync --collection musk --input .data/musk668/selected.json
.venv/bin/python -m evaluation.onboarding.benchmark
.venv/bin/agora experiment search --collection musk --method dense "Why open source patents?"
```

The eight prompts target paragraphs picked by reading the excerpts before
running the rankings. These measure known-passage recovery only. Another
passage may also be relevant. No independent speaker or answer grading occurred.

| Search | First | Top three |
| --- | ---: | ---: |
| BM25 | 5/8 | 6/8 |
| Dense E5 | 7/8 | 8/8 |
| Hybrid | 6/8 | 7/8 |

The reusable rocket prompt put CNBC paragraph 2 third with E5 and outside the
top three with fusion. Check rankings.json for all 24 ranked result sets.
Next, test speaker-boundary extraction and source relevance before expanding
the library. Keep 6.6.6 approval deferred.
