# Agora

**What did Socrates say about the fear of death?**

> For the fear of death is indeed the pretence of wisdom, and not real wisdom, being a pretence of knowing the unknown…
>
> — Plato, [*Apology*](https://www.gutenberg.org/ebooks/1656), translated by Benjamin Jowett

Agora is a command-line tool for exploring someone’s ideas through their books,
essays, lectures and interviews. Search returns the passage above with its source
and location. You can also ask for a short answer and inspect the evidence behind
each claim.

The distinction matters for Socrates. What we have here is Plato’s account of
his defence, in translation. Agora keeps that attribution visible.

## Try it locally

With Python 3.11–3.14 and [uv](https://docs.astral.sh/uv/getting-started/installation/),
run these commands from the repository root.

```sh
uv sync --locked
uv run agora ingest
uv run agora search "Why fear death?" --limit 1
```

The first command after setup downloads Plato’s *Apology* and builds a local
SQLite index. Searches then work offline without an API key.

## What works today

The [collection](evaluation/corpus55.json) spans **382 sources and 14,461 passages**
across Socrates, Marcus Aurelius, Paul Graham, Andrej Karpathy and Neil deGrasse Tyson.

- **Search** by keyword, by meaning, or with both methods together.
- **Preview** the passages Agora would use to answer a question about one person.
- **Ask for a cited answer** with `--live`. A second pass checks each claim for
  support and relevance. Agora can return a partial answer or withhold it entirely.

<details>
<summary>Try semantic search and optional paid answers</summary>

Install the embedding dependencies and build a local index for Paul Graham.
The first run downloads the sources and the E5 model. Reading *On Lisp* requires
`pdftotext` (`poppler-utils` on Ubuntu).

```sh
uv sync --locked --extra dense
.venv/bin/agora ingest --person graham
.venv/bin/agora embed
.venv/bin/agora ask --person graham "Why do things that don't scale?"
```

The last command previews three passages locally. To index all five people,
use `ingest --all` in place of `ingest --person graham` before embedding.

For a paid answer, link your Vercel project and run
`vercel env pull .env.agora.local --environment=development`. Keep the file private.

```sh
.venv/bin/agora ask --live --person graham "Why do things that don't scale?"
```

This sends your question and evidence to GPT-6 Luna through Vercel AI Gateway.
Drafting and review are billed separately. Failed requests can still cost money.
The $1 cumulative limit applies to this checkout. Keep `.data/gateway.sqlite3`
to preserve the spending history.

</details>

## Does review help?

On [100 fixed questions](evaluation/final/README.md), review caught a subtle error.
A Paul Graham passage discussed luck in startup hubs. The draft used it to deny
a guarantee of fast growth. That sounded plausible, but the passage didn’t say it.

Review also dropped useful answers. Across the same questions, direct, supported
answers fell from **69 to 67**, while unsupported answers fell from **one to zero**.
AI graders assessed this development set. The results don’t establish an error rate
for new questions.

## What’s next

The proposed next step is to test fresh questions with human reviewers, especially
cases where Agora rejected a reasonable interpretation or cited a passage that
didn’t answer the question.

[Source catalog](src/agora/library.json) · [Search benchmarks](evaluation/performance/README.md) · [Answer comparisons](evaluation/final/README.md)
