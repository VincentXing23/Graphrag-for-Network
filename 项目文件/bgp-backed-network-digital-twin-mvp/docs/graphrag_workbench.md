# GraphRAG Workbench and API

The workbench is a static HTML/Cytoscape UI served by FastAPI at `/`. It is intentionally lightweight: no frontend build step, no npm dependency, and no separate deployment artifact.

## Start the Service

With Docker Compose:

```bash
cp .env.example .env
docker compose up -d
```

Locally:

```bash
python -m uvicorn src.api:app --host 0.0.0.0 --port 8000
```

Open:

```text
http://localhost:8000
```

## UI Scenarios

The UI has three built-in scenarios:

| Scenario | Before | After | Default query |
| --- | --- | --- | --- |
| Sample | `sample:before` | `sample:after` | `r1` to `10.4.0.0/24` |
| Live | `live:before` | `live:after` | `r1` to `10.4.0.0/24` |
| Scale | `scale.synthetic:before` | `scale.synthetic:after` | `region1-edge01` to `10.4.15.0/24` |

The right-hand panels show:

- snapshot health and freshness counts
- collection success/failure/reuse counts
- selected best path
- BGP facts such as `LOCAL_PREF`, `MED`, communities, AS path, and best-path reason
- impact diff
- GraphRAG answer and evidence

## API Endpoints

### `GET /health`

Returns service availability for Neo4j, Qdrant, and the configured LLM.

### `GET /snapshots`

Returns all registered snapshots with scenario, counts, freshness, and collection summary.

### `POST /ingest/snapshot`

Registers and indexes a snapshot from either:

```json
{"path": "data/snapshot_after.json"}
```

or:

```json
{"snapshot": {"schema_version": "v2"}}
```

### `GET /graph/summary`

Example:

```bash
curl "http://localhost:8000/graph/summary?snapshot_id=sample:after"
```

Returns snapshot counts, freshness counts, and collection counts.

### `GET /graph/path`

Example:

```bash
curl "http://localhost:8000/graph/path?snapshot_id=sample:after&src_device=r1&prefix=10.4.0.0/24"
```

Returns the selected path, reachability, next hop, freshness, and v2 BGP route facts.

### `GET /graph/impact`

Example:

```bash
curl "http://localhost:8000/graph/impact?before_snapshot_id=sample:before&after_snapshot_id=sample:after"
```

Returns link changes, best-path route changes, events, and topology data for visualization.

### `POST /rag/query`

Example:

```bash
curl -X POST http://localhost:8000/rag/query \
  -H "Content-Type: application/json" \
  -d '{"question":"show the current path from r1 to 10.4.0.0/24","before_snapshot_id":"sample:before","after_snapshot_id":"sample:after"}'
```

Returns an answer plus graph facts, document chunks, event chunks, and evidence IDs.

## Offline Behavior

For tests and local demos without provider calls:

```bash
LLM_DISABLE=1
EMBEDDING_BACKEND=hash
```

When Neo4j or Qdrant is unavailable, the query and retrieval layers fall back to local in-process logic where possible.

## Evidence Boundary

The workbench and GraphRAG layer explain evidence. They do not decide reachability. Reachability and path impact come from `GraphQueryService`, which uses Neo4j if available and otherwise falls back to deterministic local graph logic.
