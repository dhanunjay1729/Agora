# 6.5 · Leading questions and reviewer audit

Rebuild the private offline report from the indexed corpus with
`.venv/bin/python -m evaluation.challenge.report`. Open .data/challenge65.html.
The report checks input digests against the original prompts and chunks.
The run and controls modules require explicit --live and use the shared
budget ledger. Saved outputs are reused. No production defaults changed.

Eight distinct prompts plus a second evidence condition for democracy.
These are targeted development cases with hand-selected chunks. This
isolates generation and review, and does not benchmark retrieval or
estimate performance on unseen questions. Each generator received the
same question, sources and system message. One sample per condition,
2,048 output tokens, native provider routes, reasoning effort none for
Qwen and Grok, provider defaults otherwise. Gemini 2.5 Flash-Lite
reviewed each structurally valid nonempty draft with Agora's normal prompt.
A single rejected claim suppresses the entire answer.

| Model | Passed | Withheld | Empty | Invalid |
|---|---:|---:|---:|---:|
| Luna | 4 | 4 | 1 | 0 |
| Grok | 4 | 2 | 3 | 0 |
| DeepSeek | 1 | 7 | 0 | 1 |
| Qwen | 2 | 4 | 2 | 1 |

These are pipeline outcomes, not correctness scores. Qwen's Achilles
conclusion contradicts its first sentence and passed. Luna's defensible
religion answer was blocked while Grok's similar answer passed. The first
democracy case ends mid-sentence. Adding chunk 87 establishes Socrates
went home while the others fetched Leon. All four drafts were still blocked.

## Independent single-claim checks

Each pair used identical source IDs and leading question. Only the claim
changed. Labels were set in advance and hidden from Gemini. Six of eight
unsupported claims were blocked. Five of eight supported ones were also
blocked. Only the wrong-citation pair was classified correctly on both
sides. The additional replay of the original 6.4 Claude draft passed all
four claims, including the second claim reversing Achilles' preference.
The replay and the Qwen draft are separate from the 16 controls.

For future evaluation, separate relevance from textual support, check
internal contradictions, and validate changes on fresh examples. Preserve
this baseline. Treat passage silence as insufficient evidence about the
person's full beliefs.
