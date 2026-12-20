# Reranking 20 E5 candidates

Keep this experiment offline. On the 50 development questions, the first
result improved more than the set of three. The median additional cost
was 1.85 s per query on this CPU (p95 2.55 s). A small net gain on an
AI-judged pilot does not establish a production benefit.

| Method | Hit@1 | Hit@3 | Precision@3 |
| --- | ---: | ---: | ---: |
| E5 | 26/50 | 38/50 | 67/150 |
| E5 then cross-encoder | 31/50 | 40/50 | 75/150 |

The [depth experiment](../depth/README.md) motivated a 20-passage shortlist.
For each question we paired the question with each candidate and sorted the
[MiniLM cross-encoder](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2)
scores in descending order. Ties retain E5 order. The timer covers the warm
second stage only, including tokenization, inference and sorting, one sample
per question after one warmup. Batch size was 16.

The [top-three lists](runs.json) had 248 unique question–passage pairs.
We reused 212 pilot and encoder judgments. The assistant reviewed the 36
[new pairs](labels.tsv) against the [same rubric](../pilot/README.md)
before scoring. This round was model-aware and had no independent human
validation. Short passages and partial answers make some decisions subjective.

The [paired results](report.json) show five gains (a03, a06, t01, t02, t09)
and three losses (a01, a08, s02). Both methods hit 35 and missed seven.
For k06, chunk 11438 made the shortlist at rank 10 but failed to reach the
reranked top three. For s04, the known passage at 191 was never available.
These are distinct failure modes. No training or production changes were made.

## Reproduce

Score the saved rankings from the repository root with dense dependencies.

```bash
.venv/bin/python -m agora.rerank_pilot
```

To regenerate rankings, use the matching E5 index and the pinned model files.
The runner verifies the weight checksum before loading. Raw review text and
the new run stay in the ignored data directory.

```bash
.venv/bin/python -c 'from huggingface_hub import snapshot_download; from agora.rerank_pilot import MODEL,REVISION,LOCAL; snapshot_download(MODEL, revision=REVISION, local_dir=LOCAL, allow_patterns=["model.safetensors","config.json","tokenizer*.json","special_tokens_map.json","vocab.txt"])'
HF_HUB_OFFLINE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=4 .venv/bin/python -m agora.rerank_pilot --run
diff evaluation/rerank/runs.json .data/rerank.json
```

If the rankings change, review the new pairs in `.data/rerank.tsv` before
updating the saved rankings or labels.
