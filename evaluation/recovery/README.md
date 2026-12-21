# Retrieval recovery on the routing questions

Run `.venv/bin/python -m evaluation.recovery.report` from the checkout root
to build `.data/recovery.html` from the local database and saved rankings.
The reader shows the actual passages. Use the Lost filter with a replacement
method to inspect regressions. No hosted model, answer rewrite or judge is used.
To recompute rankings, run `HF_HUB_OFFLINE=1 .venv/bin/python -m evaluation.recovery.run`
with the original E5 index and local MiniLM cross-encoder, then rebuild the report.

## How to interpret the counts

All 100 scoped E5 top threes matched the previous run, in order. Reference
coverage counts questions with at least one listed chunk. The 64 reference
sets are a diagnostic subset selected using earlier pilot judgments and
inspection of this corpus and rankings. They include partial evidence and
are neither exhaustive nor blind. A missed reference can have a useful
alternative. A hit does not guarantee a complete answer. The other 36
questions are unscored, including ten intentional missing-evidence prompts.
The Theaetetus is absent from the Socrates corpus. More ranking depth cannot
recover an absent book.

| Method | Slots | Hits / 64 | Gained | Lost |
|---|---:|---:|---:|---:|
| E5 | 3 | 41 | 0 | 0 |
| BM25 | 3 | 27 | 8 | 22 |
| Hybrid RRF | 3 | 41 | 7 | 7 |
| Reranked union | 3 | 44 | 12 | 9 |
| E5 | 6 | 45 | 4 | 0 |
| E5 plus adjacent chunks | up to 6 | 43 | 2 | 0 |
| E5 plus hybrid | 6 | 50 | 9 | 0 |
| E5 plus reranked union | 6 | 56 | 15 | 0 |

The expanded variants preserve E5 hits by construction. The extra evidence
can distract generation. Compare with E5 at six slots to isolate the effect
of candidate selection. The neighbor experiment tries following chunks
then preceding chunks with matching source, person and speaker labels.
Each remains separate. Matching null speaker labels cannot establish
speaker identity. Neighbor expansion is evaluation-only.

RRF uses equal weights, depth ten and constant 60. Reranking here pools
twenty E5 and twenty BM25 candidates, deduplicated by chunk ID. This differs
from the old --rerank alone, which only scores twenty E5 hits. On this CPU,
median warm E5 was 35 ms, lexical lookup plus pooling 6.6 ms, and cross-encoder
scoring 2.19 s. These are stage measurements, excluding model load and
generation. The cheap expansion uses depth ten and was not timed separately.

## Recovered references

The reader gives full passages, paragraph numbers and source links.
These notes describe evidence available to a generator, not generated answers.

| Case | Before | Added evidence with --expand --rerank |
|---|---|---|
| socrates01 | Crito and unrelated dialogue | 14 names Chaerephon visiting Delphi |
| socrates02 | Socrates' own fine and the later sentence | 100 separates the death proposal from his counterproposal |
| socrates05 | Discussions of wisdom and judgment | 22 links questioning to testing the oracle |
| socrates15 | Majority opinion | 86 describes injustice under both regimes. The refusal concludes in 87, still missing |
| socrates17 | Geometry in Meno | 21 acknowledges craftsmen knew things Socrates did not |
| graham02 | YC history | 5324 identifies both Viaweb and the earlier Artix |
| graham14 | General macro limitations | 3971 gives a concrete expansion-time optimization |
| tyson03 | Time dilation | 12212 gives a one-year light travel time across one light-year |
| tyson07 | Vacuum pressure | 14044 explicitly connects dark energy to faster expansion |
| tyson13 | Tidal strength and timing | 11791 compares the pull on Earth's near side, center and far side |
| tyson18 | Interpreting sightings | 12396 directly explains what unidentified means |
| aurelius05 | General duty | 2037 specifically addresses reluctance to rise in the morning |
| aurelius06 | Mental reactions | 2183 contrasts judgment and appearances |
| aurelius13 | Mortality and purpose | 1950 says only the present can be lost |
| aurelius15 | Metaphorical slavery | 2095 explicitly discusses people who delight in owning slaves |

Eight missed references remain. For socrates12, graham06, tyson15 the
target reached the candidate pool but fell below the cutoff. For karpathy18,
tyson16, aurelius07, aurelius17 and aurelius18, no listed target reached the
pooled top twenty per branch. In particular, the abolition question still
missed 2095. The passage itself does not establish an abolitionist position.
