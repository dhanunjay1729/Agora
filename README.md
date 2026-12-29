# Agora

**What would Marcus Aurelius say to you after a bad day?**

Agora lets you have a virtual conversation with people whose ideas you want to
understand. Ask Marcus about a harsh remark from a colleague, then follow up
with *“What if they were right?”*

Agora draws on works like *Meditations* to suggest how Marcus might respond.
You can open the cited passages to see where his words end and the model’s
interpretation begins.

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

## How follow-ups work

When you ask *“What if they were right?”*, Agora uses the previous question to
search again for passages about criticism. The conversation helps
find relevant passages. Only the sources can support a claim about Marcus’s views.

## What’s next

Bring the conversation to the web with a gallery of portraits grouped by
domain and a reading pane for opening citations alongside the chat.

Agora can already discover new material from a person’s name. Those results
stay separate from the [reviewed collection](src/agora/library.json) until
a human can check authorship and speaker attribution. Building that review
workflow is the next step toward adding more people.

[Conversation tests](evaluation/reasoning/README.md) · [Search benchmarks](evaluation/performance/README.md)
