# 6.7.1 · Follow-up retrieval baseline

Run from the repository root with the existing local E5 index and cached model.

```sh
.venv/bin/python -m evaluation.memory.run > /tmp/agora-memory.json
diff -u evaluation/memory/baseline.json /tmp/agora-memory.json
```

Each row in cases.tsv splits an existing pilot question into two user messages.
A dash means the second message is the original standalone question after an
unrelated topic. No assistant answers are included. The runner checks the pilot
corpus fingerprints and reproduces every original E5 top three before reporting.

| Known evidence in top three | Current message | Previous + current | Original standalone |
| --- | ---: | ---: | ---: |
| Follow-ups | 8/45 | 35/45 | 35/45 |
| Topic switches | 3/5 | 3/5 | 3/5 |

A hit means at least one passage in the known support set from agora.depth.evidence
appeared. These provisional labels include diagnostic probes. Unjudged passages
may also help, so a miss does not establish that the results were irrelevant.
The original standalone questions influenced label collection. They serve as
reference wording (oracle in the JSON), not a measured automatic resolver or
an upper bound.

Adding the previous user message gained 28 hits and lost one (a04).
The standalone wording alone hit a04, a07 and g03 where concatenation missed.
Concatenation alone hit k06, t01 and t09 where standalone wording missed.

These synthetic messages often repeat key terms from the original question.
Before choosing a production resolver, test independently written dialogues,
assistant-only references, misleading premises and longer topic switches.
This experiment measures retrieval only. It cannot establish answer quality,
citation correctness or session isolation.

## 10.3 · Continuity at the resolver boundary

Run `.venv/bin/python -m evaluation.memory.continuity` without network access.
The twelve synthetic cases each supply four scripted exchanges and a fifth user
message. Each row contains the person, expected action, diagnostic term, current
message and four user/reply pairs. A null reply means the system abstained.

Five cases depend on assistant wording. The old request contained the relevant
literal term in 1/5 cases. The bounded multi-reply request contains it in 5/5.
The other seven cases cover user context, disagreement, application, independent
topic switches, instruction injection and ambiguous references. Expected labels
and diagnostic terms are excluded from model inputs.

This measures input coverage only. The stored Luna pilot remains unchanged.
Live action selection, retrieval quality, final answers, latency and cost require
a separate comparison. Earlier assistant text is untrusted context for search.
It cannot replace passage evidence for factual claims.

### Paired live check

Run `.venv/bin/python -m evaluation.memory.continuity_live --live` only with
approval. It runs the fifth question against fixed history, local E5 and live
voice generation with two separate USD 0.05 caps. The optional `--recheck`
runs just cases 10 and 12 with one shared USD 0.05 cap. Both modes use
exclusive local logs in .data and refuse to overwrite an earlier run.

In the initial comparison, the previous resolver delivered 4 answers, requested
6 clarifications, abstained once and failed validation once. The multi-reply
version delivered 9 answers, requested 1 clarification and withheld 2 answers.
It recovered all four earlier topics, but missed the ambiguity in case 12.
The original logger lost the invalid response in baseline case 10. Its precise
cause is unknown. The ledger total was USD 0.017131175.

After local normalization and the ambiguity prompt change, both arms answered
case 10 and clarified case 12 (USD 0.002599850). The revised resolver emitted
raw with an empty question. The application used the original cofounder question.
The logger now retains raw and effective decisions and records per-trial errors.
The other ten cases were not rerun after this change. Delivery counts are not
accuracy scores or a measure of performance in free-running conversations.
