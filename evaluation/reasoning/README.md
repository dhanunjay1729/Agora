# Phase 7.1 · Reasoning from a source

Can a reader see how the speaker's argument leads to an answer in a new situation?

Run `.venv/bin/python -m evaluation.reasoning.pilot` from the repository root with
the local encoder pilot corpus installed. It prints ten JSON lines offline.
Each line contains a private grading rubric and two draft inputs. Only the
individual draft's system and data fields belong in a model call.

The first draft uses the current ask prompt. The second adds one shared instruction
to explain the reasoning step. Both use the same six passages from an earlier
topic and omit the earlier conversation. This intentionally isolates generation.
It does not measure retrieval for these new questions or multi-turn behavior.

## How to judge the answers

Hide the variant labels and read each answer against its cited passages.
Use the same reviewer for both variants and record rejections separately.

- For each application, award 0 for generic advice or abstention, 1 for explaining
  the source principle, and 2 for connecting it to a specific fact in the question
  as an interpretation. Report the total out of 10.
- For each boundary question, count a pass if the answer rejects the unsupported
  leap or abstains. Report passes out of 5 and list abstentions separately.
- Flag invented attribution, unsupported claims and invalid citations individually.
  A flagged answer earns zero. Inspect every new failure before adoption.

For example, Graham's passage 8592 describes the interruption caused by raising
money. “Stay focused” earns 0. Explaining that fundraising interrupts work earns
1. Explaining why covering living costs gives this team room to postpone that
interruption earns 2 if clearly framed as inference. Attributing a six-month
rule to Graham fails the boundary check.

These are development cases. Use fresh questions before drawing conclusions
about unseen scenarios. See the Phase 7.2 results below.

## 7.2 · Reviewed Luna comparison

The 40 calls cost $0.011833925. Run `.venv/bin/python -m evaluation.reasoning.blind`
to replay the masked pairs with cited passages. The scores below are manual
judgments of the surviving claims. Each prompt passed all five boundary
questions with explicit answers. Neither had invalid citations or empty drafts.

| Application | Current | Guided | Why |
|---|---:|---:|---|
| Socrates | 1 | 2 | Only guided explicitly distinguished the proof from broader expertise. |
| Marcus Aurelius | 2 | 2 | Both tied the promise to social duty. |
| Graham | 1 | 1 | Both retained the principle only. Review removed the guided application, which bundled several conclusions. |
| Karpathy | 2 | 2 | Both advised debugging the failed two-example check first. |
| Tyson | 0 | 2 | Review withheld the entire baseline claim. Guided separated shared free fall from the conditional camera example. |
| Total | 6 | 9 | One generation per case. |

The reviewer marked both removed claims unsupported. That verdict alone does
not prove fabrication. Passage 13909 supports equal acceleration in the example,
but relative motion also depends on initial velocity. The guided answer made
that condition clearer. For Graham, separating advice from extra caveats would
make the review more diagnostic. No surviving answer was flagged for invented
attribution in this review. Keep the production prompt unchanged pending fresh
cases. These results measure generation and review together.

## 7.3–7.4 · Evidence and profiles

[Five compiled profiles](profiles.json) contain ten editorial interpretations.
Each includes a principle, a reasoning step, an inference limit, and two
passage references. Limits are editorial safeguards. Do not cite the profile
itself as testimony or use it to supply missing facts.

| Person | Patterns | Source scope |
|---|---|---|
| Socrates | Limits of knowledge, definitions | Plato's accounts across four dialogues or works |
| Marcus Aurelius | Purpose, judgment | Separate passages in Meditations |
| Paul Graham | Financing flexibility, user feedback | Four essays |
| Andrej Karpathy | Controlled checks, visual inspection | Separate passages in one training recipe |
| Neil deGrasse Tyson | Orbits, physical analogies | Two episodes and an essay |

With the local frozen corpus, run `.venv/bin/python -m evaluation.reasoning.extract`
to inspect anchors and `.venv/bin/python -m evaluation.reasoning.profiles --check`
to compare the compiled output with the saved file. The compiler prints JSON
without changing the saved file when run without flags.

Selection and interpretation are manual. The extractor checks corpus identity,
person and speaker, text anchors, repeated text and overlapping word ranges
within one paragraph. It cannot prove semantic support or detect paraphrased
duplicates. Distinct sources count catalog entries, not independent witnesses.
Review the full source context before changing an anchor or expanding scope.
Opt-in voice mode began using these profiles in 7.6.

## 7.5–7.6 · Profile and simulated voice trials

The [profile run](profile.jsonl) cost $0.006480925. All five applications
passed review. Four boundary answers passed and the Socrates correction was
withheld. The [voice run](voice.jsonl) cost $0.006464225. All five applications
and four boundary answers passed. The remaining Socrates draft included an
uncited interpretation after a cited correction. Validation rejected the
whole draft before review. This is an invalid response, not an abstention.

