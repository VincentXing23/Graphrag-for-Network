# Documentation Index

This directory contains the public-facing project documentation.

## Start Here

- [../README.md](../README.md): repository overview, quick start, scenario summary.
- [design.md](design.md): architecture, data flow, and major components.
- [schema_v2.md](schema_v2.md): snapshot v2 wire-shape notes and compatibility rules.
- [graphrag_workbench.md](graphrag_workbench.md): FastAPI endpoints, static UI, and GraphRAG behavior.

## Scenario Runbooks

- [no_admin_commands.md](no_admin_commands.md): sample-mode commands that run without Docker, WSL, or admin rights.
- [live_lab.md](live_lab.md): FRR/containerlab live collection loop.
- [scale_layer.md](scale_layer.md): deterministic 100-device scale scenario.
- [demo_script.md](demo_script.md): short talk track for a live demo.

## Roadmap

- [future_extensions.md](future_extensions.md): extension ideas that are not part of the current MVP.
- [github_release_checklist.md](github_release_checklist.md): checks before publishing the repository.
- [../GRAPHRAG_PLAN.md](../GRAPHRAG_PLAN.md): GraphRAG implementation status and next steps.
- [../CONTRIBUTING.md](../CONTRIBUTING.md): contribution workflow and test expectations.

## Documentation Rules

- Keep commands copy-pasteable from the repository root unless a document says otherwise.
- Keep public docs free of local absolute paths and private credentials.
- Prefer `snapshot v2` terminology when describing the current data model.
- Clearly separate deterministic graph reasoning from LLM/GraphRAG explanation.
