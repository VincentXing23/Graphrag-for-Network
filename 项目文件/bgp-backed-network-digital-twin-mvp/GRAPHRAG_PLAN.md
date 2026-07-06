# GraphRAG Implementation Status

This document records the current GraphRAG implementation and the remaining roadmap. It replaces the original planning draft now that the first GraphRAG slice is implemented.

## Implemented

- FastAPI service in `src/api.py`.
- Static Cytoscape workbench in `src/static/index.html`.
- Neo4j client and graph persistence in `src/graph_db.py` and `src/graph_builder.py`.
- Graph query service with Neo4j and deterministic local fallback in `src/graph_queries.py`.
- Qdrant vector store wrapper with local fallback in `src/vector_store.py`.
- Embedding layer with sentence-transformer and hash backends in `src/embeddings.py`.
- Hybrid retrieval in `src/retrieval.py`.
- OpenAI-compatible LLM client in `src/llm_client.py`.
- Evidence-first answer generation in `src/explainer.py`.
- CLI integration through `src.explain --with-rag`.
- Built-in sample, live, and scale snapshot registration.
- API endpoints for health, snapshot listing, ingestion, path, impact, summary, and RAG query.

## Current Data Model

GraphRAG indexes snapshot v2 evidence:

- Devices, links, interfaces, sessions, prefixes, route observations, events, snapshots, and collection status.
- `BEST_PATH_TO` relationships for selected routes.
- Route facts such as `local_pref`, `med`, communities, AS path, candidate rank, best-path reason, and freshness.
- Link/session/route freshness and timestamps.

The graph and retrieval layers explain evidence. They do not decide routing behavior outside the deterministic graph/path code.

## Runtime Modes

### Full stack

```bash
cp .env.example .env
docker compose up -d
```

Services:

- FastAPI: `http://localhost:8000`
- Neo4j browser: `http://localhost:7474`
- Qdrant: `http://localhost:6333`

### Local smoke mode

```bash
LLM_DISABLE=1 EMBEDDING_BACKEND=hash python -m uvicorn src.api:app --host 0.0.0.0 --port 8000
```

On Windows PowerShell:

```powershell
$env:LLM_DISABLE = "1"
$env:EMBEDDING_BACKEND = "hash"
python -m uvicorn src.api:app --host 0.0.0.0 --port 8000
```

## Useful Checks

```bash
python -m pytest tests/test_graphrag_api.py tests/test_graphrag_graph_builder.py tests/test_graphrag_retrieval.py
python verify_graphrag.py
```

API probes:

```bash
curl http://localhost:8000/health
curl http://localhost:8000/snapshots
curl "http://localhost:8000/graph/path?snapshot_id=sample:after&src_device=r1&prefix=10.4.0.0/24"
curl "http://localhost:8000/graph/impact?before_snapshot_id=sample:before&after_snapshot_id=sample:after"
```

## Remaining Roadmap

- Add authentication and authorization before exposing the API beyond a trusted lab.
- Add durable investigation/session history.
- Add richer document ingestion for runbooks, incidents, configs, and change tickets.
- Add config-aware route-policy explanation.
- Add CI jobs for generated snapshots, API smoke tests, and UI smoke tests.
- Add a public license and contribution guide before open-source release.

## Non-goals

- GraphRAG should not push network changes.
- LLM output should not be treated as a source of truth.
- Vector retrieval should not replace deterministic path computation.