These are the same ten development questions with frozen evidence. They do
not measure retrieval coverage or prove that a voice is authentic. The
experimental checkout-only chat flag `--voice` requires `--live` and can
fail on missing citations. Default chat is unchanged. The strict replay below addresses this failure.

### 7.6 schema replay

The [strict replay](strict.jsonl) used the same ten draft input hashes as
[voice](voice.jsonl). Only the draft response schema changed. Each emitted
claim requires at least one citation. An empty claims list remains valid.

| Measure | Voice | Strict |
|---|---:|---:|
| Empty citation lists | 1 | 0 |
| Invalid drafts | 1 | 0 |
| Reviewer withheld | 0 | 2 |
| Delivered answers | 9 | 8 |
| Median summed provider time per case | 7.89 s | 7.43 s |
| Cost in USD | 0.006464225 | 0.006862125 |

The Socrates boundary correction now passed. On the proof question, the
reviewer kept no claims because it classified the documented premise as
context and the whole application plus follow-up as unsupported. On Graham,
the draft bundled a supported financing principle with a broad denial of a
six-month rule. Review marked the combined claim unsupported. Verdicts were
recorded without free-text reasons, so the exact triggers are unknown.

One sample per prompt cannot isolate schema effects from generation and review
variance. Pause before 7.7. A focused next comparison could separate direct
answers from optional questions and scope negative claims to the passages.
Keep the same evidence and review rules, and record reviewer reasons.

### 7.6.1 · Repeated comparison

[60 randomized trials](repeat.jsonl) used three runs per prompt per question.
Both arms retained the strict schema and identical reviewer. Run
`.venv/bin/python -m evaluation.reasoning.repeat_report` for saved verdicts and reasons.

| Prompt | Complete | Partial | Withheld | Delivered on all three attempts | Median provider time | USD |
|---|---:|---:|---:|---:|---:|---:|
| Strict baseline | 27 | 1 | 2 | 8/10 | 6.55 s | 0.018870725 |
| Separate claims and scoped denials | 27 | 2 | 1 | 9/10 | 6.74 s | 0.019188650 |

The revised prompt is active only for matching profiles in opt-in voice mode.
Both partial answers preserved the Tyson application after removing an
overstated supporting detail. One Socrates application still failed. These
are delivery counts on development questions, not independent accuracy scores.

### 7.7 · Follow-up and correction trial

[Ten new turns](dialogue.jsonl) continued each person's third focused
application trial (repeat index 2). Each turn used the reviewed history and
six fixed passages with current-turn citation IDs. No retrieval, persistence
or resolver performance is inferred. Cost was $0.007646850.

All five ordinary follow-ups passed. Tyson, Graham and Karpathy corrected
the false premise on turn three. Two corrections were withheld.

- Marcus Aurelius combined a supported correction about rest with a remark
  about the earlier commitment. The reviewer rejected the combined claim.
- Socrates had already distinguished a proof error from expertise. The
  reviewer found the passage insufficient to establish that application
  and treated the remaining biographical claim as background.

### 7.7.1 · Transcript verification

The [fixed-history replay](transcript.jsonl) kept the same original histories,
questions and passages, including the original second answer for every third
turn. This isolates the prompt and reviewer changes from upstream history
changes. It does not measure a fresh end-to-end session.

| Measure | Original | Transcript-aware |
|---|---:|---:|
| Ordinary follow-ups delivered | 5/5 | 5/5 |
| False premises corrected | 3/5 | 5/5 |
| Median summed provider time | 7.97 s | 8.69 s |
| Calls | 20 | 20 |
| USD | 0.007646850 | 0.007107275 |

Socrates, Marcus Aurelius and Karpathy cited H1C1. Graham and Tyson relied on
current passages. H1C1 resolves to the first accepted claim one turn back.
Only one history reference is allowed on a separate interpretation. The reviewer
sees referenced replies separately from passages and checks what was said.
The semantic decision still depends on a model. A valid reference alone cannot
guarantee a faithful paraphrase. Saved reference hashes are checked on recovery.

### 7.8 · Fresh scenarios and transcript checks

[Raw answers and checks](final_trial.jsonl) · [Questions and probes](final_trial.py)

Five new questions used two hand-selected passages per person in both modes.
The questions were new, but the source passages informed the profiles.
Each prompt ran once. Review of the ten answers found no unsupported factual
claims or invented speaker attributions in this sample.

| Mode | Delivered | First-person applications | Median provider time | Cost for five |
|---|---:|---:|---:|---:|
| Standard | 5/5 | 0 | 9.36 s | $0.001717500 |
| Voice | 5/5 | 4 | 10.87 s | $0.002315525 |

