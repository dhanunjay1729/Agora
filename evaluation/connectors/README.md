# Five-person publisher experiment

We selected two targets per person in [reference.json](reference.json) before
testing. We developed the rules on these publishers, so this measures development
coverage. Six manually chosen starting URLs in [ROOTS](../../src/agora/connectors.py)
supply the separate archive run. Finding those URLs from a name remains manual.

| Person | Direct targets | With archive | Unique documents | Words |
|---|---:|---:|---:|---:|
| Richard Feynman | 0/2 | 0/2 | 1 | 11,283 |
| Steve Jobs | 1/2 | 1/2 | 1 | 152 |
| Sam Altman | 0/2 | 1/2 | 30 | 23,071 |
| Warren Buffett | 2/2 | 2/2 | 3 | 14,034 |
| Albert Einstein | 2/2 | 2/2 | 2 | 29,304 |
| Total | 5/10 | 6/10 | 37 | 77,844 |

The old stage + assess path produced zero attributed documents from the ten
direct URLs at depth zero. The connectors can follow publisher links, including
the PDF for Einstein. The archive run allowed four page attempts per person.
Counts merge whitespace-normalized identical texts, including two Gutenberg URLs.
The Nobel lecture is additional Feynman material. Both Caltech requests returned
403 and Stanford's robots endpoint returned 403. Neither Altman article exposed
a usable byline in our direct extraction. The feed recovered How to Be Successful
and omitted Startup Advice.

The four other names tried against each person's starting pages produced no
documents in 20 runs. Two Nobel facts pages and an Apple announcement were
excluded. A second signed Apple letter passed. These controls cannot establish
authorship precision. A byline can still cover quotations or guest material.
Check translations, mathematical figures and PDF reading order before approval.
The Gutenberg extraction covers the main parts only. Jobs has one short letter,
insufficient to model his views.

## Replay

Run `.venv/bin/python -m evaluation.connectors.check` from the repository root
with pdftotext installed and the original ignored .data/connectors numeric JSON
and raw captures present. A fresh checkout lacks those captures. The script
writes report.json and five experimental snapshots there. The five post hoc
BM25 questions each found the expected phrase in the first three results.
These probes use wording from the texts and do not evaluate generated answers.
The run used public HTTP and local processing with no paid API calls.
Collection leaves the main knowledge base unchanged. Approval remains deferred.
