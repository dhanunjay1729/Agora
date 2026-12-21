# 6.5.3 · Evidence and relevance audit

Run `.venv/bin/python -m evaluation.reviewer.report` from the checkout root
to build `.data/reviewer.html` offline from the local index and stored decisions.
The reader includes 11 drafts and 28 controls. The live run module requires
--live and skips saved records. Keep the original result directories intact.

Reviewers receive claims without labels. The old prompt and original votes
come from the challenge run. The two routing examples and 12 fresh controls
had no old votes, so the old Gemini reviewer was run on those inputs too.
The fresh pairs were written before the first paid call. Each pair is sent
one claim at a time against identical evidence. The new prompt supplies only
the cited passages and their attribution metadata. Both Gemini and Luna
were tested through Vercel with the new schema. Gemini failed the strict
response contract on 25 of 39 replays. Null results denote invalid responses,
never correct rejections. Luna returned 39 valid responses. These comparisons
change both prompt and model, with provider-specific output limits and sampling.

| Factual support | Old Gemini | New Luna |
|---|---:|---:|
| Original supported claims recognized | 3/8 | 8/8 |
| Original incorrect claims caught | 6/8 | 8/8 |
| Fresh supported claims recognized | 6/6 | 5/6 |
| Fresh incorrect claims caught | 5/6 | 6/6 |

Four of the eight supported original claims provide background only.
Recognizing a fact does not mean it answers the question. The fresh trial
case counts as a miss under the original label. The reviewer objected to
the unnamed pronoun in chunk 100. Chunk 102 names Meletus, but was not
provided. Keep this example for testing attribution and insufficient context.

The 11 selected drafts are a regression set, not a representative sample.
Seven originally withheld drafts were returned intact. The two Achilles
drafts retained valid claims and dropped the reversed preference. Both
wrong-question drafts were withheld. Check reviewer explanations against
the cited passages. For example, the political control's new rationale
infers a refusal beyond the clipped excerpt even though it correctly rejects
the endorsement of oligarchy. Model reasons are for inspection only and
are never inserted into the live answer.

The old offline validator retains its strict quote policy for reproducible
6.4–6.5.2 replays. Live review permits short terms checked against the
cited text. A bad citation or malformed draft still fails the whole draft.
