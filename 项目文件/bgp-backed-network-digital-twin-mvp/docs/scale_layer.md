# Synthetic Scale Scenario

The scale scenario demonstrates that the same snapshot, graph, diff, API, UI, and GraphRAG flow can work beyond the four-router lab.

## Topology

The generator creates:

- 4 regions.
- 100 devices total.
- 2 core, 8 aggregation, and 15 edge devices per region.
- 194 physical links with interface metadata.
- 388 directional BGP session records.
- 120 edge-originated prefixes.
- 12,000 route records per snapshot.

It is not a BGP protocol simulator. Paths are computed from graph state and stored as `path_devices` so the existing diff engine and UI can reason over them.

## Generate Snapshots

```bash
python -m src.generate_scale_graph --output-dir data/scale
```

This writes:

```text
data/scale/snapshot_before.scale.json
data/scale/snapshot_after.scale.json
```

The default after snapshot marks this inter-region core link down:

```text
region2-core01-region3-core01
```

## Explain Impact

```bash
python -m src.scale_explain --before data/scale/snapshot_before.scale.json --after data/scale/snapshot_after.scale.json --src region1-edge01 --prefix 10.4.15.0/24
```

The output includes:

- failed event
- before path
- after path
- reachability
- impacted prefix count
- impacted device count
- top impacted regions

## Workbench

Start the API and select the `Scale` scenario:

```bash
python -m uvicorn src.api:app --host 0.0.0.0 --port 8000
```

The UI uses:

```text
before: scale.synthetic:before
after:  scale.synthetic:after
src:    region1-edge01
prefix: 10.4.15.0/24
```

The graph view switches to a more stable layout for the 100-node topology.

## Boundary

The scale layer is useful for demonstration and regression testing. It should not be presented as a real control-plane simulator or a replacement for vendor/device telemetry.
