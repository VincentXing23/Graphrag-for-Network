"""Embedding helpers for GraphRAG retrieval."""

from __future__ import annotations

import hashlib
import math
import os
from typing import Any

from .config import get_settings


class EmbeddingGenerator:
    """Local embedding generator with a deterministic hash fallback."""

    def __init__(self, model_name: str | None = None) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.embedding_model
        self._model = None
        self.backend = "hash-fallback"
        self.dimension = 384

    def _load_model(self) -> None:
        if self._model is not None:
            return
        if os.getenv("EMBEDDING_BACKEND", "").lower() in {"hash", "hash-fallback", "local-hash"}:
            self.backend = "hash-fallback"
            return
        try:
            from sentence_transformers import SentenceTransformer
        except ModuleNotFoundError:  # pragma: no cover - optional dependency
            self.backend = "hash-fallback"
            return
        try:
            self._model = SentenceTransformer(self.model_name)
            if hasattr(self._model, "get_embedding_dimension"):
                self.dimension = int(self._model.get_embedding_dimension())
            else:
                self.dimension = int(self._model.get_sentence_embedding_dimension())
            self.backend = self.model_name
        except Exception:
            self._model = None
            self.backend = "hash-fallback"

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        self._load_model()
        if self._model is not None:
            vectors = self._model.encode(texts, normalize_embeddings=True)
            return [vector.tolist() for vector in vectors]
        return [self._hash_embed(text) for text in texts]

    def embed_text(self, text: str) -> list[float]:
        return self.embed_texts([text])[0]

    def _hash_embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        tokens = text.split()
        if not tokens:
            return vector
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            for index, byte in enumerate(digest):
                slot = index % self.dimension
                vector[slot] += (byte / 255.0) - 0.5
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]


def cosine_similarity(left: list[float], right: list[float]) -> float:
    numerator = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left)) or 1.0
    right_norm = math.sqrt(sum(b * b for b in right)) or 1.0
    return numerator / (left_norm * right_norm)
