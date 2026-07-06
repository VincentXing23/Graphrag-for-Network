# BGP-backed Network Digital Twin MVP

This repository is a working MVP for a BGP-backed network digital twin. It turns FRR-style control-plane state into versioned network snapshots, computes path and impact changes deterministically, and exposes the result through CLI tools, a FastAPI service, and a small GraphRAG workbench.

The project is intentionally an analysis and explanation system. It does not push configuration, control devices, or replace a network source of truth.

## What Works

- Snapshot v2 wire format for devices, links, BGP sessions, route candidates, events, and per-device collection status.
- Sample mode using stored FRR-like JSON, with no Docker or administrator rights required.
- Live lab mode using containerlab, Docker, FRR, `vtysh` JSON, and Linux interface state.
- Partial-success live collection: failed routers or failed data sections can reuse baseline data as `freshness=stale` instead of aborting the whole snapshot.
- Synthetic scale mode with a deterministic 4-region, 100-device topology and 12,000 route records per snapshot.
- Deterministic path lookup and before/after impact analysis over the normalized snapshot model.
- GraphRAG layer with Neo4j graph persistence, Qdrant/vector fallback, OpenAI-compatible LLM support, and local fallbacks for offline tests.
- Static Cytoscape workbench for sample, live, and scale scenarios.

## Repository Layout

```text
src/                  Core parser, collector, graph, API, retrieval, and UI code
src/static/           Static GraphRAG workbench
samples/              Stored FRR-like sample inputs
data/                 Built-in sample, live, and scale snapshots
lab/                  containerlab topology and FRR configs
docs/                 Architecture, schema, runbooks, API/UI notes
docs_kb/              Local knowledge-base seed directory for GraphRAG indexing
tests/                Unit, API, GraphRAG, parser, schema, and live-lab tests
docker/               API container build context
```

## Quick Start

Install dependencies in your preferred Python environment:

```bash
pip install -r requirements.txt
```

Run the no-admin sample demo:

```bash
python -m src.demo
python -m src.explain --before data/snapshot_before.json --after data/snapshot_after.json --src r1 --prefix 10.4.0.0/24
```

Generate and explain the scale scenario:

```bash
python -m src.generate_scale_graph --output-dir data/scale
python -m src.scale_explain --before data/scale/snapshot_before.scale.json --after data/scale/snapshot_after.scale.json --src region1-edge01 --prefix 10.4.15.0/24
```

Run tests:

```bash
python -m pytest
python -m tests.run_tests
```

`tests.run_tests` is a smaller dependency-light fallback. `pytest` is the preferred command once dependencies are installed.

## GraphRAG Workbench

Copy the example environment file and start the stack:

```bash
cp .env.example .env
docker compose up -d
```

Open:

```text
http://localhost:8000
```

The UI can switch between the sample, live, and scale scenarios. It shows topology, selected path, impact diff, snapshot freshness, collection status, GraphRAG answers, and evidence.

Useful API probes:

```bash
curl http://localhost:8000/health
curl http://localhost:8000/snapshots
curl "http://localhost:8000/graph/summary?snapshot_id=sample:after"
curl "http://localhost:8000/graph/path?snapshot_id=scale.synthetic:after&src_device=region1-edge01&prefix=10.4.15.0/24"
```

For local smoke tests without provider calls, set:

```bash
LLM_DISABLE=1
EMBEDDING_BACKEND=hash
```

## Live Lab

Live collection targets Linux or WSL2 with Docker and containerlab. Native Windows shells are fine for sample and API work, but the live lab depends on Linux networking and container namespaces.

```bash
make lab-up
make bgp-show
python3 -m src.collect --mode live --snapshot-id before --output data/snapshot_before.live.json
make break-link
python3 -m src.collect --mode live --snapshot-id after --output data/snapshot_after.live.json --previous-snapshot data/snapshot_before.live.json
python3 -m src.explain --before data/snapshot_before.live.json --after data/snapshot_after.live.json --src r1 --prefix 10.4.0.0/24
make restore-link
make lab-down
```

See [docs/live_lab.md](docs/live_lab.md) for the full runbook.

## Snapshot v2

The current on-disk format is `snapshot v2`. It keeps the existing `devices`, `links`, `bgp_sessions`, `routes`, and `events` wire shape while adding:

- `schema_version`, `source`, collection start/finish timestamps, and `collection_status`.
- All candidate routes per `(device, prefix)`, not only the selected best path.
- Route facts such as `local_pref`, `med`, `communities`, `candidate_rank`, and `bestpath_reason`.
- `observed_at`, `stale_at`, and `freshness` on routes, links, and sessions.

See [docs/schema_v2.md](docs/schema_v2.md) for field-level notes.

## Documentation

- [docs/README.md](docs/README.md): documentation index.
- [docs/design.md](docs/design.md): architecture and data flow.
- [docs/schema_v2.md](docs/schema_v2.md): snapshot v2 schema notes.
- [docs/graphrag_workbench.md](docs/graphrag_workbench.md): API, UI, GraphRAG, and retrieval notes.
- [docs/live_lab.md](docs/live_lab.md): live FRR/containerlab runbook.
- [docs/scale_layer.md](docs/scale_layer.md): synthetic scale scenario.
- [docs/no_admin_commands.md](docs/no_admin_commands.md): commands that do not require Docker or admin rights.
- [CONTRIBUTING.md](CONTRIBUTING.md): local setup and contribution checks.
- [docs/github_release_checklist.md](docs/github_release_checklist.md): pre-publication checklist.

## Current Boundaries

- The scale layer is deterministic graph reasoning, not a protocol simulator.
- GraphRAG explains evidence; it does not compute reachability or decide paths.
- Live collection is designed for FRR/containerlab in this MVP, not arbitrary vendor devices.
- NetBox, BGP-LS/BMP, gNMI/OpenConfig telemetry, SR-TE/PCEP, and Batfish integration are future extensions.

## License

No license file is included yet. Add one before publishing this repository as open source.
