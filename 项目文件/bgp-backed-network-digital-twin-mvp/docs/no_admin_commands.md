# No-Admin Commands

These commands run without WSL, Docker, containerlab, administrator rights, or real FRR containers.

Run from the repository root:

```bash
python -m src.demo
python -m src.explain --before data/snapshot_before.json --after data/snapshot_after.json --src r1 --prefix 10.4.0.0/24
python -m src.collect --mode sample --sample-dir samples/frr_after --snapshot-id after
python -m src.generate_scale_graph --output-dir data/scale
python -m src.scale_explain --before data/scale/snapshot_before.scale.json --after data/scale/snapshot_after.scale.json --src region1-edge01 --prefix 10.4.15.0/24
python -m tests.run_tests
```

If dependencies are installed, prefer:

```bash
python -m pytest
```

Optional local API without Docker:

```bash
export LLM_DISABLE=1
export EMBEDDING_BACKEND=hash
python -m uvicorn src.api:app --host 0.0.0.0 --port 8000
```

On Windows PowerShell:

```powershell
$env:LLM_DISABLE = "1"
$env:EMBEDDING_BACKEND = "hash"
python -m uvicorn src.api:app --host 0.0.0.0 --port 8000
```

Live lab commands intentionally stay out of this page. Use [live_lab.md](live_lab.md) from WSL2/Linux when Docker and containerlab are available.
