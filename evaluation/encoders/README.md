# Four dense encoders on the Agora pilot

Keep E5 for now. BGE had the best observed Hit@3, but swapping it for E5 gained
six questions and lost five. MiniLM tied E5 on Hit@3 with lower median latency.
The 50 development questions are too few to settle the choice. The biggest
difference worth checking on fresh questions is Tyson, where BGE hit 10/10
and E5 hit 6/10. Each person contributes only ten questions.

| Model | Hit@1 | Hit@3 | Precision@3 | Median ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| BGE-small-en-v1.5 | 29/50 | 39/50 | 46.67% | 42.20 | 60.40 |
| E5-small-v2 | 26/50 | 38/50 | 44.67% | 35.64 | 63.23 |
| all-MiniLM-L6-v2 | 26/50 | 38/50 | 46.00% | 25.06 | 33.40 |
| multi-qa-MiniLM-L6-cos-v1 | 23/50 | 38/50 | 42.67% | 23.95 | 29.98 |

[Paired outcomes and per-person scores](report.json) · [Rankings and revisions](runs.json)
· [Additional judgments](labels.tsv) · [Pilot rubric](../pilot/README.md)

## Scope and safeguards

Each model searched the same 14,023 eligible passages across the five person
filters. The 438 Long translation chunks are excluded by normal broad search.
We kept production query and passage prompts, original chunk boundaries and
exact cosine search. E5 used the live vectors. The other models used separate
local caches keyed by model version and ordered batch text. Replaying with
cached vectors reproduced every ranking including the original pilot's E5 top three.

The 600 result slots contained 381 distinct question–passage pairs. We reused
177 previously judged pairs. Lightweight agents extracted evidence from the
remaining 204 with encoder and rank hidden. The primary assistant reviewed
the notes, checked selected passages and assigned binary judgments before
comparing scores. These remain AI judgments without human validation. A hit
means a passage supplies concrete supporting evidence. It may only partially
answer the question. The pool does not measure corpus recall.

The six shared dense misses include the Pong frame question. Chunk 11438 in
the [earlier error analysis](../pilot/misses.tsv) explains the motion signal.
Changing the encoder alone did not bring it into the first three results.

## Reproduce

From the repository root with the dense dependencies installed, score saved
rankings without downloading any models.

```bash
.venv/bin/python -m agora.encoder_pilot score
```

For a live replay, use the matching E5 database and four locally cached model
revisions. The initial rank run can take tens of minutes on CPU. A single
encoder can be rerun with e.g. `rank --model bge`.

```bash
HF_HUB_OFFLINE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=4 .venv/bin/python -m agora.encoder_pilot rank
.venv/bin/python -m agora.encoder_pilot collect
diff evaluation/encoders/runs.json .data/encoder-pilot/runs.json
```

The timed pass ran serially on CPU with one warmup per scope and one sample
per question. Times cover query encoding, scoring and sorting with vectors in
memory. They exclude startup, model loading, database reads and indexing.
Treat this single local run as indicative. Collection prints timings and writes
the local review pool to `.data/encoder-pilot/blind.tsv`. If rankings change,
review new pairs before publishing another snapshot. Scoring reads the
committed snapshot and rejects incomplete or conflicting additional labels.
