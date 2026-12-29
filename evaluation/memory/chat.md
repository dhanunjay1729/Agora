# 6.7.5 · Reviewed chat turns

Use agora.chat_answer.respond with a ChatStore, session ID, current message,
preloaded E5 encoder and separate draft and reviewer providers. The optional
resolve_with provider runs on follow-ups with usable history. Omitting it
retains the local retrieval blend. No automatic paid routing is enabled.

A single snapshot supplies the previous turn number and up to four complete
turns, bounded by 6,000 serialized bytes for the history field. This is a byte
budget, not a token guarantee. The resolver receives user messages and the
latest accepted reply. A raw decision clears history for generation and review.
A clarification asks for a standalone rephrasing without changing the session.

The original question stays authoritative. Draft and review receive conversation
context separately from evidence. The reviewer sees only cited passages from
the fresh search. Both providers still require evaluation for semantic errors.
Only the selected claims are persisted. If another reply committed meanwhile,
the stale append fails. Reload the session before retrying.

Turn-scoped keys such as T2E1 are transient. For explicit source requests,
recover_sources(store, session, number) reads the current person-scoped index
and checks every stored reference in claim order. Missing or ambiguous matches
raise an error. Exact provenance matching cannot establish claim support.
Natural-language source request routing is outside this interface.

## Replay

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 .venv/bin/python -m evaluation.memory.chat_replay
```

The temporary database contains synthetic history. Recorded resolver decisions
run against the real read-only index. An empty draft stub avoids generation
charges. The run matched 10/10 saved rankings, stopped at all three clarification
requests and cleared history for both remaining raw probes. Median local time
was 97 ms over the ten ranked cases with the encoder loaded. Separate tests
exercise review and persistence using controlled provider outputs. No live
draft or review latency or quality was measured.
