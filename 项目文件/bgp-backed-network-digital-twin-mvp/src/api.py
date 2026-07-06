"""FastAPI application for the GraphRAG demo."""

from __future__ import annotations

from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from .config import ROOT_DIR, ensure_runtime_dirs, get_settings
from .embeddings import EmbeddingGenerator
from .explainer import GraphRAGExplainer
from .graph_builder import build_graph_payload, load_snapshot_for_ingest, persist_graph_payload
from .graph_db import Neo4jClient
from .graph_queries import GraphQueryService
from .retrieval import GraphRAGRetriever
from .snapshot_utils import ensure_builtin_snapshots_registered, load_snapshot_file, normalize_snapshot, register_snapshot, resolve_snapshot
from .vector_store import QdrantStore


class IngestRequest(BaseModel):
    path: str | None = None
    snapshot: dict[str, Any] | None = None


class RagQueryRequest(BaseModel):
    question: str
    snapshot_id: str | None = None
    before_snapshot_id: str | None = Field(default="sample:before")
    after_snapshot_id: str | None = Field(default="sample:after")
    session_id: str | None = None


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        ensure_runtime_dirs()
        ensure_builtin_snapshots_registered()
        yield

    app = FastAPI(title="Network GraphRAG Demo", version="0.1.0", lifespan=lifespan)
    app.state.demo_graph_indexed = False
    app.state.demo_vectors_indexed = False

    def ensure_demo_indexed(services: dict[str, Any], *, index_vectors: bool = False) -> None:
        needs_graph = not app.state.demo_graph_indexed
        needs_vectors = index_vectors and not app.state.demo_vectors_indexed
        if not needs_graph and not needs_vectors:
            return
        bootstrap_demo_data(services, index_vectors=index_vectors)
        app.state.demo_graph_indexed = True
        if index_vectors:
            app.state.demo_vectors_indexed = True

    @app.get("/health")
    def health() -> dict[str, Any]:
        services = get_services()
        return {
            "status": "ok",
            "neo4j": bool(services["graph_client"].available),
            "qdrant": bool(services["vector_store"].available),
            "llm": bool(services["llm_client"].available),
        }

    @app.get("/snapshots")
    def snapshots() -> dict[str, Any]:
        registry = ensure_builtin_snapshots_registered()
        rows: list[dict[str, Any]] = []
        for snapshot_id in sorted(registry):
            try:
                snapshot = resolve_snapshot(snapshot_id)
            except Exception:
                continue
            rows.append(_snapshot_overview(snapshot))
        return {"snapshots": rows}

    @app.post("/ingest/snapshot")
    def ingest_snapshot(request: IngestRequest) -> dict[str, Any]:
        services = get_services()
        if request.path:
            snapshot = load_snapshot_for_ingest(request.path)
        elif request.snapshot:
            snapshot = normalize_snapshot(request.snapshot)
            register_snapshot(snapshot)
        else:
            raise HTTPException(status_code=400, detail="Provide either 'path' or 'snapshot'")

        payload = build_graph_payload(snapshot)
        persist_graph_payload(services["graph_client"], payload)
        services["retriever"].index_snapshot(snapshot)
        return {
            "snapshot_id": snapshot["snapshot_id"],
            "source": snapshot["source"],
            "ts": snapshot["ts"],
            "device_count": len(snapshot["devices"]),
            "link_count": len(snapshot["links"]),
            "route_count": len(snapshot["routes"]),
        }

    @app.get("/graph/path")
    def graph_path(snapshot_id: str = "sample:after", src_device: str = "r1", prefix: str = "10.4.0.0/24") -> dict[str, Any]:
        services = get_services()
        ensure_demo_indexed(services)
        return services["query_service"].get_prefix_path(snapshot_id, src_device, prefix)

    @app.get("/graph/impact")
    def graph_impact(before_snapshot_id: str = "sample:before", after_snapshot_id: str = "sample:after") -> dict[str, Any]:
        services = get_services()
        ensure_demo_indexed(services)
        return services["query_service"].get_failure_impact(before_snapshot_id, after_snapshot_id)

    @app.get("/graph/summary")
    def graph_summary(snapshot_id: str = "sample:after") -> dict[str, Any]:
        services = get_services()
        ensure_demo_indexed(services)
        graph_summary = services["query_service"].get_topology_summary(snapshot_id)
        snapshot = resolve_snapshot(snapshot_id)
        overview = _snapshot_overview(snapshot)
        return {**overview, "graph_backend": graph_summary.get("backend", "local")}

    @app.post("/rag/query")
    def rag_query(request: RagQueryRequest) -> dict[str, Any]:
        services = get_services()
        ensure_demo_indexed(services, index_vectors=True)
        return services["explainer"].answer_question(
            question=request.question,
            snapshot_id=request.snapshot_id,
            before_snapshot_id=request.before_snapshot_id,
            after_snapshot_id=request.after_snapshot_id,
            session_id=request.session_id,
        )

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return (ROOT_DIR / "src" / "static" / "index.html").read_text(encoding="utf-8")

    return app


