# Agora

Conversations across centuries, grounded in sources.

**Milestone 5.5** covers 382 sources across five people in one local SQLite
collection. Search with BM25, dense embeddings or hybrid retrieval. Each result
identifies its source, author and position. The CLI retrieves evidence only.

## Run locally

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) if needed, then
run these commands from this project directory:

```bash
uv sync --locked
uv run agora ingest
uv run agora search "Why fear death?"
uv run agora search "What is an unexamined life?" --limit 3
uv run agora info
```

The first ingest needs internet access. Later searches run locally without API keys
or model downloads. Commands also work directly through `.venv/bin/agora` after setup.

For a previously downloaded **complete Gutenberg edition**, including its header:

```bash
uv run agora --data-dir .data ingest --file /absolute/path/to/pg1656.txt
uv run agora search "Who asked the oracle?" --json
```

`--data-dir` goes before the subcommand; the default `.data` is relative to the
current working directory. `.data/agora.db` contains metadata and chunks.
`.data/raw/` retains the original download with its attribution and license. These
generated files are ignored by Git. Reingestion replaces the index; it does not
append duplicate chunks. See the two-source setup below to add Karpathy.

## Milestone 5.7 · Indexed retrieval and GPU benchmarks

[Performance report and reproduction](evaluation/performance/README.md)

New builds persist BM25 postings. To upgrade an existing multi-source snapshot
without re-embedding, run `.venv/bin/agora lexical`. Hybrid search accepts
`--parallel`, `--depth 20` and `--dense-weight 1.5` as optional controls.

## Milestone 5.6.3 · Candidate depth and reranking

[Shortlist analysis](evaluation/depth/README.md) · [Cross-encoder experiment](evaluation/rerank/README.md)

E5 reached known evidence on 45 of 50 questions at depth 20. Reranking those
candidates raised top-three hits from 38 to 40 with 1.85 seconds of additional
median CPU latency. The reranker is local and opt-in.

## Milestone 5.6.2 · Dense encoder comparison

[Four-model benchmark](evaluation/encoders/README.md) · [Per-person results](evaluation/encoders/report.json)

BGE found supporting evidence in the top three for 39 of 50 questions. E5 and
both MiniLM variants each hit 38. E5 remains the dense encoder and BM25 remains
the default search method.

## Milestone 5.6 · Retrieval evaluation pilot

[Methods, limitations and reproduction](evaluation/pilot/README.md) · [Results](evaluation/pilot/report.json)

Across 50 development questions, at least one supporting passage appeared in the
top three for 38 questions with E5, 37 with hybrid and 32 with BM25. These are
AI-reviewed pilot results. The default remains BM25.

## Milestone 5.5 · Search five people

The [source manifest](src/agora/library.json) adds 346 entries to the original 36.
An entry can represent a book, an episode or one quoted post. See the
[local audit totals](evaluation/corpus55.json) for passage counts by person.

