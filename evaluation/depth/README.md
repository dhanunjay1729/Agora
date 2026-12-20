# How deep should the shortlist be?

These counts answer one question. For how many of the 50 pilot questions
does at least one **already identified** supporting passage appear by rank K?

| First stage | 3 | 10 | 20 | 50 |
| --- | ---: | ---: | ---: | ---: |
| BM25 | 32 | 36 | 40 | 44 |
| E5 | 38 | 43 | 45 | 48 |
| MiniLM | 38 | 45 | 46 | 47 |
| Multi-QA | 38 | 43 | 44 | 46 |
| BGE | 39 | 45 | 45 | 46 |
| RRF with 50 per input | 33 | 45 | 46 | 47 |

E5 is the deployed dense model. With 20 candidates it has seven opportunities
to recover known evidence compared with its top three. Test this size first.
Moving from 20 to 50 would cost another 1,500 pair evaluations across 50 questions
for three more known hits. Retrieval alone cannot predict which results a
second model would promote or demote.

[Report](report.json) includes the first known hit per question and exact ranks
for six [diagnostic passages](../pilot/misses.tsv). In the E5 list, the Pong
passage is tenth. The inquiry passage from Meno ranks 191st. A reranker over
20 can promote the former but cannot access the latter. A different passage
may answer the same question.

## Method

Use the union of positive judgments from the [pilot](../pilot/README.md),
[encoder comparison](../encoders/README.md) and six diagnostic examples.
The pool favors the models that contributed to it. Deeper ranks are only
partially judged, so these are lower bounds given existing judgments. They
do not measure corpus-wide recall, nor are they guaranteed reranker scores.

The experiment verifies the original top three against every saved run.
Each person uses the same passage fingerprint and translation scope as before.
RRF takes 50 from each input then evaluates prefixes of one fixed fused list.
Its ranks can change compared with the CLI default of 10 per input, where
hybrid scored 37/50. Null means no lexical match for BM25 or outside the
returned 50 for RRF. Dense ranks span the full personality scope.

From the repository root with all four local models and the pilot E5 database,
run the following. Missing alternative vectors are recomputed locally.

```bash
HF_HUB_OFFLINE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=4 .venv/bin/python -m agora.depth > /tmp/agora-depth.json
diff evaluation/depth/report.json /tmp/agora-depth.json
```
