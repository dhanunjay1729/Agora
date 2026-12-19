"""Local sentence embeddings and exact cosine retrieval."""

from pathlib import Path

import numpy as np

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
VERSION = f"{MODEL}@{REVISION}:mean-unit-f32-v1"
DIM = 384


class MiniLM:
    version = VERSION

    def __init__(self, data_dir: Path, *, download=False):
        try:
            import torch
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise ValueError("Install dense search with uv sync --extra dense") from exc
        torch.set_num_threads(min(4, torch.get_num_threads()))
        cache = str(data_dir / "models")
        try:
            self.model = SentenceTransformer(
                MODEL,
                revision=REVISION,
                device="cpu",
                cache_folder=cache,
                local_files_only=not download,
            )
        except OSError as exc:
            raise ValueError(
                f"MiniLM unavailable. Run agora embed with network access. {exc}"
            ) from exc
        self.limit = self.model.max_seq_length

    def count(self, text):
        return len(self.model.tokenizer.encode(text, truncation=False, verbose=False))

    def encode(self, texts):
        if any(self.count(t) > self.limit for t in texts):
            raise ValueError(f"Input exceeds MiniLM's {self.limit} token limit")
        vectors = self.model.encode(
            texts, normalize_embeddings=True, show_progress_bar=False, batch_size=16
        )
        return validate(vectors, len(texts))


def validate(vectors, count):
    matrix = np.asarray(vectors, dtype="<f4")
    if matrix.shape != (count, DIM) or not np.allclose(
        np.linalg.norm(matrix, axis=1), 1, atol=1e-5
    ):
        raise ValueError("Invalid MiniLM vector shape or norm. Run agora embed again.")
    return matrix


def dense_search(rows, matrix, encoder, question, limit=3):
    if limit < 1:
        raise ValueError("Result limit must be positive")
    if not question.strip():
        return []
    scores = matrix @ encoder.encode([question])[0]
    return [
        {**rows[i], "score": float(scores[i])} for i in np.argsort(-scores, kind="stable")[:limit]
    ]


def unpack(rows):
    """Separate vector bytes from the JSON-ready passage records."""
    blobs = [row.pop("embedding") for row in rows]
    if not blobs or any(not isinstance(b, bytes) or len(b) != DIM * 4 for b in blobs):
        raise ValueError("Missing or damaged vectors. Run agora embed again.")
    return validate(np.frombuffer(b"".join(blobs), dtype="<f4").reshape(-1, DIM), len(rows))
