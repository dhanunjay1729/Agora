# 6.7.4 · Can local context selection recover the topic?

Keep the 6.7.3 chat policy unchanged. The candidate improved retrieval in controlled
dialogs but missed both assistant-dependent routes in the new wording probes.

Run from the repo root with cached E5 and the frozen pilot index.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 .venv/bin/python -m evaluation.memory.resolution > /tmp/resolution.json
diff -u evaluation/memory/resolution.json /tmp/resolution.json
```

## Method

The English heuristic in resolve.py sees only four previous user messages, the
latest simulated reply and the current message. It keeps a question as written,
prepends one topic-bearing message, or requests clarification. It skips generic
continuations and considers the reply if no user topic remains. It never sends
history to the evidence map. Concatenation preserves the question verbatim
but can carry forward a misleading premise. This is a retrieval experiment,
not a semantic rewrite model or a check of factual support.

Each run checks corpus fingerprints and reproduces all 180 previous blended
rankings. A hit means at least one known supporting passage appears in the top
three. Clarification receives no retrieval hit. The standalone column replays
the original pilot wording used to collect labels. It measures a favorable
reference, not a guaranteed upper bound or a generated rewrite.

| Scenario | 6.7.3 | Selector | Standalone | Gained | Lost |
|---|---:|---:|---:|---:|---:|
| Recent / 45 | 32 | 31 | 35 | 4 | 5 |
| Distant / 45 | 11 | 31 | 35 | 24 | 4 |
| Switch / 45 | 24 | 31 | 35 | 9 | 2 |
| Assistant only / 45 | 11 | 32 | 35 | 24 | 3 |
| Additional labeled probes / 10 | 4 | 6 | 8 | 2 | 0 |

The four scenarios reuse 45 topics and repeated templates. The filler list was
written with those templates visible. In particular, ignoring generic messages
can recover a distant topic almost mechanically. The extra probes are authored
development examples, not held-out traffic. Five have route labels only.

## Failure analysis

The selector chose the expected route on 11 of 15 probes. It requested
clarification on all three ambiguous examples. In k08 and t05 it used generic
user requests instead of the specific topic in the reply. In t03 a pronoun
referred to astronauts within the same sentence. In p4 a short standalone
question inherited an unrelated market-size discussion. A correct route alone
does not prove the query or its answer is faithful.

Before adopting a resolver, compare generated standalone queries on unseen
dialogues including multi-claim replies, topic changes, negation and false
premises. Check intent and attribution separately from retrieval. Keep the
original user question for review and treat any rewrite as search input only.
