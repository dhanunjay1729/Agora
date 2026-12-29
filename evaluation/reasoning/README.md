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
Live chat does not consume these profiles.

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
fail on missing citations. Default chat is unchanged. Multi-turn and final
evaluation are pending discussion of this failure.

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

The current reviewer explicitly excludes history as support. A proposed next
experiment would separate transcript verification from passage verification.
History can establish what an earlier reply said, never that its content was
true or historically attributable. Phase 7.8 is paused for that decision.
