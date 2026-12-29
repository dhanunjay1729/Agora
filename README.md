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
