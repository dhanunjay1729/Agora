# 6.7.8 · Retrieval after conversation resolution

Keep the current chat default while testing E5 plus hybrid passages on answer
quality. Replacing all three results barely improved coverage and discarded
known evidence. The reranker was too slow for routine use on this CPU.

## Paired results

All 25 original top threes reproduced in order using the actual search inputs
from [the live run](dialogues.md), including the resolver's decisions. A hit
means one or more listed passages appeared, even if they support only part of
the answer. Gains and losses are relative to E5 at three. The 64-question
column rescores [archived rankings](../recovery/README.md) with their existing
references. The two columns are separate development sets, not independent
samples from real users.

| Ranking | Slots | Chat / 25 | Gained | Lost | Earlier / 64 |
|---|---:|---:|---:|---:|---:|
| E5 | 3 | 14 | 0 | 0 | 41 |
| BM25 | 3 | 10 | 4 | 8 | 27 |
| Hybrid | 3 | 15 | 4 | 3 | 41 |
| Reranked union | 3 | 15 | 5 | 4 | 44 |
| E5 | 6 | 17 | 3 | 0 | 45 |
| Hybrid | 6 | 18 | 4 | 0 | 49 |
| Reranked union | 6 | 20 | 7 | 1 | 51 |
| E5 + hybrid | 6 | 18 | 4 | 0 | 50 |
| E5 + reranked union | 6 | 20 | 6 | 0 | 56 |

Hybrid uses reciprocal rank fusion of the top ten per method. The local
MiniLM cross-encoder scores the distinct union of the top 20 per method.
The last two rows keep the original E5 top three and fill three unused slots
in candidate order. Preserving the original hits is guaranteed by construction.
This cannot guarantee the generator will use them.

On the 25 queries, median warm E5 search took 66 ms, indexed lexical search
plus fusion and pooling took 10 ms, and reranking took another 4,731 ms.
Each stage was measured once per query with preloaded models and matrices.
Some later timings overlapped the name diagnostic. Treat these as approximate,
not end-to-end latency. Hybrid expansion increased mean passage text from
1,763 to 3,629 characters. Actual token costs and review quality remain untested.

## What failed and why

- **Marcus, opening.** Hybrid and reranking both recovered Book 5 passage
  2037 on the warm bed. E5 alone ranked it seventh.
- **Karpathy, opening.** The most direct passage 11368 was outside both
  shortlists. Passage 11383 entered at E5 rank 20 but finished 19th under
  reranking. Hybrid expansion did recover 11383 on the next question about
  dataset problems.
- **Tyson, opening.** Passage 12019 on galaxy speeds reached reranker rank
  six. Pure reranking at six found it, but only three extra slots were
  available when preserving E5. The prior pilot's rank 26 used a narrower
  target list. This run also accepts 12019, at E5 rank 18.
- **Graham.** Reranked expansion recovered a concrete example (5818) and
  the advice to automate bottlenecks gradually (5821). Hybrid expansion
  missed both.
- **Tyson, final challenge.** The resolver removed history. A source on
  gravity can inform a correction, but only the transcript establishes
  what Agora previously said. Address this separately in 6.7.9.

[Diagnostic targets](retrieval_targets.json) were selected from prior
judgments and local passage inspection with the baseline known. They are
incomplete and not blind. For example, later inspection found passage 12288
on orbital free fall at E5 rank six for Tyson's final question. Counting
it raises E5 six from 17 to 18 and candidate coverage from 24 to 25.
The other reported scores stay unchanged. Thus the chat evidence for hybrid
over simply doubling E5 depth is weak. The earlier set favors hybrid expansion.

## Additional diagnostic

Removing the scoped person's name from search text changed 16 queries.
It gained four top-three hits and lost one (Karpathy turn three). This
recovered Marcus and Tyson's opening references but left Karpathy's first
known hit at rank seven. Removing names mechanically breaks grammar and
can change who a question concerns. No name rule was deployed.

## Reproduce offline

Run from the project root. Scoring checks the live ranking and input
fingerprint, and uses the current local index for scope and passage lengths.

```sh
.venv/bin/python -m evaluation.memory.retrieval_report > /tmp/agora-retrieval-report.json
diff -u evaluation/memory/retrieval_results.json /tmp/agora-retrieval-report.json
HF_HUB_OFFLINE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=4 .venv/bin/python -m evaluation.memory.retrieval > /tmp/agora-ranks.json
HF_HUB_OFFLINE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 .venv/bin/python -m evaluation.memory.name_ablation > /tmp/agora-names.json
```

Compare regenerated rankings with [saved lists](retrieval_rankings.json)
excluding variable ms fields. [Paired results](retrieval_results.json)
identify each gain and loss. No paid generation or index rebuild is required.
