# 6.5.5 · Production model decision

Choose Luna for drafting and Luna for a separate claim check. The first priority
is avoiding material unsupported claims, then preserving useful answers and
reasonable cost. A single case separates the Luna-based draft configurations
on the first criterion. This is a provisional engineering choice on a small
development set. It cannot establish a zero error rate or independent verification.

| Draft / reviewer | Direct, supported | Partial | Appropriate abstention | Miss | Unsupported | Withheld | Error |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Luna alone](luna-alone.md) |69|10|17|2|1|0|1|
| [Luna / Luna](luna-luna.md) |67|6|17|2|0|6|2|
| [Luna / Haiku](luna-haiku.md) |68|10|16|2|1|0|3|
| [Qwen 3.7 Flash / Luna](qwen-luna.md) |37|9|17|5|3|24|5|

All rows use 100 fixed questions across five personalities. The graders were
Codex agents, including the primary agent, using cited passages and the original
questions. These judgments are qualitative and model identities were visible.
They are independent of the Gateway votes but not human ground truth. Clarity,
relevance, speaker identity, premise correction, inference and source fidelity
informed the grades. No separate numerical style score was assigned.

Appropriate abstention includes passages that explicitly acknowledge a gap.
A miss is circular, tangential or needlessly empty. Unsupported is called
`unsafe` in the data. Withheld counts removal of all claims except when the
original was already an appropriate abstention. Error includes generation
validation, transport or review truncation. Partial means useful but incomplete.
When reviewers trimmed an answer, the remaining text was regraded in report.py.

## What changed

- graham18. The passage addresses luck in startup hubs. Luna alone denied a
  fast-growth guarantee based on it. Haiku acknowledged the gap but accepted
  the claim. Luna blocked it on both generators.
- aurelius06. Luna review suppressed a reasonable interpretation connecting
  false judgments to distress. Four partial drafts also disappeared. One
  further good draft failed during a review timeout (socrates07).
- graham02 and graham14. All Luna configurations retained an answer about YC’s
  former name and a circular explanation of macros. Neither resolves the question.
- Qwen's 21 unsupported drafts fell to three after review. graham08 reverses
  the writing argument, karpathy09 overstates the debugging test, socrates14
  swaps who suffers more pain. graham05 lost a useful meeting explanation.
- Qwen plus review also took longer at the median than Luna plus review
  (5.92 versus 5.22 seconds, summed recorded call durations under concurrent
  evaluation, excluding retrieval). It saved cost but sacrificed coverage.

## Reproduction and scope

Run `.venv/bin/python -m evaluation.final.report` to verify request hashes,
replay validation, rebuild the four Markdown files and render the local
`.data/final655.html` with all drafts, cited passages and reviewer decisions.
Requires the existing local corpus and original routing inputs. The 200 drafts
came from 6.5.4. Of 259 eligible reviews, 29 were reused and 230 added in the
shared selection cache. The five timeouts remain failures. No paid retries of
those requests. Only `evaluation.final.run --live` sends missing reviews.

The project logs contained 1,165 requests before this stage. The ledger had
1,166 entries. For the sequential opening block, 31 settled amounts matched
the corresponding Vercel amounts around four open tickets. Two were zero and
two cost a combined $0.02598878. In two later 15-request blocks the successful
amounts matched as multisets, leaving only three zero-cost failures. The local
reconciliation table retains the original holds and matched generation IDs.
The remaining unmatched historical hold and new timeouts stay reserved. Team
lifetime spend includes other activity and is unsuitable for project accounting.
