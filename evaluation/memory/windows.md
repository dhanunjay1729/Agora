# 6.7.3 · How much history should affect retrieval?

Run from the repository root with the frozen local index and cached E5 model.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 .venv/bin/python -m evaluation.memory.windows > /tmp/windows.json
diff -u evaluation/memory/windows.json /tmp/windows.json
```

The 45 follow-ups from [the baseline](README.md) each appear in four synthetic
settings. These are paired stress tests on the same questions, not 180 independent
samples. Each cell counts questions with at least one previously labeled supporting
passage in the top three. An unjudged passage may still help.

| Query | Recent | Distant | Switch | Assistant only |
|---|---:|---:|---:|---:|
| Current message | 8 | 8 | 35 | 8 |
| + 1 user turn | 35 | 10 | 13 | 11 |
| + 2 user turns | 15 | 7 | 5 | 3 |
| + 4 user turns | 8 | 26 | 6 | 2 |
| + 1 user turn and reply | 13 | 10 | 9 | 33 |
| Two contextual slots, one current | 32 | 11 | 24 | 11 |
| Two current slots, one contextual | 22 | 9 | 33 | 7 |

- **Recent** puts the topic immediately before the follow-up, after three
  unrelated pilot questions for that person. The simulated reply redirects to
  a distractor. This tests topic drift, not factual correctness.
- **Distant** puts the topic four messages back with three generic continuations.
- **Switch** asks the standalone question after unrelated questions. The
  simulated reply reinforces the previous topic.
- **Assistant only** supplies the topic in the simulated reply to a generic
  message. The reply uses the original fixture's topic wording, a favorable
  condition for retrieval with assistant text.

The provisional chat policy uses two contextual slots and one current slot.
It trades three immediate hits for eleven switch hits versus one prior user
message alone. Overlaps are deduplicated and filled from contextual results.
A new session or oversized previous message uses only the current question.
The current message is never truncated. Only freshly retrieved passages go
into the evidence map. The user question stays separate from the retrieval query.

The policy is weak when the referent is distant or appears only in a reply.
These are especially useful cases for the resolver experiment in 6.7.4.
The test does not measure answer quality or whether a model resists a false premise.

## Local timing check

With one preloaded E5 encoder, a temporary ChatStore and the real read-only
index, all 45 recent cases matched the recorded top three for both paths.
Each case ran the current question on an empty session, then again after saving
the topic as a prior user turn with an insufficient answer. Timings include
history lookup, index reading, ranking and request construction. They exclude
the write, model startup and generation.

| Path | Median | P95 |
|---|---:|---:|
| Empty session | 108.5 ms | 224.5 ms |
| Two queries | 155.2 ms | 327.9 ms |

This is one local paired run in fixed order. Cache effects and machine load
can affect the difference.
