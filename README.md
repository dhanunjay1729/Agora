# Agora

**What would Marcus Aurelius say to you after a bad day?**

Agora lets you have a virtual conversation with people whose ideas you want to
understand. Ask a question in your own words and get a sense of how they might
answer, with citations you can follow back to the books, essays or conversations
that shaped the response.

Ask Marcus about criticism, for example, and you can trace the answer back to
a passage in *Meditations* that he wrote for himself.

## Who you can talk to

The [collection](evaluation/corpus55.json) currently spans **382 sources and 14,461 passages**.

| Domain | People |
| --- | --- |
| Philosophy | Socrates, Marcus Aurelius |
| Artificial intelligence | Andrej Karpathy |
| Startups | Paul Graham |
| Astrophysics | Neil deGrasse Tyson |

## How it works

Agora uses **retrieval-augmented generation (RAG)** to ground each conversation
in material specific to the person you choose.

1. **Data ingestion.** Agora downloads books, essays and transcripts from a
   [curated catalog](src/agora/library.json). Each format needs different handling.
   For Plato’s *Apology*, the parser removes the translator’s introduction.
   For interviews, speaker labels help separate the guest’s words from the host’s.
2. **Chunking and indexing.** Agora splits the text into overlapping passages,
   keeps their attribution and location in SQLite, and generates E5 embeddings
   for semantic search.
3. **Retrieval.** Agora searches the selected person’s collection using cosine
   similarity. Optional hybrid search combines semantic and BM25 keyword rankings
   with reciprocal rank fusion. A cross-encoder can rerank the shortlist by
   reading each passage alongside the question.
4. **Generation and review.** The model drafts an answer with citations.
   Agora checks the references and quoted text, then a second pass checks each
   claim for support and relevance. If the evidence is thin, Agora can give a
   partial answer or withhold it.

## Chat in the terminal

With the E5 model and index installed, start an offline session from the repository root.

```sh
.venv/bin/agora chat --person tyson
```

Try “Explain dark energy.” followed by “What does it do?” The terminal shows
the search query and passages. Offline previews keep the previous question in
memory only. They create a session ID but never save the preview as a turn.

For **paid** answers, add `--live`. This sends your question, recent conversation
context and retrieved evidence to Luna through Vercel Gateway for drafting and
review. Adding `--resolve` also enables a paid resolution call on follow-ups
with usable history. The terminal shows settled charges per turn. Failed calls
may leave reservations in the shared ledger. No command automatically retries.

```sh
.venv/bin/agora chat --person karpathy --live --resolve
.venv/bin/agora chat --resume SESSION_ID
```

