"""Local sentence embeddings and exact cosine retrieval."""

from pathlib import Path

import numpy as np

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
VERSION = f"{MODEL}@{REVISION}:mean-unit-f32-v1"
DIM = 384


MODELS = {
    "minilm": (MODEL, REVISION, "", ""),
    "multiqa": (
        "sentence-transformers/multi-qa-MiniLM-L6-cos-v1",
        "b207367332321f8e44f96e224ef15bc607f4dbf0",
        "",
        "",
    ),
    "e5": (
        "intfloat/e5-small-v2",
        "ffb93f3bd4047442299a41ebb6fa998a38507c52",
        "query: ",
        "passage: ",
    ),
    "bge": (
        "BAAI/bge-small-en-v1.5",
        "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
        "Represent this sentence for searching relevant passages: ",
        "",
    ),
}


def version_for(key):
    name, revision, query, passage = MODELS[key]
    if key == "minilm":
        return VERSION
    return f"{name}@{revision}:unit-f32-v1:{query!r}:{passage!r}"


class Encoder:
    """The checkpoint defines pooling. Each model has its own input convention."""

    key = "minilm"
    passage_prefix = ""
    query_prefix = ""

    def __init__(self, data_dir: Path, *, download=False, key="minilm"):
        self.key = key
        name, revision, self.query_prefix, self.passage_prefix = MODELS[key]
        self.version = version_for(key)
        try:
            import torch
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise ValueError("Install dense search with uv sync --extra dense") from exc
        torch.set_num_threads(min(4, torch.get_num_threads()))
        cache = str(data_dir / "models")
        try:
            self.model = SentenceTransformer(
                name,
                revision=revision,
                device="cpu",
                cache_folder=cache,
                local_files_only=not download,
            )
        except OSError as exc:
            raise ValueError(
                f"{key} unavailable. Run agora embed with network access. {exc}"
            ) from exc
        self.limit = self.model.max_seq_length

    def fits(self, text):
        # Preserve the original passage boundaries for comparable rankings.
        return self._length(text) <= 256 and self.count(text) <= self.limit

    def count(self, text):
        return self._length(self.passage_prefix + text)

    def _length(self, text):
        return len(self.model.tokenizer.encode(text, truncation=False, verbose=False))

    def encode(self, texts):
        if any(self.count(t) > self.limit for t in texts):
            raise ValueError(f"Input exceeds the encoder's {self.limit} token limit")
        return self._encode([self.passage_prefix + t for t in texts])

    def fits_query(self, text):
        return self._length(self.query_prefix + text) <= self.limit

    def query(self, text):
        value = self.query_prefix + text
        if not self.fits_query(text):
            raise ValueError(f"Query exceeds the encoder's {self.limit} token limit")
        return self._encode([value])[0]

    def _encode(self, texts):
        vectors = self.model.encode(
            texts, normalize_embeddings=True, show_progress_bar=False, batch_size=16
        )
        return validate(vectors, len(texts))


def validate(vectors, count):
    matrix = np.asarray(vectors, dtype="<f4")
    if matrix.shape != (count, DIM) or not np.allclose(
        np.linalg.norm(matrix, axis=1), 1, atol=1e-5
    ):
        raise ValueError("Invalid embedding vector shape or norm. Run agora embed again.")
    return matrix


def dense_search(rows, matrix, encoder, question, limit=3):
    if limit < 1:
        raise ValueError("Result limit must be positive")
    if not question.strip():
        return []
    scores = matrix @ encoder.query(question)
    return [
        {**rows[i], "score": float(scores[i])} for i in np.argsort(-scores, kind="stable")[:limit]
    ]


def unpack(rows):
    """Separate vector bytes from the JSON-ready passage records."""
    blobs = [row.pop("embedding") for row in rows]
    if not blobs or any(not isinstance(b, bytes) or len(b) != DIM * 4 for b in blobs):
        raise ValueError("Missing or damaged vectors. Run agora embed again.")
    return validate(np.frombuffer(b"".join(blobs), dtype="<f4").reshape(-1, DIM), len(rows))


def key_for(metadata):
    for key in MODELS:
        if metadata.get("encoder") == version_for(key):
            return key
    raise ValueError("Missing or incompatible embeddings. Run 'agora embed' first.")
