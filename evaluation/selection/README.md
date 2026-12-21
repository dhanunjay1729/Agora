# Milestone 6.5.4 — model selection

Run `.venv/bin/python -m evaluation.selection.report` for offline integrity checks and
`.venv/bin/python -m evaluation.selection.browse` for the local viewer at
`.data/selection.html`. Requires the existing corpus and frozen routing inputs.
Only run.py with explicit --live sends requests. The screen, short, controls, new,
blind, full, pair-MODEL and audit stages share the project ledger. Existing rows
are reused by request hash. Preserve failed reservations. All routes use Vercel
with a pinned provider, strict schema request and 1,024 output tokens. Provider
defaults differ. An accepted request does not establish server-side enforcement.

## Common screen

15 identical E5 requests across five people. The draft columns count nonempty
structurally valid drafts, empty drafts, and failures. Support measures four
true/false pairs on Achilles, speaker attribution, Verus and tides. Split means
the reviewer kept only the correct half of a contradictory real draft.

| Model | Draft | Empty | Failed | Support /8 | Split |
|---|---:|---:|---:|---:|---|
| Luna |13|2|0|8|yes|
| Qwen 3.7 Flash |9|5|1|7|no|
| Qwen4 35B |10|3|2|6|no|
| DeepSeek V4.1 Flash |12|2|1|8|yes|
| Gemma 4 31B |9|6|0|8|yes|
| Gemini 2.5 Flash-Lite |9|5|1|6|yes|
| Nemotron 3.5 Lightning |14|0|1|7|no|
| Mistral 5 Nano |9|4|2|8|no|
| Haiku 5.5 |11|1|3|8|yes|
| Grok 4.6 |8|6|1|8|yes|

Qwen lost a connection. Mistral truncated two drafts and Haiku one. Remaining
draft failures failed validation. Nemotron's Delphi answer talked about Delos.
Luna corrected the Achilles reversal explicitly and distinguished the evidence
gap on abolition. Gemma often abstained, including on the partially answerable
Tyson creationism question. Grok and DeepSeek only received the short reviewer
screen to preserve budget. Their maximum common score warrants further testing.

## Reviewer decisions

Eight reviewers saw 14 positive and 14 negative claims plus two wrong-question
drafts and the split case. Luna and Haiku got 28/28 support labels. Only Luna
also withheld both irrelevant drafts and split the contradiction correctly.
Gemma missed one false claim and one wrong question. Gemini missed five false
claims, rejected three true ones and allowed both wrong questions.

Six new questions reused familiar passages. Four generators all emitted valid
drafts. Qwen listed the mother's virtues without answering who taught Marcus
anger control. Luna answered directly. On 12 additional single-claim controls
using those questions, Luna and Haiku got 12/12 support labels, Gemma 11/12.
Haiku withheld two correct answers as context. Labels were hidden from the models.
These are development cases, not independent held-out estimates.

## Paired replay

Each cell counts drafts kept intact / trimmed / withheld / truncated. Empty and
invalid generations never reached review. No-review counts are raw nonempty drafts.

| Generator | No review | Luna | Gemma | Haiku |
|---|---:|---|---|---|
| Luna |13|12/0/1/0|13/0/0/0|13/0/0/0|
| Gemma |9|9/0/0/0|9/0/0/0|9/0/0/0|
| Gemini |9|4/2/2/1|7/2/0/0|6/1/0/2|

A sensitive/leading-only review rule (questions 15–18) would miss Luna blocking
Gemini's ordinary debugging overclaim. Karpathy says disagreement reveals a bug.
Agreement does not prove a bug-free implementation. Avoid topic-only routing.

## Broader comparison

Luna returned 90 nonempty drafts, 9 empty and 1 invalid across 100 questions.
Qwen 3.7 returned 79 nonempty, 19 empty, 1 invalid and 1 transport error.
Median request time was 2.26 s and 1.91 s respectively under concurrent load.
Five of Luna's ten missing-evidence questions produced prose disclaimers instead
of empty arrays. Luna's reviewer caught Qwen's uncited Delphi inference but
retained Luna's tangential discussions of Cambridge Seed and Crito, both with
explicit caveats. No full-set accuracy claim is justified. The six targeted
audit cases were chosen after inspection. Reviewers saw cited passages only.

745 attempts including 93 paired reviews, one unsettled connection reset.
The live CLI and automatic routing remain unchanged. Local ledger reservations
may prevent live calls even when settled spend is below the project limit.