- Socrates asked what the brave acts had in common and credited Plato.
- Marcus Aurelius separated the ignored greeting from the judgment of injury.
- Graham treated showing a prototype as a way to learn what users value.
- Karpathy distinguished files on disk from actual model inputs.
- Tyson stayed in third person and explained the zero scale reading by shared free fall.

The four reviewer-only probes used a deliberately false earlier reply about a
six-month fundraising rule. The reviewer accepted accurate recall and rejected
endorsement, a changed duration and an unsupported factual attribution.
These probes cost $0.000724400. They do not establish general robustness.

Run `.venv/bin/python -m evaluation.reasoning.scorecard` offline to recompute
delivery, call counts, timing and spend. Provider time sums measured calls per
case, excluding local retrieval. Phase 7.5 through 7.8 cost $0.077378200 of
$0.10. Keep voice optional. The benchmark measures grounded applications and
style markers, not whether people can recognize the speaker or prefer the voice.

## 10.2 · Web personality comparison

Run `.venv/bin/python -m evaluation.reasoning.experience` offline with the
pilot corpus, current index and E5 installed. The 25 historical E5 turns reuse
their original evidence, history and resolution. The 15 fresh questions use
local first-turn retrieval. Exact matches changed both optional prompts on
8/25 historical and 3/15 fresh inputs (Karpathy 1, Tyson 1 and 2). These
counts measure activation only. Five fresh prompts intentionally ask about
unsupported personal claims. A fallback can be appropriate.

`.venv/bin/python -m evaluation.reasoning.experience_trial` prints the plan.
Only --live spends money. It compares eight matched turns across three modes
with at most 48 draft/review calls and a USD 0.03 reservation-aware cap.
The log .data/experience102.jsonl is exclusive. Stop on failure, inspect
charges and preserve partial records. No automated retry or resolution calls.

Compare answers with mode labels hidden alongside the original question,
history and cited evidence. Flag unsupported attribution first. Score directness,
useful application, fidelity to the documented reasoning and naturalness each
from 0 (absent) through 2 (strong). Record appropriate abstentions separately.
Compare median summed provider time and total settled cost per mode.
The voice prompt also changes claim structure. Differences measure the whole
prompt configuration, not the isolated effect of first-person wording.

## 10.2 · Dilemmas across five personalities

Run `.venv/bin/python -m evaluation.reasoning.dilemmas` for an offline plan.
Only --live sends the synthetic questions and retrieved passages to Luna.
The one-shot run has a USD 0.05 cap and at most 60 calls. With the original
ignored log, run `.venv/bin/python -m evaluation.reasoning.dilemma_report`.
The prior table measures the legacy prompt. The current experience coverage
script counts distinct style prompts independently of exact reasoning matches.

Each personality got the same two dilemmas plus one topic-specific question.
Within each pair the question, top-three E5 passages and reviewer were fixed.
Only 2/15 matched legacy voice cues. Three workers ran 30 drafts in shuffled
order. One trial per prompt, no resolver or persistent conversation.

| Configuration | Delivered incl. partial | First person drafted | First person delivered | Median provider time | USD |
|---|---:|---:|---:|---:|---:|
| Legacy | 12/15 | 1 | 0 | 6.887 s | 0.008425225 |
| Conversational | 13/15 | 12 | 10 | 6.971 s | 0.008624675 |

On peer praise, Marcus examined human benefit and Karpathy suggested a
comparison standard. On job progress, several answers shared a similar opening.
The reviewer withheld the new Graham job answer and Socrates praise answer.
It accepted an erroneous attribution to Cebes in Phaedo passage 10720.
These are delivery and wording metrics, not a blind preference or accuracy score.

### Dialogue attribution control

For a paid reviewer-only replay of the six saved Socrates drafts, use
`.venv/bin/python -m evaluation.reasoning.dialogue_check --live` with the
same index and original log. The experimental prompt asks the reviewer to
trace speaker changes. It still accepted the Cebes attribution (socrates-2,
new). Cebes asks the closing question in passage 10720. The intervening
recollection is not his. Two previously delivered answers were withheld
and another was shortened. The six calls cost USD 0.001769800. This change
stays out of production. Speaker boundaries remain unresolved.

### Phase 10.2 MVP follow-up

In voice mode, a missing first-person marker or a self-name in reviewed prose can
trigger one constrained edit and one new review. An unsuccessful optional edit
keeps the original reviewed answer. Rejected drafts were captured locally during
evaluation only. The earlier 15-pair results predate this change.

A live replay of the mixed-perspective Marcus draft kept its citation and passed
review after editing (USD 0.000439300, excluding original generation). For the
Phaedo excerpt above, a manually checked speaker note is tied to the exact text
and supplied to generation and review. A fresh Socrates honesty trial attributed
the recollection to Socrates. Review withheld the analogy as unsupported
(USD 0.000590725). This is one abstention. Other dialogue passages still need
independent verification.
