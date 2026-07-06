# Live FRR/containerlab Runbook

This runbook exercises the live collector against a four-router FRR lab.

```text
containerlab + FRR
-> docker exec vtysh JSON
-> Linux interface operstate
-> partial-success snapshot v2
-> diff, explain, API, and UI
```

## Prerequisites

Run these commands from WSL2/Linux, not native Windows PowerShell:

- Docker Desktop or Docker Engine running.
- `containerlab` installed and available on `PATH`.
- Python 3 available as `python3`.
- FRR image from `lab/containerlab/topology.clab.yml` pullable by Docker.

Native Windows shells remain suitable for sample mode, scale mode, tests, and reading files.

## Start the Lab

```bash
make lab-up
make bgp-show
```

`make bgp-show` prints BGP summaries from `r1`, `r2`, `r3`, and `r4`. Wait until the expected sessions are established before collecting the baseline.

## Collect the Before Snapshot

```bash
python3 -m src.collect --mode live --snapshot-id before --output data/snapshot_before.live.json
```

The collector reads:

- `show bgp ipv4 unicast summary json`
- `show bgp ipv4 unicast json`
- `/sys/class/net/<ifname>/operstate`

The output is snapshot v2 and includes `collection_status` plus `observed_at`, `stale_at`, and `freshness` on routes, sessions, and links.

## Break the Primary Link

```bash
make break-link
```

This shuts down `eth2` inside the `r2` container, which maps to the `r2-r4` link in the static lab inventory.

## Collect the After Snapshot

```bash
python3 -m src.collect --mode live --snapshot-id after --output data/snapshot_after.live.json --previous-snapshot data/snapshot_before.live.json
```

The explicit `--previous-snapshot` is recommended. It lets the collector reuse prior per-device data as stale if a device or section fails during collection.

Baseline lookup order:

1. Explicit `--previous-snapshot`.
2. Existing `--output` file.
3. Latest registered `source=live` snapshot.
4. No baseline.

## Explain the Change

```bash
python3 -m src.explain --before data/snapshot_before.live.json --after data/snapshot_after.live.json --src r1 --prefix 10.4.0.0/24
```

Expected result: `r1` changes from `r1 -> r2 -> r4` to `r1 -> r3 -> r4`, and the prefix remains reachable.

## Use the Workbench

Start the API from the repository root:

```bash
python3 -m uvicorn src.api:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000`, select the `Live` scenario, and inspect:

- live before/after snapshots
- selected path
- link and route freshness
- collection status and reused sections
- GraphRAG evidence

## Restore and Clean Up

```bash
make restore-link
make lab-down
```

Use `restore-link` when repeating the demo. Use `lab-down` when the lab is no longer needed.

## Optional Integration Test

```bash
RUN_LIVE_LAB=1 pytest -m live_lab
```

The integration test starts the lab, waits for the before path, breaks `r2-r4`, waits for the after path, checks the explanation, then attempts to restore and destroy the lab.
