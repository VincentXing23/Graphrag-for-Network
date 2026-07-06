# Architecture

The MVP is built around a simple rule: deterministic graph code decides reachability and path impact, while GraphRAG explains the evidence.

## Data Flow

```text
sample FRR JSON / live FRR JSON / synthetic scale generator
-> parser and normalizer
-> snapshot v2
-> graph model and diff engine
-> CLI, FastAPI, static workbench, GraphRAG explanation
```

Live mode adds a collector in front of the same snapshot builder:

```text
containerlab + FRR
-> docker exec vtysh JSON
-> interface operstate reads
-> per-device collection status
-> snapshot v2
```

## Main Components

- `src/parse_frr.py`: parses sample/live FRR data and builds snapshot v2 wire objects.
- `src/collect.py`: sample and live collection entry points, including partial-success baseline reuse.
- `src/snapshot_utils.py`: snapshot normalization, v1/v2 compatibility, registry, and built-in snapshot discovery.
- `src/graph_model.py`: local topology graph and prefix path lookup.
- `src/diff_snapshots.py`: link and best-path route diffing.
- `src/explain.py`: deterministic CLI explanation with optional GraphRAG.
- `src/generate_scale_graph.py`: deterministic 4-region, 100-device synthetic topology generator.
- `src/scale_explain.py`: scale impact summary CLI.
- `src/graph_builder.py`: converts snapshots into graph payloads and GraphRAG chunks.
- `src/graph_queries.py`: Neo4j-backed queries with deterministic local fallback.
- `src/retrieval.py`: hybrid graph and vector retrieval.
- `src/explainer.py`: evidence-first natural-language answer generation.
- `src/api.py`: FastAPI service for ingestion, graph queries, RAG queries, and the static UI.
- `src/static/index.html`: Cytoscape workbench for sample, live, and scale scenarios.

## Snapshot Registry

Built-in snapshots are registered automatically on API startup:

```text
sample:before
sample:after
live:before
live:after
scale.synthetic:before
scale.synthetic:after
```

Additional snapshots can be loaded through `POST /ingest/snapshot`. Runtime registry and local vector metadata are written under `GRAPH_RAG_DATA_DIR`, which defaults to `data/indexed`.

## Scenario Modes

### Sample

Sample mode reads stored FRR-like JSON from `samples/`. It is the fastest no-admin path for parser, diff, explain, and UI development.

### Live

Live mode targets WSL2/Linux with Docker and containerlab. It collects:

- `show bgp ipv4 unicast summary json`
- `show bgp ipv4 unicast json`
- `/sys/class/net/<ifname>/operstate`

Collection is per device and per section. A failed router or failed section does not abort the whole snapshot when a reusable baseline exists.

### Scale

Scale mode generates a deterministic synthetic topology:

- 4 regions.
- 100 devices.
- 194 physical links.
- 388 directional BGP sessions.
- 120 edge-originated prefixes.
- 12,000 route records per snapshot.

It is a graph reasoning workload, not a BGP protocol simulator.

## GraphRAG Boundary

GraphRAG may retrieve:

- graph facts from `GraphQueryService`
- route/event chunks derived from snapshots
- local documentation chunks from `docs/`, `README.md`, `GRAPHRAG_PLAN.md`, and `docs_kb/`

GraphRAG does not compute paths. Path and impact results come from the graph model or Neo4j query layer, then the LLM explains those facts.

## Persistence Boundary

- Neo4j stores graph nodes and relationships when available.
- Qdrant stores evidence vectors when available.
- Local in-process fallbacks support tests and offline demos.
- The snapshot JSON files remain the primary portable artifacts for reproducible demos.

## Production Gaps

The MVP intentionally leaves several integrations out of scope: NetBox, BGP-LS/BMP, gNMI/OpenConfig telemetry, SR-TE/PCEP, Batfish, authentication, multi-user sessions, and real vendor collector plugins.