For experimental simulated speech, run `.venv/bin/agora chat --person socrates --live --voice`
from this checkout. Voice guidance activates only when a retrieved passage
matches the compiled profile. First-person interpretations are simulated.
A reference like `H1C1` identifies the first claim in the previous assistant
turn. It supports a statement about the conversation only. Use `/sources N`
to inspect the saved reply or the source passages for turn N.
See the [Phase 7 results](evaluation/reasoning/README.md#78--fresh-scenarios-and-transcript-checks).

Copy the session ID printed at startup. Resuming defaults to offline mode.
Completed live turns are stored locally in `.data/chat.sqlite3` in plain text.
Clarification prompts ask you to rephrase and do not create a saved turn.

| Command | Effect |
| --- | --- |
| `/history` | Show saved questions, answer status, claims and citation numbers. |
| `/sources 2` | Check turn 2's citations against the current index and print the passages. |
| `/new` | Start a separate session for the same person and keep the current mode. |
| `/help` | List commands. |
| `/exit` | Leave the session. Ctrl-D and Ctrl-C also exit. |

## What’s next

Launch a portrait gallery organized by domain, with a conversation view that
lets you open cited passages alongside the chat.

[Search benchmarks](evaluation/performance/README.md) · [Answer comparisons](evaluation/final/README.md)

## Milestones 6.6.2–6.6.5 · Staging untrusted sources

`discover` writes JSON to stdout. It never adds sources to the reviewed collection.
Use separate output filenames for separate runs. Start with an offline plan or
replay the December pilot from its original response files and numbered snapshots.

```bash
.venv/bin/agora discover --person graham
.venv/bin/agora discover --person "Richard Feynman" --topic "university lecture archives"
.venv/bin/agora discover --replay .data/parallel-pilot > .data/discovery-replay.json
```

To fetch public pages directly, supply one or more seeds. The default page limit
is 10 (maximum 50), with one level of same-host links (maximum two). Robots and
redirect requests are additional. HTTP links are upgraded to HTTPS. The crawler
pins public IPs, checks robots.txt, declines cross-host redirects and caps each
response at 5 MB. It follows text links in document order. It does not render JS.

```bash
.venv/bin/agora discover --person graham --seed https://www.paulgraham.com/articles.html --limit 3
```

**Paid option** Add `--parallel` instead of seeds to send one Luna request per
topic (up to three) through Vercel with Parallel Fast configured, then fetch
the returned URLs. Use `--topic` to narrow the search. The page limit does not
limit paid requests. Each uses the existing cumulative ledger and reserves
$0.0076 before inference. Uncertain calls retain their holds. Live search is
disabled after January 31, 2027 pending pricing review. The model supplies links,
so check them before trusting them. The simulated Gateway test incurs no charges.

Each page has a status. A candidate passed basic checks only. Inspect flagged
pages for speaker boundaries, incomplete text, indexes and encoding issues.
Unusable and failed pages include blocks and missing downloads. Registered means
a matching catalog URL, not matching contents. Exact normalized text duplicates
reference the first URL in the batch. For 100–150,000 words, a bottom-256 sample
of five-word hashes flags likely overlap at 85% sample Jaccard similarity with
at least 60 distinct sampled sequences. Similar pages remain separate. Review
translations, speakers, authorship, rights and completeness before any import.

The December pilot replay yielded 6 candidates, 11 to inspect, 4 unusable and
1 missing snapshot. These are triage outcomes on development examples, not
independent accuracy measurements. HTML and plain text are supported. PDF,
audio, video and automatic approval are outside this staging command.

## 6.6.5.1–2 · Link priority and correspondence staging

Discovery visits explicit seeds first, then ranks same-host links before applying
the per-parent cap. At each depth it defers navigation and locale switches,
shares slots between parent pages and prefers likely documents. Ties preserve
page order. These URL heuristics can still miss relevant pages. Letter headings
trigger attribution review in generic discovery.

The [Read Aurelius index](https://readaurelius.org/fronto) has a separate
adapter for the Haines correspondence. The bounded archive command handles
the 213 listed IDs independently of the ordinary discovery page limit.

```bash
.venv/bin/agora fronto --download
.venv/bin/agora fronto
```

The first command caches missing HTML sequentially using the public-page
crawler. The second rebuilds the report offline. Both write only to
`<data-dir>/fronto-stage/`. Use a fresh data directory to refresh the index.
Inspect the summary for failures. An absent page is a failed row, and an
unexpected index stops processing. The command does not call an LLM.

`letters.json` contains the source URL, index labels, page heading, hashes,
body text and flags. Direct and contextual mean Marcus is listed as sender
and recipient respectively. Other correspondents stay separate. Missing
relationships, conflicting headings and detected salutation conflicts require
review. Index and heading are from one edition, so agreement cannot prove
authorship. Ellipses and short texts are warnings only. Exact normalized
duplicates are flagged within this run. Other translations require separate
comparison. No record is approved or included in retrieval.

## 6.6.7 · Incremental experimental indexing

**6.6.6 remains deferred.** Before any promotion to the trusted corpus, implement
human review with batch decisions, individual exceptions, attribution checks,
rejection reasons and persistent approval history. Experimental imports always
set approval to false. Ordinary search and live answers never read this index.

```bash
# Rebuild staged JSON from the cached correspondence, then sync locally.
.venv/bin/agora fronto
.venv/bin/agora experiment sync
.venv/bin/agora experiment search "my sister was ill" --method hybrid
.venv/bin/agora experiment search "grief" --role contextual
```

The default collection requires all 213 Fronto entries. Search defaults to
letters attributed to Marcus. Incoming, other and uncertain entries require
explicit selection with --role. Direct is an archive label, not verification.
The existing local E5 checkpoint is required for changes and semantic queries.
No downloads, hosted inference or approval take place.

To experiment with another personality, supply a complete discovery JSON array
or a Parallel response containing pages. Use a separate collection per person.
The entire collection is searched as unverified. Filter failed or unusable
downloads before supplying the snapshot. Duplicate pages retain provenance and
can rank separately even though equal passage text shares one vector.

```bash
.venv/bin/agora experiment sync --collection graham --input .data/discovery-graham-final.json
.venv/bin/agora experiment search --collection graham "work"
```

Each sync compares the supplied snapshot with the named collection in
`.data/experimental.sqlite3`. URLs identify documents. Content, metadata,
chunk policy, model and BM25 version determine whether a document changes.
The importer only chunks changed documents and encodes missing passage texts.
A change refreshes BM25 weights across the affected roles because document
frequencies and average length can change. SQLite commits the documents,
vectors and postings together. A second sync of unchanged input skips E5.
Missing URLs abort by default. Only use --prune for a deliberately reduced
complete snapshot. Empty snapshots and incomplete Fronto archives always fail.

## 6.6.9 · Source attribution before experimental indexing

Person-specific discovery now returns an object. Inspect `pages` for crawl
results and rejection reasons. `evidence` contains only excerpts associated
with explicit speaker labels or a single matching structured article author
whose article body is visible. The experimental importer uses this subset
when present. An empty export cannot replace an existing collection.
Old JSON arrays remain available for explicit, manually curated imports.

```bash
# No paid calls. Use a public episode directory or recheck an earlier crawl.
.venv/bin/agora discover --person "Elon Musk" --podcast-archive --limit 3 > .data/podcast.json
.venv/bin/agora discover --person "Elon Musk" --from-pages .data/musk668/pages.json > .data/rechecked.json
.venv/bin/agora experiment sync --collection podcast-test --input .data/podcast.json
```

The archive option adds Lex Fridman's episode index. It only expands matching
transcript links. Use --seed for other public archives. --parallel remains
explicitly paid. The new planning templates and interleaved search results
have not been benchmarked on fresh paid results. Keep 6.6.6 deferred.
See [discovery evaluation](evaluation/discovery/README.md).

### Publisher connectors

Run `.venv/bin/agora collect --person "Sam Altman" --limit 4` to print
unapproved JSON from a curated starting point. The limit counts fetched URLs,
so one Atom feed can yield multiple posts. Use `--seed` to supply your own
supported source. See the [five-person experiment](evaluation/connectors/README.md).

### 6.6.11 · Name-only discovery

`.venv/bin/agora onboard --person "Jane Goodall" --parallel --limit 8`
makes one **paid** Vercel Gateway request with Parallel Fast and prints
unapproved JSON. The page limit includes direct URLs and one level of same-site
links. Robots checks and redirects are handled separately. An Atom page can
yield many documents. The command never uses the hand-picked publisher roots
or writes to either knowledge index. Search links come through the model and
can be wrong. Check the search record for errors and inspect source boundaries
before using any evidence. A name match cannot distinguish all namesakes.

The [pilot protocol](evaluation/autonomous/protocol.md) describes the frozen
comparison. With local captures, run `.venv/bin/python -m evaluation.autonomous.check`
for an offline replay. Adding `--live` pays for missing search records and
fetches uncached pages. The ignored .data/autonomous6611 directory contains
the raw captures, search responses and per-person batches.
