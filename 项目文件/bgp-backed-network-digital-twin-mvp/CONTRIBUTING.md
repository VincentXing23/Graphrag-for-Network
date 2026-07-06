# Contributing

Thanks for taking a look at this project. The MVP is small, so the contribution workflow is intentionally simple.

## Local Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Before Opening a Pull Request

Run:

```bash
python -m pytest
```

For dependency-light checks:

```bash
python -m tests.run_tests
```

For GraphRAG API changes, also run:

```bash
python -m pytest tests/test_graphrag_api.py tests/test_graphrag_graph_builder.py tests/test_graphrag_retrieval.py
```

## Development Notes

- Keep snapshot files compatible with snapshot v2 unless a migration plan is documented.
- Keep deterministic graph/path logic separate from LLM explanation logic.
- Do not commit `.env`, credentials, private runbooks, customer data, or generated runtime indexes.
- Prefer small, focused changes with tests that cover behavior rather than implementation details.

## Live Lab Changes

Live lab changes require Linux or WSL2 with Docker and containerlab. Use:

```bash
RUN_LIVE_LAB=1 pytest -m live_lab
```

Only run this integration test when the lab dependencies are available.
