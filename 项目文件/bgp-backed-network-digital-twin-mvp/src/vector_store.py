"""Qdrant vector store helpers."""

from __future__ import annotations

import hashlib
from typing import Any

from .config import get_settings

try:
    from qdrant_client import QdrantClient
    from qdrant_client.http import models as qdrant_models
except ModuleNotFoundError:  # pragma: no cover - optional dependency
    QdrantClient = None
    qdrant_models = None


def _point_id(chunk_id: str) -> int:
    return int(hashlib.sha1(chunk_id.encode("utf-8")).hexdigest()[:15], 16)


class QdrantStore:
    """Small wrapper around Qdrant with optional no-op local fallback."""

    def __init__(self, url: str | None = None, api_key: str | None = None) -> None:
        settings = get_settings()
        self.url = url or settings.qdrant_url
        self.api_key = api_key if api_key is not None else settings.qdrant_api_key
        self.client = None
        self.available = False

    def connect(self) -> "QdrantStore":
        if QdrantClient is None:
            self.available = False
            return self
        self.client = QdrantClient(url=self.url, api_key=self.api_key)
        try:
            self.client.get_collections()
            self.available = True
        except Exception:
            self.available = False
        return self

    def ensure_collection(self, name: str, vector_size: int) -> None:
        if not self.available or self.client is None or qdrant_models is None:
            return
        existing = {collection.name for collection in self.client.get_collections().collections}
        if name in existing:
            return
        self.client.create_collection(
            collection_name=name,
            vectors_config=qdrant_models.VectorParams(size=vector_size, distance=qdrant_models.Distance.COSINE),
        )

    def upsert_chunks(self, collection_name: str, chunks: list[dict[str, Any]], vector_size: int) -> None:
        if not self.available or self.client is None or qdrant_models is None or not chunks:
            return
        self.ensure_collection(collection_name, vector_size)
        points = []
        for chunk in chunks:
            points.append(
                qdrant_models.PointStruct(
                    id=_point_id(chunk["chunk_id"]),
                    vector=chunk["vector"],
                    payload={
                        "chunk_id": chunk["chunk_id"],
                        "source_type": chunk["source_type"],
                        "source_path": chunk["source_path"],
                        "entity_ids": chunk["entity_ids"],
                        "snapshot_id": chunk["snapshot_id"],
                        "timestamp": chunk["timestamp"],
                        "tags": chunk["tags"],
                        "text": chunk["text"],
                    },
                )
            )
        self.client.upsert(collection_name=collection_name, points=points)

    def search(
        self,
        collection_name: str,
        query_vector: list[float],
        top_k: int = 5,
        entity_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        if not self.available or self.client is None or qdrant_models is None:
            return []
        query_filter = None
        if entity_ids:
            query_filter = qdrant_models.Filter(
                must=[
                    qdrant_models.FieldCondition(
                        key="entity_ids",
                        match=qdrant_models.MatchAny(any=entity_ids),
                    )
                ]
            )
        try:
            if hasattr(self.client, "search"):
                results = self.client.search(
                    collection_name=collection_name,
                    query_vector=query_vector,
                    limit=top_k,
                    query_filter=query_filter,
                )
            else:
                response = self.client.query_points(
                    collection_name=collection_name,
                    query=query_vector,
                    limit=top_k,
                    query_filter=query_filter,
                    with_payload=True,
                )
                results = getattr(response, "points", response)
        except Exception:
            return []
        return [
            {
                "score": result.score,
                "chunk_id": result.payload.get("chunk_id"),
                "text": result.payload.get("text"),
                "payload": result.payload,
            }
            for result in results
        ]
