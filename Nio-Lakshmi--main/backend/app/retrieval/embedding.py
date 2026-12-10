"""MiniLM embeddings (sentence-transformers/all-MiniLM-L6-v2, 384 dimensions).

The SAME `prepare_text` is applied to FAQ questions at indexing time and to
queries at search time, so both sides are embedded identically.
"""
from typing import Protocol

import numpy as np
from sentence_transformers import SentenceTransformer

from app.retrieval.errors import EmbeddingModelError

EXPECTED_DIMENSION = 384
ENCODE_BATCH_SIZE = 32


def prepare_text(text: str) -> str:
    """Shared preprocessing: collapse any run of whitespace to a single space and trim.

    Casing and wording are left untouched (the model's tokenizer handles those).
    """
    return " ".join(text.split())


class Embedder(Protocol):
    model_name: str
    revision: str
    dimension: int

    def embed_texts(self, texts: list[str]) -> np.ndarray: ...


class EmbeddingModel:
    """Loads the configured MiniLM model once (CPU) and embeds batches of text."""

    def __init__(self, model_name: str, revision: str, device: str = "cpu") -> None:
        self.model_name = model_name
        self.revision = revision
        try:
            self._model = SentenceTransformer(model_name, revision=revision, device=device)
        except (OSError, ValueError) as exc:  # unknown/unreachable model (OSError) or unknown revision (ValueError)
            raise EmbeddingModelError(f"Could not load embedding model '{model_name}' at revision '{revision}': {exc}") from exc
        dimension = self._model.get_embedding_dimension()
        if dimension != EXPECTED_DIMENSION:
            raise EmbeddingModelError(f"Embedding model produces {dimension}-dimensional vectors; expected {EXPECTED_DIMENSION}.")
        self.dimension = int(dimension)

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        """Return a float32 array of shape (len(texts), 384). Raises ValueError for empty text."""
        prepared = [prepare_text(t) for t in texts]
        if any(not p for p in prepared):
            raise ValueError("Cannot embed empty text.")
        vectors = self._model.encode(
            prepared, batch_size=ENCODE_BATCH_SIZE, convert_to_numpy=True, show_progress_bar=False
        )
        return np.asarray(vectors, dtype=np.float32)
