# Snapshot v2

Snapshot v2 is the current on-disk wire format. It evolves the original JSON shape instead of replacing it, so existing readers can continue to reason over `devices`, `links`, `bgp_sessions`, `routes`, and `events`.

## Top-level Fields

```json
{
  "schema_version": "v2",
  "snapshot_id": "after",
  "source": "sample",
  "ts": "2026-06-19T00:05:00Z",
  "collection_started_at": "2026-06-19T00:05:00Z",
  "collection_finished_at": "2026-06-19T00:05:00Z",
  "devices": [],
  "links": [],
  "bgp_sessions": [],
  "routes": [],
  "events": [],
  "collection_status": []
}
```

Important fields:

- `schema_version`: currently `v2`.
- `snapshot_id`: raw snapshot name in the file.
- `source`: `sample`, `live`, `scale.synthetic`, or another producer name.
- `ts`: canonical snapshot timestamp.
- `collection_started_at` and `collection_finished_at`: collection window.
- `collection_status`: per-device collection result.

`snapshot_utils.normalize_snapshot()` canonicalizes IDs as `<source>:<snapshot_id>` when needed. For example, `snapshot_id=after` and `source=sample` becomes `sample:after` in the registry and API.

## Route Records

Snapshot v2 stores all candidates for a `(device, prefix)` pair. The selected route keeps `best=true`.

Fields added or standardized in v2:

- `local_pref`: integer or `null`.
- `med`: integer or `null`.
- `communities`: list of strings.
- `candidate_rank`: integer or `null`.
- `bestpath_reason`: list of reason tokens.
- `observed_at`: timestamp or `null`.
- `stale_at`: timestamp or `null`.
- `freshness`: `fresh`, `stale`, or `unknown`.

Best-path reason tokens:

- `higher_local_pref`
- `shorter_as_path`
- `lower_origin_code`
- `lower_med`
- `only_path`
- `unknown`

The parser trusts FRR's selected best path and uses the tokens as explanatory metadata.

## Link and Session Freshness

`links` and `bgp_sessions` also carry:

- `observed_at`
- `stale_at`
- `freshness`

If live interface state is missing and there is no baseline to reuse, a link may be emitted with `status="unknown"` and `freshness="unknown"`.

## Collection Status

Each device gets one `collection_status` record:

```json
{
  "device": "r1",
  "success": true,
  "error": null,
  "attempted_at": "2026-06-20T05:45:21Z",
  "last_successful_at": "2026-06-20T05:45:21Z",
  "stale_at": null,
  "reused_data": false,
  "reused_sections": []
}
```

`success=true` means `summary`, `routes`, and `interfaces` were all collected fresh for that device. If a section is reused from a baseline, `success=false`, `reused_data=true`, and `reused_sections` lists the reused sections.

## Compatibility

The reader side accepts:

- v1 legacy wire snapshots.
- v1/v2 dataclass snapshots.
- v2 wire snapshots.

Normalization preserves v2 fields instead of dropping them. Existing diff and path logic still compares only `best=true` route records, so candidate routes do not create false path-change events.
