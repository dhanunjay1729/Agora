# Agora

Conversations across centuries, grounded in sources.

**Milestone 1 implemented:** download a reviewed edition of Plato's *Apology*, clean
and chunk its text, persist it in SQLite, and retrieve evidence with BM25.
The CLI returns source passages. Personality simulation, autonomous
research, an API, and a web interface are later milestones.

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
append duplicate chunks. This milestone indexes one reviewed book.

## Understand the pipeline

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

The first embed downloads a pinned all-MiniLM-L6-v2 revision to .data/models.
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

On our five practice queries, hybrid found the target paragraph in the first
three chunks for 3/5, versus BM25 4/5 and MiniLM 1/5. The oracle answer fell
to fourth. Depth 10 was chosen after seeing these examples. Treat them as
development diagnostics. The comparison report includes all three rankings,
candidate IDs and warm median query times.

Open the [interactive hybrid search guide](docs/hybrid.html) locally to replay
the five questions and vary the candidate depth and displayed result count.
