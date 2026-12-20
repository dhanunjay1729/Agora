# 6.4 · Fixed evidence pilot

Run `.venv/bin/python evaluation/generation/view.py` from the checkout root
to reconstruct the nine chunks from the local corpus, check the prompt hashes
and structural verdicts, and build the private reader at `.data/compare64.html`.
No API calls are needed. The original three development questions were used
during prompt tuning. These results cannot establish a production winner.

Each provider received the same system and user messages for a given question.
Provider defaults for sampling and reasoning can differ. No second AI judge
was used. The reader shows draft text even when local rules rejected it.
The live CLI still requires semantic review and uses the existing Gemini route.

The first pass used 1,024 output tokens and JSON object mode. Luna returned
three structurally valid drafts. Haiku on Socrates and DeepSeek on Graham
returned incomplete drafts. Gemini used a nested object for the Socrates
citation. The ID itself was correct. Nano returned HTTP 400, Qwen returned
usage outside the accepted bounds, and Grok timed out on the initial question.
Each of those three routes stopped there. A second Nano request also returned
400. All four ambiguous or rejected calls retain their budget reservations.

Files ending in .retry.json have a 2,048 token ceiling. Qwen and Grok requested
reasoning effort none. Nano used max_completion_tokens and omitted JSON mode.
These recoveries are separate observations, not first-pass successes. Nano
on Graham used quotation marks in prose and failed local validation.
19 of 21 completed drafts passed structural checks. No statistical ranking
or controlled latency comparison is justified.

## What to inspect

- Socrates, Apology E3. Claude's completed draft reverses Achilles' preference.
  Its truncated attempt got the direction right. DeepSeek distinguishes the
  accounts from its inference. Grok makes the same distinction more briefly.
- Aurelius, Meditations E1. Nano connects anger with the common good by
  combining adjacent passages. The comparison with illness concerns error
  and false opinion. DeepSeek preserves this argument. Luna condenses it.
- Graham, Superlinear Returns E1. Grok and Luna capture the mechanism in
  one sentence. Qwen adds the founder assumption from E2. Claude explicitly
  qualifies Graham's argument but digresses into learning.

For deliberate paid runs, run.py requires --live. It skips existing output
files, pins one route per model, checks live rates and uses Agora's ledger.
Use --recovery for missing or truncated cases. Each model stops on a transport
or accounting error. Inspect the ledger before retrying. The script assumes
short text-only inputs with framing under 18k tokens and rejects bodies
over 10k bytes. It does not authorize changing the project budget.
