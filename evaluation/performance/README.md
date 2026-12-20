# Milestone 5.7 · Retrieval benchmarks

The clock starts at a different point in each experiment. Compare pairs within
a row. Warm ranking excludes opening the database, loading rows and loading
models. Fresh CLI includes interpreter startup, SQLite, ranking and JSON output.

| Experiment | Before → after | Median ms | p95 ms |
| --- | --- | ---: | ---: |
| [BM25](index.json) | Rebuild → postings | 299.60 → 6.00 | 951.97 → 19.91 |
| [Hybrid](index.json) | Rebuild → postings | 297.69 → 50.63 | 1019.23 → 73.74 |
| [BM25 CLI](cli.json) | Rebuild → postings | 1108.20 → 681.15 | — |
| [Indexed hybrid](parallel.json) | Sequential → concurrent | 45.04 → 49.57 | 75.49 → 75.47 |
| [Hybrid fusion](fusion_time.json) | Depth 10 → 5, equal votes | 50.01 → 48.65 | 85.31 → 68.62 |
| [E5 query](device.json) | CPU → RTX 2050 | 32.91 → 16.48 | 58.02 → 24.28 |
| [Rerank 20](device.json) | CPU → RTX 2050 | 939.52 → 80.28 | 2185.15 → 92.97 |

## Decisions

1. Persist term contributions for the normal collection and each person. BM25
   uses corpus-specific term frequencies and length statistics. Reusing global
   scores for a single person would change rankings. The SQLite primary key
   starts with scope and term so only matching postings need scoring. The CLI
   still loads rows for the scope. Custom source/kind filters and older indexes
   use the original calculation. A snapshot token prevents stale scores after a
   database swap. Rebuild with `agora lexical` on an older multi-source database.
   New ingests and embedding builds include postings. On this snapshot the rebuild
   took 11.17 s and grew SQLite from 48,881,664 to 95,125,504 bytes.
2. Leave parallel execution opt-in. One worker reads SQLite while the calling
   thread encodes the question. Overlap did not outweigh coordination costs
   here. Threads are created per search, so a persistent server could differ.
3. Keep equal RRF weights and depth 10 by default. Rank fusion sums
   `weight / (60 + rank)` per method. Depth changes which passages receive both
   votes. With [eight configurations](fusion_scores.json) on the same development
   set, the best Hit@3 improved by two questions but lost first-result hits.

| Depth | Dense weight | Hit@1 | Hit@3 | Precision@3 | Median ms |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 1 | 48% | 78% | 39.33% | 48.65 |
| 5 | 1.5 | 46% | 76% | 46.00% | 50.24 |
| 10 | 1 | 50% | 74% | 37.33% | 50.01 |
| 10 | 1.5 | 50% | 74% | 43.33% | 49.00 |
| 20 | 1 | 46% | 76% | 41.33% | 51.23 |
| 20 | 1.5 | 44% | 78% | 41.33% | 53.25 |
| 50 | 1 | 44% | 74% | 42.00% | 50.44 |
| 50 | 1.5 | 40% | 74% | 41.33% | 49.11 |

## Measurement and reproduction

Intel Core i5-13500H, four Torch threads and one OpenBLAS thread. The first
paired run timed the reference and optimized paths once per question for all
50 [pilot questions](../pilot/questions.tsv), checking exact top-ten BM25 and
top-three hybrid output. The separate CLI run alternated order for two questions
per person with fresh processes and the same database. The concurrency test
alternated order four times per question. Fusion rotated the order of eight
settings per question. The assistant judged [34 new pairs](labels.tsv) without
method and rank in the review file, using the pilot rubric. These AI judgments
and timings are exploratory. Small differences may be noise.

```bash
export HF_HUB_OFFLINE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=4
.venv/bin/python -m agora.benchmark_search
.venv/bin/python -m agora.benchmark_search --cli
.venv/bin/python -m agora.benchmark_search --parallel
.venv/bin/python -m agora.tune --run
diff evaluation/performance/fusion.json .data/fusion.json
.venv/bin/python -m agora.tune
```

The final command scores the frozen rankings. The live run prints timing and
writes rankings and previously unseen review text to the ignored data directory.
Check new pairs if results change before updating the snapshot.

The device test used the same CUDA-capable PyTorch 2.13.0 build for both CPU
and GPU, the same E5 queries, and identical CPU-selected shortlists for
the [cross-encoder](../rerank/README.md). Run `python -m agora.device_bench`
with CUDA PyTorch, the project's dense dependencies and the cached weights.
The project virtual environment remains CPU-only. The local run imported
CUDA Torch from Anaconda first and used Agora's Python 3.13 packages for the
remaining dependencies. Timing includes transfers back to CPU, synchronizes
CUDA and excludes initial loading. All 50 E5 top-20 lists matched. The device
test measures model stages only and does not establish reranker score parity.
