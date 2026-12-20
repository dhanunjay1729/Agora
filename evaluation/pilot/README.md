# Five-person retrieval pilot

The primary measure is Hit@3. Would at least one of the three passages Agora
normally shows give a reader concrete evidence toward an answer? Hit@1 checks
the first result. Precision@3 counts the fraction of all three slots that help.
Each question has equal weight. See [scores](report.json) and [rankings](runs.json).

## Method

1. Write ten questions per person before running search. These are author-created
   development questions informed by catalogue topics, not sampled traffic or
   a held-out test. No generative model answers the questions during retrieval.
2. Apply the CLI's personality and translation scope. Run BM25 and E5 with the
   same depth of ten as production hybrid search, then fuse those lists via RRF.
3. Pool the first three of each list per question. Deduplicate by chunk ID and
   shuffle deterministically without exposing method or rank to annotators.
   The 450 slots yielded 306 unique pairs. Source IDs can still be inferred from
   content. Three lightweight agents extracted candidate evidence separately
   for the classics, science/engineering and Graham. The primary assistant reviewed
   summaries and spot-checked passages, including ambiguous cases, to assign
   binary labels. These are provisional AI judgments without independent human
   validation or inter-annotator agreement.
4. Count a passage if it provides a concrete part of an answer by itself.
   Reject topical overlap, a restatement of the question or a conflicting
   speaker's view presented as the target's. For example, merely saying that
   tokenization hurts arithmetic does not explain how. A useful passage can
   still be insufficient for a complete answer. Positive labels include short
   paraphrases. No unjudged passage is scored as negative.
5. After scoring, inspect the source texts for all six shared failures.
   [Additional evidence](misses.tsv) is diagnostic, selected after observing
   failures and excluded from the scored pool. Never infer corpus recall or
   unanswerability from the absence of a hit.

[TREC's pooling protocol](https://trec.nist.gov/pubs/trec33/papers/overview_33.pdf#page=4)
and [Arabzadeh et al. on shallow pools](https://arxiv.org/abs/2109.00062)
motivate judging a union of results. Matching pool depth to the reported cutoff
ensures complete coverage of displayed results for these three methods, even if
all of them overlook the same evidence. Adding another method requires judging
any new top-three results before comparison. The pilot does not measure latency,
alternative encoders, generation quality or abstention.

## Reproduce from the repository root

```bash
.venv/bin/python -m agora.pilot
.venv/bin/python -m agora.pilot --rerun
.venv/bin/python -m agora.pilot --blind .data/review.tsv
```

The first command scores saved rankings without loading a model. The others
require the matching local E5 index and model. They check questions, scoped
chunk fingerprints, model version and ordered results against the snapshot.
The last command writes a new local review file with question ID, chunk ID,
question and passage. Keep that text out of Git. If the snapshot differs,
review changed passages and labels before publishing another benchmark.
