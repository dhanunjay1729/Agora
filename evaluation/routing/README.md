# 6.5.1 · Optional routing replay

Use `.venv/bin/python -m evaluation.routing.view` in the editable checkout
to rebuild .data/routing.html locally. It checks the saved prompt and chunk
hashes and revalidates each draft. No network calls are required.

The 100 prompts include 20 per person, with scoped E5 top three, no reranker,
the 6.3 system prompt, 2,048 output tokens and no AI reviewer. Each model saw
the same retrieved input. Qwen 3.7 Flash used Alibaba with reasoning off and
GPT-6 Luna used OpenAI defaults, both through Vercel. There are 199 completed
responses and one recorded Qwen HTTP 400 on tyson05. The same question failed
twice. A separate HTTP 503 was followed by a successful resumed run. Three
additional holds remain in the ledger. Known cost totals exclude unknown
charges. The project ceiling remains unchanged.

## Replay findings

| Strategy | Nonempty valid | Empty | Invalid | HTTP error | Calls | Median seconds |
|---|---:|---:|---:|---:|---:|---:|
| Luna | 81 | 17 | 2 | 0 | 100 | 2.76 |
| Qwen | 73 | 21 | 5 | 1 | 100 | 2.02 |
| Qwen then Luna on nonanswer | 83 | 15 | 2 | 0 | 127 | 2.45 |
| Question and evidence rule | 80 | 15 | 4 | 1 | 100 | 2.48 |

These are simulated choices over paired drafts. Add sequential request times
for fallback, omit missing timings, and exclude retrieval and review latency.
The rule picks Luna for selected words, at least 15 words or top cosine below
0.85. These are exploratory heuristics. The 20 pilot prompts informed design.
On the other 80, valid counts were 66, 61, 68 and 66 respectively. The
questions overlap past development topics and are not traffic measurements.

## Manual audit of the difference

- socrates02 asks what the prosecutors wanted. Qwen supplies the defendant's
  own proposed fine from chunk 106. Luna abstains.
- tyson03 asks how light speed relates to a light-year. Qwen discusses time
  dilation instead of the distance light travels in a year. Luna abstains.
- Those two cases are the entire gain in answer count for cheap-first over
  Luna. Both would evade a retry based only on schema and citation IDs.
- karpathy02 illustrates a useful retry. Qwen abstains. Luna recovers the
  names dataset from chunk 2984. On graham01 both explain ramen profitability
  but the quote-mark check rejects both. On aurelius15 retrieval missed the
  literal slave-ownership passage (2095), returning a metaphor instead.
- For all ten deliberately missing-evidence cases neither model supplied
  the requested invented detail. Luna explained the missing date once.
  Other than that both returned empty claims. Empty claims can also mean
  weak retrieval, so this is not a refusal-rate estimate.

Keep escalation optional. The cheap-first replay used about 56% less known
generation spend, but the comparison does not establish equivalent accuracy.
These are targeted spot checks, not exhaustive claim grades. Do not deploy
the rule based on the number of nonempty drafts.

## Running another experiment

The run module accepts prepare (offline), pilot --live and full --live (paid).
It resumes from .data/routing, so preserve those files and use a separate
output directory for independent experiments. The compare module rebuilds
results.json from the local drafts. Paid calls reserve twice the checked
rate for 18k prompt and 2,048 completion tokens with a 10k-byte body limit.
Unknown charges keep their reservations. No live chat settings are changed.
