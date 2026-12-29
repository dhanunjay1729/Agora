# 6.7.4b · Luna resolver pilot

Use the saved responses to replay the experiment locally with the cached E5 index.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 .venv/bin/python -m evaluation.memory.luna > /tmp/luna-replay.json
diff -u evaluation/memory/luna-results.json /tmp/luna-replay.json
```

The paid run used one independent Gateway request per synthetic probe with
openai/gpt-6-luna. Each received only the resolver instructions, user history,
latest assistant reply and current message. The saved JSONL includes prompt
fingerprints, responses, elapsed times and usage. The live command refuses to
overwrite this log. Replay validates the inputs and corpus before ranking.

| Method | Expected action / 15 | Known evidence in top three / 10 |
|---|---:|---:|
| 6.7.3 blended retrieval | No action selector | 4 |
| Local selector | 11 | 6 |
| Luna | 15 | 8 |
| Original standalone questions | No action selector | 8 |

Luna preserved seven standalone messages, rewrote three from user context and
two from assistant context, and requested clarification on three ambiguous
messages. Five probes have action labels only. The injection and leading
premise probes preserved the current question, which does not establish
downstream answer safety.

Both gains over the local selector came from assistant-only topics. For k08
the rewrite correctly preserved uncertainty about tanh saturation. For t05
the rewrite asked what distance a parsec measures. This narrows the original
question toward magnitude, although the reply already identified distance.
The other rewrites preserved the escape decision, ramen profitability and
Marcus's grandfather. Correct action selection alone cannot verify meaning.

Both a02 (getting out of bed) and k06 (Pong frame differences) missed known
evidence across all four methods. Diagnose retrieval separately. A miss does
not rule out unjudged support.

The Gateway settled $0.0013141 across 15 requests. Median elapsed time was
2.376 s (2.076–3.421 s), including the existing per-call catalog check,
network and ledger operations. Local retrieval and answer generation are
excluded. This small development set reuses earlier probes, with only two
assistant-dependent questions. Keep the live policy unchanged. Evaluate a
selective route on new conversations before adding this latency to chat.
