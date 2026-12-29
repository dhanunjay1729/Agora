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
