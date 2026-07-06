"""Hybrid retrieval over deterministic graph facts and vector search."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import re
import time
from typing import Any

from .config import ROOT_DIR, ensure_runtime_dirs
from .embeddings import EmbeddingGenerator, cosine_similarity
from .graph_builder import build_event_chunks, build_graph_payload, persist_graph_payload
from .graph_db import Neo4jClient
from .graph_queries import GraphQueryService
from .vector_store import QdrantStore


def extract_entities(question: str) -> dict[str, list[str]]:
    prefixes = re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}/\d{1,2}\b", question)
    devices = re.findall(r"\b(?:r\d+|region\d+-(?:core|agg|edge)\d+)\b", question, flags=re.IGNORECASE)
    links = re.findall(r"\b(?:r\d+-r\d+|region\d+-[a-z]+\d+-region\d+-[a-z]+\d+)\b", question, flags=re.IGNORECASE)
    snapshot_ids = re.findall(r"\b(?:sample|live|scale(?:\.synthetic)?):(?:before|after)\b", question, flags=re.IGNORECASE)
    keywords = [keyword for keyword in ("LOCAL_PREF", "AS_PATH", "NEXT_HOP", "BGP") if keyword.lower() in question.lower()]
    return {
        "prefixes": list(dict.fromkeys(prefixes)),
        "devices": list(dict.fromkeys(devices)),
        "links": list(dict.fromkeys(links)),
        "snapshot_ids": list(dict.fromkeys(snapshot_ids)),
        "keywords": keywords,
    }


class _TTLCache:
    def __init__(self, ttl_seconds: int = 30) -> None:
        self.ttl_seconds = ttl_seconds
        self._values: dict[tuple[Any, ...], tuple[float, Any]] = {}

    def get(self, key: tuple[Any, ...]) -> Any | None:
        current = self._values.get(key)
        if current is None:
            return None
        expires_at, value = current
        if expires_at < time.time():
            self._values.pop(key, None)
            return None
        return value

    def set(self, key: tuple[Any, ...], value: Any) -> None:
        self._values[key] = (time.time() + self.ttl_seconds, value)


class GraphRAGRetriever:
    def __init__(
        self,
        query_service: GraphQueryService,
        vector_store: QdrantStore | None = None,
        embedder: EmbeddingGenerator | None = None,
        graph_client: Neo4jClient | None = None,
    ) -> None:
        ensure_runtime_dirs()
        self.query_service = query_service
        self.vector_store = vector_store
        self.embedder = embedder or EmbeddingGenerator()
        self.graph_client = graph_client
        self.cache = _TTLCache(ttl_seconds=30)
        self.local_chunks: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self._knowledge_ready = False

    def ensure_knowledge_indexed(self) -> None:
        if self._knowledge_ready:
            return
        chunks: list[dict[str, Any]] = []
        for path in discover_knowledge_sources():
            chunks.extend(build_document_chunks(path))
        self.local_chunks["knowledge_chunks"].extend(chunks)
        self._upsert_chunks("knowledge_chunks", chunks)
        self._knowledge_ready = True

    def index_snapshot(self, snapshot: dict[str, Any]) -> None:
        payload = build_graph_payload(snapshot)
        if self.graph_client and self.graph_client.available:
            persist_graph_payload(self.graph_client, payload)
        event_chunks = build_event_chunks(snapshot)
        self.local_chunks["event_chunks"].extend(event_chunks)
        self._upsert_chunks("event_chunks", event_chunks)

    def retrieve(
        self,
        question: str,
        snapshot_id: str | None = None,
        before_snapshot_id: str | None = None,
        after_snapshot_id: str | None = None,
    ) -> dict[str, Any]:
        self.ensure_knowledge_indexed()
        cache_key = ("retrieve", question, snapshot_id, before_snapshot_id, after_snapshot_id)
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached

        entities = extract_entities(question)
        graph_facts = self._collect_graph_facts(
            question,
            entities,
            snapshot_id,
            before_snapshot_id,
            after_snapshot_id,
        )
        entity_ids = [
            *entities["devices"],
            *entities["prefixes"],
            *entities["links"],
            *(graph_facts.get("entity_ids") or []),
        ]
        entity_ids = list(dict.fromkeys([entity_id for entity_id in entity_ids if entity_id]))
        query_vector = self.embedder.embed_text(question)
        knowledge_hits = self._search_collection("knowledge_chunks", query_vector, entity_ids)
        event_hits = self._search_collection("event_chunks", query_vector, entity_ids)
        result = {
            "question": question,
            "entities": entities,
            "graph_facts": graph_facts.get("facts", []),
            "graph_evidence_ids": graph_facts.get("entity_ids", []),
            "doc_chunks": knowledge_hits,
            "doc_evidence_ids": [item["chunk_id"] for item in knowledge_hits],
            "event_chunks": event_hits,
            "event_evidence_ids": [item["chunk_id"] for item in event_hits],
        }
        self.cache.set(cache_key, result)
        return result

    def _collect_graph_facts(
        self,
        question: str,
        entities: dict[str, list[str]],
        snapshot_id: str | None,
        before_snapshot_id: str | None,
        after_snapshot_id: str | None,
    ) -> dict[str, Any]:
        facts: list[dict[str, Any]] = []
        evidence_ids: list[str] = []
        lowered = question.lower()

        if entities["devices"] and entities["prefixes"] and (snapshot_id or after_snapshot_id):
            current_snapshot_id = snapshot_id or after_snapshot_id
            path_fact = self.query_service.get_prefix_path(
                current_snapshot_id,
                entities["devices"][0],
                entities["prefixes"][0],
            )
            facts.append({"type": "prefix_path", "data": path_fact})
            evidence_ids.extend([entities["devices"][0], entities["prefixes"][0], *(path_fact.get("path") or [])])

        if before_snapshot_id and after_snapshot_id:
            impact_fact = self.query_service.get_failure_impact(before_snapshot_id, after_snapshot_id)
            facts.append({"type": "failure_impact", "data": impact_fact})
            for route_change in impact_fact.get("route_changes", []):
                evidence_ids.extend([route_change.get("device"), route_change.get("prefix")])

        if before_snapshot_id and after_snapshot_id and entities["devices"] and entities["prefixes"]:
            diff_fact = self.query_service.get_path_diff(
                before_snapshot_id,
                after_snapshot_id,
                entities["devices"][0],
                entities["prefixes"][0],
            )
            facts.append({"type": "path_diff", "data": diff_fact})
            evidence_ids.extend([entities["devices"][0], entities["prefixes"][0], *(diff_fact.get("after_path") or [])])

        return {"facts": facts, "entity_ids": list(dict.fromkeys([item for item in evidence_ids if item]))}

    def _upsert_chunks(self, collection_name: str, chunks: list[dict[str, Any]]) -> None:
        if not chunks:
            return

        vectors = self.embedder.embed_texts([chunk["text"] for chunk in chunks])
        payloads = []
        for chunk, vector in zip(chunks, vectors):
            item = dict(chunk)
            item["vector"] = vector
            payloads.append(item)

        if self.vector_store and self.vector_store.available:
            self.vector_store.upsert_chunks(collection_name, payloads, self.embedder.dimension)

        for item in payloads:
            item.pop("vector", None)

        if not self.graph_client or not self.graph_client.available:
            return

        self.graph_client.upsert_nodes(
            "DocumentChunk",
            [
                {
                    "id": chunk["chunk_id"],
                    "properties": {
                        "id": chunk["chunk_id"],
                        "source_type": chunk["source_type"],
                        "source_path": chunk["source_path"],
                        "snapshot_id": chunk["snapshot_id"],
                        "timestamp": chunk["timestamp"],
                        "tags": chunk["tags"],
                        "text": chunk["text"],
                    },
                }
                for chunk in chunks
            ],
        )

        mention_rows_by_label: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for chunk in chunks:
            for entity_id in chunk["entity_ids"]:
                end_label = _guess_label_from_entity_id(entity_id)
                if end_label is None:
                    continue
                mention_rows_by_label[end_label].append(
                    {
                        "start": chunk["chunk_id"],
                        "end": entity_id,
                        "properties": {
                            "source_type": chunk["source_type"],
                            "snapshot_id": chunk["snapshot_id"],
                        },
                    }
                )

        for end_label, rows in mention_rows_by_label.items():
            end_key = "cidr" if end_label == "Prefix" else "id"
            self.graph_client.upsert_relationships(
                "MENTIONS",
                rows,
                "DocumentChunk",
                end_label,
                "id",
                end_key,
            )

    def _search_collection(
        self,
        collection_name: str,
        query_vector: list[float],
        entity_ids: list[str],
    ) -> list[dict[str, Any]]:
        if self.vector_store and self.vector_store.available:
            return self.vector_store.search(collection_name, query_vector, top_k=5, entity_ids=entity_ids)

        scored = []
        for chunk in self.local_chunks.get(collection_name, []):
            chunk_vector = self.embedder.embed_text(chunk["text"])
            score = cosine_similarity(query_vector, chunk_vector)
            overlap = len(set(entity_ids) & set(chunk["entity_ids"]))
            scored.append(
                {
                    "score": score + (0.05 * overlap),
                    "chunk_id": chunk["chunk_id"],
                    "text": chunk["text"],
                    "payload": chunk,
                }
            )
        scored.sort(key=lambda item: (-item["score"], item["chunk_id"]))
        return scored[:5]


def discover_knowledge_sources() -> list[Path]:
    project_sources = [
        ROOT_DIR / "README.md",
        ROOT_DIR / "GRAPHRAG_PLAN.md",
        ROOT_DIR / "docs_kb",
        ROOT_DIR / "docs",
        ROOT_DIR / "面试准备",
    ]
    external_sources = []
    if len(ROOT_DIR.parents) > 1:
        external_sources.append(ROOT_DIR.parents[1] / "论文与参考材料")

    discovered: list[Path] = []
    for source in [*project_sources, *external_sources]:
        if source.is_file():
            discovered.append(source)
        elif source.is_dir():
            discovered.extend(sorted(path for path in source.rglob("*") if path.suffix.lower() in {".md", ".txt"}))

    unique: list[Path] = []
    seen: set[Path] = set()
    for path in discovered:
        if path in seen or not path.exists():
            continue
        seen.add(path)
        unique.append(path)
    return unique


def build_document_chunks(path: Path, max_chars: int = 1000) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8", errors="ignore")
    title = path.name
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    chunks: list[dict[str, Any]] = []
    buffer = ""
    chunk_index = 0

    for paragraph in paragraphs:
        if len(buffer) + len(paragraph) + 2 <= max_chars:
            buffer = f"{buffer}\n\n{paragraph}".strip()
            continue
        if buffer:
            chunks.append(_chunk_from_text(path, title, buffer, chunk_index))
            chunk_index += 1
        buffer = paragraph

    if buffer:
        chunks.append(_chunk_from_text(path, title, buffer, chunk_index))
    elif not chunks and text.strip():
        chunks.append(_chunk_from_text(path, title, text.strip()[:max_chars], chunk_index))

    return chunks


def _chunk_from_text(path: Path, title: str, text: str, chunk_index: int) -> dict[str, Any]:
    entity_ids = []
    entity_ids.extend(re.findall(r"\b(?:r\d+|region\d+-(?:core|agg|edge)\d+)\b", text, flags=re.IGNORECASE))
    entity_ids.extend(re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}/\d{1,2}\b", text))
    entity_ids.extend(re.findall(r"\b(?:r\d+-r\d+)\b", text))
    tags = [title]
    if "BGP" in text.upper():
        tags.append("bgp")
    if "LOCAL_PREF" in text.upper():
        tags.append("local_pref")
    return {
        "chunk_id": f"doc:{path.stem}:{chunk_index}",
        "text": f"{title}\n\n{text}",
        "source_type": "document",
        "source_path": str(path),
        "entity_ids": list(dict.fromkeys(entity_ids)),
        "snapshot_id": "knowledge",
        "timestamp": "",
        "tags": list(dict.fromkeys(tags)),
    }


def _guess_label_from_entity_id(entity_id: str) -> str | None:
    if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}/\d{1,2}", entity_id):
        return "Prefix"
    if re.fullmatch(r"r\d+-r\d+", entity_id):
        return "Link"
    if re.fullmatch(r"(?:r\d+|region\d+-(?:core|agg|edge)\d+)", entity_id, flags=re.IGNORECASE):
        return "Device"
    return None