def _snapshot_overview(snapshot: dict[str, Any]) -> dict[str, Any]:
    routes = snapshot.get("routes", [])
    links = snapshot.get("links", [])
    sessions = snapshot.get("bgp_sessions", [])
    collection_status = snapshot.get("collection_status", [])
    best_routes = [route for route in routes if route.get("best")]
    prefixes = sorted({route.get("prefix") for route in routes if route.get("prefix")})
    successful_devices = [item.get("device") for item in collection_status if item.get("success")]
    failed_devices = [item.get("device") for item in collection_status if not item.get("success")]
    reused_devices = [item.get("device") for item in collection_status if item.get("reused_data")]
    return {
        "snapshot_id": snapshot["snapshot_id"],
        "raw_snapshot_id": snapshot.get("raw_snapshot_id"),
        "source": snapshot.get("source", "snapshot"),
        "scenario": _scenario_for_snapshot(snapshot),
        "schema_version": snapshot.get("schema_version", "v1"),
        "ts": snapshot.get("ts"),
        "collection_started_at": snapshot.get("collection_started_at"),
        "collection_finished_at": snapshot.get("collection_finished_at"),
        "device_count": len(snapshot.get("devices", [])),
        "link_count": len(links),
        "route_count": len(routes),
        "best_route_count": len(best_routes),
        "candidate_route_count": max(len(routes) - len(best_routes), 0),
        "prefix_count": len(prefixes),
        "bgp_session_count": len(sessions),
        "event_count": len(snapshot.get("events", [])),
        "prefixes": prefixes[:12],
        "freshness": {
            "links": _freshness_counts(links),
            "routes": _freshness_counts(routes),
            "sessions": _freshness_counts(sessions),
        },
        "collection": {
            "device_count": len(collection_status),
            "success_count": len(successful_devices),
            "failed_count": len(failed_devices),
            "reused_count": len(reused_devices),
            "successful_devices": successful_devices,
            "failed_devices": failed_devices,
            "reused_devices": reused_devices,
        },
    }


def _freshness_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"fresh": 0, "stale": 0, "unknown": 0}
    for item in items:
        freshness = str(item.get("freshness") or "unknown")
        counts[freshness if freshness in counts else "unknown"] += 1
    return counts


def _scenario_for_snapshot(snapshot: dict[str, Any]) -> str:
    value = f"{snapshot.get('snapshot_id', '')} {snapshot.get('source', '')}".lower()
    if "scale" in value:
        return "scale"
    if "live" in value:
        return "live"
    if "sample" in value:
        return "sample"
    return "custom"


@lru_cache
def get_services() -> dict[str, Any]:
    settings = get_settings()
    graph_client = Neo4jClient().connect()
    vector_store = QdrantStore().connect()
    embedder = EmbeddingGenerator(settings.embedding_model)
    query_service = GraphQueryService(graph_client=graph_client, allow_fallback=True)
    retriever = GraphRAGRetriever(
        query_service=query_service,
        vector_store=vector_store,
        embedder=embedder,
        graph_client=graph_client,
    )
    explainer = GraphRAGExplainer(retriever=retriever, graph_client=graph_client)
    return {
        "settings": settings,
        "graph_client": graph_client,
        "vector_store": vector_store,
        "embedder": embedder,
        "query_service": query_service,
        "retriever": retriever,
        "llm_client": explainer.llm_client,
        "explainer": explainer,
    }


def bootstrap_demo_data(services: dict[str, Any], index_vectors: bool = False) -> None:
    ensure_builtin_snapshots_registered()
    paths = [
        ROOT_DIR / "data" / "snapshot_before.json",
        ROOT_DIR / "data" / "snapshot_after.json",
    ]
    for path in paths:
        if not path.exists():
            continue
        snapshot = load_snapshot_file(path)
        register_snapshot(snapshot, path)
        payload = build_graph_payload(snapshot)
        persist_graph_payload(services["graph_client"], payload)
        if index_vectors:
            services["retriever"].index_snapshot(snapshot)


app = create_app()
