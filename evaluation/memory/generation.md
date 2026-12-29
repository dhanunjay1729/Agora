# 6.7.8b · Does more evidence improve answers?

Six passages helped in this sample. The two ways to select six tied on direct,
supported answers. Keep three as the control and use six E5 results as the
simplest candidate for the next comparison. This run does not justify making
hybrid expansion the default.

| Method | Direct | Limited | Miss | Abstained | Invalid | Median draft + review | Spend |
|---|---:|---:|---:|---:|---:|---:|---:|
| E5 top 3 | 13 | 4 | 2 | 5 | 1 | 5.54 s | $0.009949175 |
| E5 top 6 | 17 | 4 | 0 | 2 | 2 | 5.93 s | $0.013853225 |
| E5 top 3 + hybrid | 17 | 6 | 1 | 1 | 0 | 5.84 s | $0.014831925 |

[Read the 75 outcomes by question](generation_answers.md) ·
[Paired scores](generation_results.json) · [Recorded calls and claims](generation.jsonl)

## What changed

- E5 six gained five direct answers over E5 three and lost one. Hybrid
  expansion gained six and lost two. The two six-passage methods shared 14
  passes and each won three questions the other missed.
- Extra passages were cited on 13 of 25 E5-six turns and 15 of 25 hybrid
  turns. Prompt token totals across draft and review were 51,377, 75,633
  and 79,465 respectively. Spend includes completions.
- On Karpathy 2, the three-passage answer discussed network filters after
  training. Both alternatives addressed data problems. E5 six identified
  bad examples from 11017, absent from the original retrieval target list.
  Hybrid found preprocessing and augmentation issues in 11383.
- Only hybrid recovered Marcus's direct argument about getting out of bed
  (2037). Graham 2 also improved with hybrid. The Airbnb example in 4806
  advanced the discussion instead of repeating the previous principle.
- E5 six explained Tyson's missing-mass argument from 11886. Hybrid gave
  a less specific answer and E5 three abstained. On Tyson 5 all methods
  missed the request to check what had previously been said. Raw routing
  had already removed history before any method saw the question.
- All three validation errors concerned unverified quoted terms on Marcus
  turns 3 and 5. No failed draft was retried or accepted. Only error codes
  were retained, so the exact offending wording cannot be diagnosed here.

## Interpretation and limits

I graded the three outputs per question in shuffled order with method names
hidden. I could see passage numbers and knew earlier retrieval results.
This is one model-assisted assessment, not an independent human review.
P means a direct answer supported by the cited passages. L means limited,
indirect or repetitive. M means irrelevant or materially unsupported.
A combines withheld and insufficient answers. E denotes a processing error.
All 25 questions count in each denominator.

Judgment calls matter. I marked Marcus 3's father attribution unsupported
because the specific cited passage 1924 does not identify him. Karpathy 3
received credit for addressing example inspection and memorization, while
answers discussing only predictions or validation were limited. Tyson 5's
space-curvature answer misses both the requested history and the orbital
mechanism. Correct citations alone cannot establish relevance.

This is a paired replay of individual turns. All methods used the original
6.7.7 history, scope, resolver decision and user message. A raw decision
removed history exactly as in chat. Each prompt was regenerated once with
fresh Luna drafting and separate Luna review when claims survived validation.
Earlier answers from this experiment never fed subsequent questions.
The baseline was rerun and scored 13 rather than the earlier 14. Sampling
variation, earlier familiarity with these cases and the small set limit what
we can infer. The earlier retrieval hit counts are a different measure.

The 141 paid calls settled at $0.038634325 under the $0.08 cap, with no new
holds. Five jobs could run concurrently. Timing includes Gateway pricing
checks and network time, excludes resolver and retrieval, and includes
shorter abstentions and errors. Do not interpret the 94 ms gap between
six-passage methods as evidence that one is faster.

## Offline verification

From the repository root with the original index, inspect the masked outputs
and cited passages, then regenerate the summary. No command below calls Luna.

```sh
.venv/bin/python -m evaluation.memory.generation_report --masked
.venv/bin/python -m evaluation.memory.generation_report --sources
.venv/bin/python -m evaluation.memory.generation_report > /tmp/agora678b-results.json
diff -u evaluation/memory/generation_results.json /tmp/agora678b-results.json
```

The [grades](generation_grades.json) are in masked A/B/C order. Request
digests check the replay inputs. The audit checks every accepted citation
against the exact turn and passage. The live runner refuses to overwrite
its recorded output.