| Person | Added material |
| --- | --- |
| Marcus Aurelius | All 12 books of *Meditations* in the [Casaubon](https://www.gutenberg.org/ebooks/2680) and [Long](https://www.gutenberg.org/ebooks/15877) translations, plus four letters to Fronto grouped as one source |
| Paul Graham | 231 [essays](https://www.paulgraham.com/articles.html), [On Lisp](https://www.paulgraham.com/lib/paulgraham/onlisp.pdf), two interviews and one X excerpt |
| Neil deGrasse Tyson | 51 essays, six letters, four speeches, 33 StarTalk episodes, one interview, two [book excerpts](https://www.cbsnews.com/news/book-excerpt-neil-degrasse-tyson-astrophysics-for-people-in-a-hurry/) in one source and 12 X excerpts from one film thread |

Use a single source for a quick trial. For a full build, install
`pdftotext` (Ubuntu package `poppler-utils`) to read the pinned *On Lisp* PDF.
The parser checks the PDF hash before invoking Poppler. Text extraction can
vary across Poppler versions. Downloaded pages and vectors stay in `.data/`.

```bash
uv sync --locked --extra dense
.venv/bin/agora ingest --person aurelius
.venv/bin/agora search "virtue" --source meditations-long
.venv/bin/agora ingest --all
.venv/bin/agora embed
.venv/bin/python -m agora.audit
.venv/bin/agora conversations
.venv/bin/agora search "How do founders find startup ideas?" --person graham --method hybrid
.venv/bin/agora search "dark energy" --person tyson --kind podcast --method dense
```

Bulk ingest fetches missing entries, sharing one download per URL within a run.
An unavailable page or changed passage can stop a build. The prior snapshot
stays intact. Use `ingest --source SLUG --file PATH` for a matching local edition.
Run embed and then conversations after changing the collection.

- When both translations are indexed, broad searches use Casaubon to avoid
  returning one thought twice. Select `--source meditations-long` for Long.
- StarTalk speaker numbers vary by episode. The parser finds Tyson’s spoken
  introduction and groups his captions with block start times. Automated speaker
  labels can be wrong. Check the linked recording before quoting a passage.
- The three new interviews retain guest passages only. Conversation mode still
  covers the seven sources listed below. The X excerpts have original post links
  and are a small convenience sample.
- The audit checks extracted text, offsets and attribution metadata. It cannot
  establish completeness, speaker accuracy or retrieval quality. The older
  evaluation scores apply only to their original datasets.

## Milestone 5.4 · Search conversations with the previous speaker’s context

Open the [interactive conversation guide](docs/conversation.html) to change the
context weight and replay the measured rankings.

The ordinary search still defaults to BM25. Build the conversation tables after
the main index. A replacement from ingest or embed clears the derived tables.
Only the conversation build requires E5 here. It can also follow a plain ingest.

```bash
uv sync --locked --extra dense
.venv/bin/agora ingest --all
.venv/bin/agora conversations
.venv/bin/agora search "Can you work remotely?" --conversation --kind podcast
.venv/bin/agora search "Is cookery an art?" --strategy combined --source gorgias --json
.venv/bin/agora search "What does virtue mean?" --strategy answer --person socrates
.venv/bin/python -m agora.evaluate_conversations
```

The separate tables cover Dwarkesh, No Priors, the Stephanie Zhan interview,
Crito, Euthyphro, Gorgias and Meno. The four dialogues explicitly label Socrates.
The index keeps the printed attribution and excludes narrated Phaedo and the
unlabeled Apology. Each turn has a source-local ordinal, speaker, text, optional
timestamp and a link to the immediately preceding turn if the speaker changed.
This is adjacency, not a claim that the preceding statement was a question.
Each answer window stores its turn ID and word offsets. A continuation paragraph
belongs to the same turn. Standalone uncertainty phrases such as “I don’t know”
remain in the transcript but are excluded as search candidates. This narrow
rule cannot determine whether every other response is factual or useful.

Conversation search uses dense ranking. Each turn competes with its best-scoring
window. Context is returned separately from the evidence text. Three strategies
use the same answer windows and the same E5 query vector.

- `--strategy answer` ranks the answer window alone.
- `--strategy combined` encodes context and answer together per window. When the
  input is too long, keep the end of the prior turn and preserve the full window.
  Fall back to the answer alone if even one context word cannot fit.
- `--conversation` is shorthand for `--strategy separate`. Store one context vector
  per referenced parent and combine cosine scores at query time. The default
  is 70% answer and 30% context. Adjust with `--context-weight 0.2` for example.
  Answers without a parent retain their full answer score.

The build validates the source digests, deduplicates identical encoder inputs
and publishes all three tables in a transaction. The comparison stores both
answer and combined vectors for experimentation. Search currently loads the
filtered conversation matrices into memory. The full-text index is independent.

The [28 provisional questions](evaluation/conversation.tsv) have one AI-selected
target turn each. On 1,193 candidate turns, answer-only, combined and separate
scoring respectively found 11, 15 and 16 targets in the top three. MRR was
0.353, 0.498 and 0.501. These are development diagnostics with no held-out set.
The [report](evaluation/conversation.json) includes each target rank and a
weight sweep in increments of 0.1 for the interactive guide. Recheck with
independent questions and more complete judgments before tuning the weight.

## Milestone 5.3 · Lectures, podcasts, interviews, talks and X excerpts

Open the [interactive media guide](docs/media.html) locally to compare five searches,
inspect the 17 new sources and try filtering out host turns.

The 5.3 snapshot included the earlier 19 written sources plus 17 new entries.
Run these from the repository root to build or expand the collection.

```bash
uv sync --locked --extra dense
.venv/bin/agora ingest --all
.venv/bin/agora embed
.venv/bin/python -m agora.audit
.venv/bin/agora search "coding agents" --kind podcast --method hybrid
.venv/bin/agora search "gradients" --kind lecture --method dense
.venv/bin/agora search "vibe coding" --kind x-excerpt --json
```

Combine `--kind`, `--source` and `--person` to narrow candidates before scoring.
The index contains text from reviewed editions. It does not download audio or video.
The CLI reports the indexed edition and original link separately. In JSON,
`url` is the indexed copy and `original_url` leads to the recording or post.

- Eight [Zero to Hero lectures](https://github.com/karpathy/nn-zero-to-hero)
  use [Whisper transcripts](https://github.com/ckaraneen/whisperzh). Neighboring
  cues are grouped into approximately 125-word blocks. Attribution assumes one lecturer.
- The [Dwarkesh Podcast](https://www.dwarkesh.com/p/andrej-karpathy),
  [No Priors](https://www.youtube.com/watch?v=kwSVtQ7dziU) and
  [Stephanie Zhan interview](https://www.youtube.com/watch?v=96jN2OCOfLs)
  use labeled turns. We retain the guest’s responses and exclude host turns.
  The No Priors edition is a [community transcript](https://gist.github.com/idvorkin-ai-tools/0de1c2615dfb58182ac149cdbec53977).
  The Zhan interview and [YC talk](https://www.youtube.com/watch?v=LCEmiRjPEtQ)
  use The Singju Post. Their dates reflect transcript publication.
- Five X excerpts use attributed quotations on [Simon Willison’s blog](https://simonwillison.net/2025/Feb/6/andrej-karpathy/).
  Each citation must match the expected Karpathy status ID. Dates are UTC dates
  derived from the post IDs. These excerpts may be edited or incomplete. No timeline
  crawl, reply collection, or automatic thread reconstruction occurs.

The [media parsers](src/agora/media.py) verify a digest of extracted text and
timings before indexing. The audit checks stored attribution and word ranges.
A digest detects changes to an edition. It cannot establish transcript accuracy.
Where available, `start_seconds` points to a cue group or the beginning of a
speaker turn. Null means unavailable. Confirm important wording against the original.
The older guides and benchmark reports describe earlier snapshots.

## Milestone 5.2 · Expand both collections

Open the [interactive catalogue](docs/catalog.html) locally to explore 147,892 words,
1,735 E5 passages and eight recorded questions across all three search methods.

The [catalogue](src/agora/catalog.py) includes Plato’s *Apology*, *Crito*,
*Euthyphro*, *Meno*, *Phaedo* and *Gorgias* in Benjamin Jowett’s translation.
These works include other speakers and narration. The Karpathy collection covers
13 posts from his own blog, from CIFAR-10 in 2011 through microgpt in 2026.

```bash
uv sync --locked --extra dense
.venv/bin/agora catalog
.venv/bin/agora ingest --all
.venv/bin/agora embed
.venv/bin/python -m agora.audit
.venv/bin/agora search "Can virtue be taught?" --person socrates --method hybrid
.venv/bin/agora search "policy gradient" --source rl --method dense
.venv/bin/agora search "tokenization" --source microgpt --json
```

The offline audit verifies cached checksums, matches every chunk to its cleaned
source block and checks for missing words. It counts words before overlap.
The catalogue command lists slugs and URLs offline. Bulk ingest reuses originals
whose checksums match and downloads missing entries. It publishes one replacement
only after every source passes validation. An unchanged collection keeps its vectors.
To refresh just one entry, run `agora ingest --source meno`, then embed again.
Changing an article body or the text of a newly added dialogue requires review
of its pinned digest. Inputs stay local. Run one writer at a time.

The five additional dialogues group neighboring turns into blocks of up to 130
words, keeping long paragraphs intact for the window splitter. Printed character
labels stay in the text. Block IDs refer to these groups. A chunk may contain
several voices. Article extraction omits styles, scripts, frames and SVG content.
A source filter restricts ranking before scoring. Combining mismatched person and
source filters produces an error. The five-question comparison and frozen 55-question
benchmark select only `apology` so the original evaluation remains reproducible.

## Milestone 5.1 · Two personalities in one collection

Open the [interactive source guide](docs/collection.html) locally to replay 27 searches.

Run from the repository root. Skip the first ingest if you already have Apology.

```bash
uv sync --locked --extra dense
.venv/bin/agora ingest --source apology
.venv/bin/agora ingest --source recipe
.venv/bin/agora embed
.venv/bin/agora info
.venv/bin/agora search "How should I debug a neural network?" --person karpathy --method hybrid
.venv/bin/agora search "Why fear death?" --person socrates --method dense --json
```

Open the [interactive catalogue](docs/catalog.html) locally to explore 147,892 words,
1,735 E5 passages and eight recorded questions across all three search methods.

The [catalogue](src/agora/catalog.py) maps each slug to a reviewed URL and extractor.
The default source is `apology`. The `recipe` source is Andrej Karpathy’s
[A Recipe for Training Neural Networks](https://karpathy.github.io/2019/04/25/recipe/)
from April 25, 2019. Supply `--source recipe --file page.html` for an offline copy
of the complete page. A changed article body requires review. The extractor
keeps article paragraphs, headings, code and list items as numbered blocks.
Raw sources and the index stay in ignored local storage. Check reuse permissions
before sharing source material.

Each ingest updates one slug, verifies the other cached originals and builds a
replacement snapshot using the collection's window settings. Run one writer at
a time. Ingest clears vectors, so embed again after updates. Legacy Apology
indexes remain readable and upgrade on the next ingest or embed.

SQLite stores personalities → sources → chunks → vectors. A personality groups
relevant evidence. The author is recorded separately and the nullable speaker
field stays empty until verified. Chunk IDs are local to a snapshot. Use the
source slug, checksum and block/word offsets for traceability across rebuilds.

Omit `--person` to rank the entire collection. With it, SQLite scopes candidates
before ranking. Even a scoped result can be irrelevant. For example, E5 ranked
a Karpathy passage about weight decay second for “Why fear death?” in the full
188-passage index. Restricting the query to Socrates removes that distractor.
The older comparison and embedding evaluation still use the Apology subset,
and the latter checks the frozen 120-chunk digest.

## Understand the original Apology pipeline

```text
Reviewed Gutenberg URL
  -> validate edition and isolate Apology's main text
  -> preserve paragraphs; split long paragraphs into word windows
  -> store source metadata and chunks in SQLite
  -> tokenize question and chunks using the same rules
  -> BM25 scoring and stable ranking
  -> print evidence, source, matched keywords, and passage positions
```

1. **Ingestion** (`src/agora/ingest.py`): checks the title, author, translator, ebook
   number, and known opening/closing text. It excludes Jowett's introduction from
   retrieval so editorial commentary is not mixed with the dialogue. Changed or
   incomplete source formats fail explicitly and require inspection.
2. **Chunking**: each short paragraph stays intact. Longer paragraphs become windows
   of at most 180 whitespace-separated words, with 30 words of overlap. Overlap can
   preserve context across boundaries but can also produce repetitive results. Each
   chunk records a 1-based paragraph number and a 0-based, end-exclusive word range.
   These are positions in the cleaned edition, not historical section citations.
   Word counts are not model token counts; the embed command checks the model token limit.
3. **Storage** (`src/agora/storage.py`): SQLite is the persistent source of truth.
   It records the source URL, download checksum, time, and chunking version/settings.
   A replacement index is built in a temporary directory before publication, keeping
   a prior successful index intact if extraction or database construction fails.
4. **Search** (`src/agora/retrieval.py`): `rank_bm25` scores tokenized chunks. BM25
   rewards matching query terms using term frequency, inverse document frequency,
   and document-length normalization. It does not understand synonyms. We rebuild
   this small in-memory BM25 index per command; SQLite itself is not doing the ranking.
   Only chunks containing a query keyword are eligible. Scores are relative ranking
   values, not probabilities or measures of factual confidence.
5. **CLI** (`src/agora/cli.py`): connects these parts and shows evidence you can inspect.
   Start here to follow the complete flow.

Try comparing `"fear death"` with `"dread mortality"`. Different words can express
the same meaning, but keyword retrieval may miss the connection. This gives us a
concrete problem to measure when we introduce semantic search.

## Source and attribution

- [Project Gutenberg ebook 1656](https://www.gutenberg.org/ebooks/1656)
- Work: *Apology*; author: **Plato**; translator: **Benjamin Jowett**.
- Personality discussed: **Socrates**. This is Plato's portrayal of Socrates, not a
  book authored by Socrates or a verified transcript of his words.
- The unmodified download retains the Project Gutenberg license and notices.
  See the source edition for reuse terms. The book is downloaded, not bundled here.
- The checksum records downloaded bytes; it is not a comparison against an
  independently verified publisher checksum.

## Verify

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Tests use synthetic text and temporary databases, with no internet dependency. They
cover source validation, chunk coverage and overlap, source attribution, persistence,
failed rebuild protection, retrieval ranking, no-match behavior, and the CLI flow.
Passing tests establishes functional behavior, not retrieval accuracy on real questions.

Manual smoke checks on December 19, 2026, using the downloaded edition (75 paragraphs,
120 chunks):

| Question | Top paragraph | Observation |
| --- | --- | --- |
| Why fear death? | 56 | Contains the argument about fearing the unknown. |
| What is an unexamined life? | 68 | Contains the relevant statement. |
| Who asked the oracle? | 6 | Names Chaerephon and describes his question. |
| Why a gadfly? | 58 | Contains the gadfly and steed analogy. |
| Why dread mortality? | 2 | Matches "dread" about accusers; misses the intended death passage. |

These are exploratory checks, not an accuracy benchmark. The last query demonstrates
a real lexical-retrieval failure. Full retrieved passages are saved locally in
`.data/retrieval-smoke.json`; this generated report is ignored by Git.

## Milestone 2 · Semantic search

After ingesting the edition, run the following from the repository root.

```bash
uv sync --locked --extra dense
.venv/bin/agora embed
.venv/bin/agora search "Why dread mortality?" --method dense
.venv/bin/agora search "Why dread mortality?" --method bm25
.venv/bin/python -m agora.compare
```

The first embed downloads a pinned E5-small-v2 revision to .data/models.
Use `agora embed --model minilm` to replay the original practice results.
Search uses local weights. Use HF_HUB_OFFLINE=1 for an offline rebuild with cached weights.
A plain uv sync removes optional dependencies. Repeat the dense sync to restore them.
Running ingest replaces the index and clears embeddings. Run embed again afterward.

The embed command rechecks the stored source checksum, shortens any word windows
exceeding 256 tokens including special tokens, and atomically replaces the SQLite
index. Both methods then search the same passages. Each chunk has a unit-length
384-dimensional float32 vector. Dense search checks model revision and vector
integrity and ranks every passage by dot product with the normalized question.
BM25 remains the default. A dense result can be unrelated even when ranked first.

The comparison writes .data/comparison.json. A hit means at least one of the
first three chunks comes from the designated paragraph. The five practice cases
gave BM25 4/5 and MiniLM 1/5. Each has only one labeled paragraph. This small
diagnostic cannot establish overall retrieval quality. Timings include BM25
index construction per query and dense query encoding, excluding disk reads
and model startup. For an interactive explanation open [the MiniLM guide](docs/minilm.html)
locally in a browser.

## Milestone 3 · Hybrid search

After embedding, run these from the project root.

```bash
.venv/bin/agora search "Who asked the oracle?" --method hybrid --limit 4
.venv/bin/agora search "Why dread mortality?" --method hybrid --depth 10 --json
.venv/bin/python -m agora.compare
```

Hybrid search combines up to ten chunks from each method by default. Each list
contributes 1 / (60 + one-based rank) for each chunk it contains. Ties go to
the lower chunk ID. The CLI shows both source ranks. A dash indicates no vote.
Use --depth to change the candidate count per method and --limit to control
the returned count (at most depth). BM25 remains the default.

On our five practice queries, hybrid with MiniLM found the target paragraph in the first
three chunks for 3/5, versus BM25 4/5 and MiniLM 1/5. The oracle answer fell
to fourth. Depth 10 was chosen after seeing these examples. Treat them as
development diagnostics. The comparison report includes all three rankings,
candidate IDs and warm median query times.

Open the [interactive hybrid search guide](docs/hybrid.html) locally to replay
the five questions and vary the candidate depth and displayed result count.

## Milestone 4 · Choosing the embedding model

`agora embed` now selects E5-small-v2. Switch with `--model minilm`, `--model multiqa`,
`--model e5` or `--model bge`. Each rebuild replaces the local vectors. Dense and
hybrid search read the stored model version, so existing MiniLM indexes still work.
BM25 is still the default search method. The comparison below measures dense search.

| Model | Selection MRR | Held-out MRR | Hit@3 | Recall@5 | nDCG@10 |
|---|---:|---:|---:|---:|---:|
| E5-small-v2 | .744 | .676 | 14/20 | .750 | .664 |
| BGE-small-en-v1.5 | .700 | .593 | 14/20 | .667 | .596 |
| multi-qa-MiniLM-L6-cos-v1 | .672 | .505 | 12/20 | .542 | .512 |
| all-MiniLM-L6-v2 | .710 | .448 | 9/20 | .525 | .484 |

The last four columns use 20 held-out questions. We chose the highest mean
reciprocal rank on 35 selection questions, with Hit@3 as a tiebreaker. MRR
averages 1 / first relevant rank. Hit@3 counts questions with any target in
the top three. Recall@5 measures the fraction of targets found. nDCG@10
rewards early placement of all labeled chunks using binary relevance.

The [questions and chunk labels](evaluation/questions.tsv) are AI-authored
and provisional. The questions differ across splits, but they cover the same
book and some evidence overlaps. Other valid answers may be missing. Review
the labels and test fresh questions before generalizing to another corpus.

### Reproduce from the project root on Linux

Use the default ingestion settings and run `agora embed` first. The evaluator
checks the IDs and text of all 120 passages against a fixed digest. Each worker
builds its own in-memory vectors using the pinned model and its input prompts.
The first run needs network access for uncached models. Reports overwrite
the corresponding JSON files under evaluation.

```bash
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
.venv/bin/python -m agora.evaluate dev --download
.venv/bin/python -m agora.evaluate test
.venv/bin/python -m agora.evaluate time
```

Quality runs use four parallel processes. Timing runs use one process at a
time on an Intel i5-13500H here. Index time covers passage encoding. Query
times cover encoding and ranking for one pass over 55 questions after warmup,
excluding startup and disk reads. Peak RSS includes the whole worker. See
[selection](evaluation/dev.json), [held-out](evaluation/test.json) and
[timing](evaluation/time.json) for the recorded runs.

Open the [interactive embedding comparison](docs/embeddings.html) locally to replay
all 55 questions, adjust the cutoff and inspect the recorded timing and quality scores.

### Ask evidence preview (6.1)

```sh
.venv/bin/agora ask --person socrates "Why fear death?"
.venv/bin/agora ask --person karpathy --rerank "How do transformers work?"
```

This offline command prints three scoped E5 passages as JSON. Optional reranking
requires the local pilot cross-encoder and selects three from twenty. E1–E3 are
local to this request. Use source ID, edition URL and paragraph/word offsets
for provenance. A source account such as Plato's dialogue is indirect evidence.

The Python generator interface accepts separate instructions and JSON data.
An empty claims list means insufficient evidence. Citation lookup and exact
quote checks cannot establish that prose follows from a passage or detect every
embedded quotation. Hosted generation requires explicit opt-in.

For local Gateway authentication, link the intended project and run
`vercel env pull .env.agora.local --environment=development` to refresh the
temporary OIDC token. Keep this file private. Offline previews never load it.

### Hosted answers (6.2)

From the editable checkout root, run
`.venv/bin/agora ask --live --person graham "Why do things that don't scale?"`.
By default this sends the question and three passages with metadata to Gemini 2.5 Flash-Lite
via Vercel Gateway. The JSON includes claims, request-local source references,
passages, and billing. Check cited passages before relying on a claim.

The cumulative USD 1 budget lives in `.data/gateway.sqlite3` in this checkout,
independent of --data-dir. Preserve this file across runs. Other checkouts
and clients do not share it. Vercel's project budget is a second, soft limit.
For Gemini generation, check catalog rates and reserve the entire input window
plus 1,024 output tokens ($0.1052672). This deliberately stops early near
the cap. Settle at the higher of list-price usage or reported cost, rounded
up to nanodollars. Missing usage, timeouts and HTTP failures leave the hold
in place. No automatic retries. A malformed answer can still incur charges.

### Claim review (6.5.3)

The live CLI drafts with Gemini 2.5 Flash-Lite and reviews nonempty,
structurally valid drafts with GPT-6 Luna through Vercel. Each call has
a separate budget reservation. Luna uses a short-request limit of 24,000
serialized bytes and reserves twice the cost of 32,000 input and 2,048
output tokens. Billing lists the model per call. A review failure can
still leave a paid draft. No automatic retries.

The reviewer checks evidence support and relevance separately. An empty
draft is `insufficient`. A supported standalone answer can retain background.
If a sibling claim fails, only supported independent answers survive and
the result is `partial`. With no such answer the result is `withheld`.
The CLI returns only retained claims and their sources. Review IDs refer
to the original draft order. Malformed reviews fail closed. Quoted terms
of up to four words must occur in a cited passage. Direct quotations still
require exact text and attribution. See the [review audit](evaluation/reviewer/README.md).

### Expanded retrieval (6.5.2)

```sh
.venv/bin/agora ask --expand --person socrates "Who went to Delphi to ask about Socrates?"
.venv/bin/agora ask --expand --rerank --person aurelius "What can the passage about possessing many slaves tell us about Marcus's attitude to slavery?"
```

Both modes keep the first three E5 passages and append up to three other
chunks. The default expansion uses reciprocal rank fusion over ten BM25 and
ten E5 candidates. Adding --rerank instead scores the union of the first
twenty from each method with the local cross-encoder. Only the original
anchors have cosine scores. Added passages identify their retrieval method.
With --live this sends up to six passages and can increase token usage.
Without --expand the existing three-passage behavior is unchanged.
See the [retrieval comparison](evaluation/recovery/README.md).
