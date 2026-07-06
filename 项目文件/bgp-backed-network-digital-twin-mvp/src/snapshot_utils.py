"""Helpers for working with legacy and normalized snapshots."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from .config import ROOT_DIR, ensure_runtime_dirs, get_settings


REGISTRY_FILE = "snapshot_registry.json"
SNAPSHOT_DIR = "snapshots"


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    return cleaned.strip("_") or "snapshot"


def detect_snapshot_source(snapshot: dict[str, Any]) -> str:
    for key in ("source",):
        value = snapshot.get(key)
        if value:
            return str(value)

    for collection_name in ("links", "routes", "events"):
        for item in snapshot.get(collection_name, []) or []:
            value = item.get("source")
            if value:
                return str(value)

    return "snapshot"


def _freshness_for(item: dict[str, Any], default: str = "fresh") -> str:
    freshness = item.get("freshness")
    if freshness:
        return str(freshness)
    if item.get("stale_at"):
        return "stale"
    return default


def _normalize_link(item: dict[str, Any], source: str, ts: str) -> dict[str, Any]:
    return {
        "id": item["id"],
        "a": item["a"],
        "z": item["z"],
        "a_interface": item.get("a_interface"),
        "z_interface": item.get("z_interface"),
        "status": item.get("status", "unknown"),
        "source": item.get("source", source),
        "observed_at": item.get("observed_at") or ts or None,
        "stale_at": item.get("stale_at"),
        "freshness": _freshness_for(item),
    }


def _normalize_session(item: dict[str, Any], source: str, ts: str) -> dict[str, Any]:
    return {
        "id": item.get("id") or f"{item.get('local_device', item.get('router'))}-{item.get('remote_device', item.get('peer'))}",
        "router": item.get("router") or item.get("local_device") or item.get("local"),
        "local_device": item.get("local_device") or item.get("local"),
        "remote_device": item.get("remote_device") or item.get("peer"),
        "local_as": item.get("local_as"),
        "remote_as": item.get("remote_as") or item.get("peer_asn"),
        "state": item.get("state", "Unknown"),
        "pfx_rcd": item.get("pfx_rcd", 0),
        "uptime": item.get("uptime", "unknown"),
        "source": item.get("source", source),
        "observed_at": item.get("observed_at") or ts or None,
        "stale_at": item.get("stale_at"),
        "freshness": _freshness_for(item),
    }


def _normalize_route(item: dict[str, Any], source: str, ts: str) -> dict[str, Any]:
    return {
        "device": item.get("device") or item.get("router"),
        "prefix": item["prefix"],
        "best": bool(item.get("best", item.get("selected", False))),
        "next_hop_device": item.get("next_hop_device") or item.get("next_hop") or None,
        "as_path": list(item.get("as_path", [])),
        "path_devices": list(item.get("path_devices", [])),
        "valid": bool(item.get("valid", True)),
        "metric": item.get("metric"),
        "local_pref": item.get("local_pref"),
        "med": item.get("med"),
        "communities": list(item.get("communities", [])),
        "candidate_rank": item.get("candidate_rank"),
        "bestpath_reason": list(item.get("bestpath_reason", ["only_path"] if item.get("best", item.get("selected", False)) else ["unknown"])),
        "origin_device": item.get("origin_device"),
        "source": item.get("source", source),
        "observed_at": item.get("observed_at") or ts or None,
        "stale_at": item.get("stale_at"),
        "freshness": _freshness_for(item),
    }


def _normalize_collection_status(item: dict[str, Any], ts: str) -> dict[str, Any]:
    return {
        "device": item.get("device"),
        "success": bool(item.get("success", False)),
        "error": item.get("error"),
        "attempted_at": item.get("attempted_at") or ts or None,
        "last_successful_at": item.get("last_successful_at"),
        "stale_at": item.get("stale_at"),
        "reused_data": bool(item.get("reused_data", False)),
        "reused_sections": list(item.get("reused_sections", [])),
    }


def normalize_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    if "devices" in snapshot and "links" in snapshot and "routes" in snapshot:
        source = detect_snapshot_source(snapshot)
        raw_snapshot_id = str(snapshot.get("snapshot_id") or snapshot.get("id") or "snapshot")
        canonical_snapshot_id = raw_snapshot_id if ":" in raw_snapshot_id else f"{_slug(source)}:{raw_snapshot_id}"
        ts = str(snapshot.get("ts") or snapshot.get("generated_at") or snapshot.get("collection_finished_at") or "")
        return {
            "schema_version": str(snapshot.get("schema_version") or "v1"),
            "snapshot_id": canonical_snapshot_id,
            "raw_snapshot_id": raw_snapshot_id,
            "source": source,
            "ts": ts,
            "collection_started_at": snapshot.get("collection_started_at") or ts or None,
            "collection_finished_at": snapshot.get("collection_finished_at") or ts or None,
            "devices": list(snapshot.get("devices", [])),
            "links": [_normalize_link(item, source, ts) for item in snapshot.get("links", [])],
            "bgp_sessions": [_normalize_session(item, source, ts) for item in snapshot.get("bgp_sessions", [])],
            "routes": [_normalize_route(item, source, ts) for item in snapshot.get("routes", [])],
            "events": list(snapshot.get("events", [])),
            "collection_status": [
                _normalize_collection_status(item, ts)
                for item in snapshot.get("collection_status", [])
            ],
        }

    if "inventory" in snapshot and "bgp_routes" in snapshot:
        routers = snapshot.get("inventory", {}).get("routers", {})
        links = snapshot.get("inventory", {}).get("links", [])
        devices = []
        for name, attrs in routers.items():
            row = {"id": name, "hostname": name}
            row.update(attrs)
            devices.append(row)

        legacy = {
            "schema_version": snapshot.get("schema_version", "v1"),
            "snapshot_id": snapshot.get("source", "snapshot"),
            "ts": snapshot.get("generated_at", ""),
            "source": snapshot.get("source", "snapshot"),
            "collection_started_at": snapshot.get("collection_started_at") or snapshot.get("generated_at"),
            "collection_finished_at": snapshot.get("collection_finished_at") or snapshot.get("generated_at"),
            "devices": devices,
            "links": links,
            "bgp_sessions": [
                {
                    "id": f"{neighbor['local']}-{neighbor['peer']}",
                    "router": neighbor["local"],
                    "local_device": neighbor["local"],
                    "remote_device": neighbor["peer"],
                    "local_as": routers.get(neighbor["local"], {}).get("asn"),
                    "remote_as": neighbor.get("peer_asn"),
                    "state": neighbor.get("state", "Unknown"),
                    "pfx_rcd": neighbor.get("pfx_rcd", 0),
                    "uptime": neighbor.get("uptime", "unknown"),
                    "observed_at": neighbor.get("observed_at"),
                    "stale_at": neighbor.get("stale_at"),
                    "freshness": neighbor.get("freshness", "fresh"),
                }
                for neighbor in snapshot.get("bgp_neighbors", []) or []
            ],
            "routes": [
                {
                    "device": route["router"],
                    "prefix": route["prefix"],
                    "best": bool(route.get("selected", False)),
                    "next_hop_device": route.get("next_hop") or None,
                    "as_path": list(route.get("as_path", [])),
                    "path_devices": list(route.get("path_devices", [])),
                    "valid": bool(route.get("valid", True)),
                    "metric": route.get("metric"),
                    "local_pref": route.get("local_pref"),
                    "med": route.get("med"),
                    "communities": list(route.get("communities", [])),
                    "candidate_rank": route.get("candidate_rank"),
                    "bestpath_reason": list(route.get("bestpath_reason", [])),
                    "origin_device": route.get("origin_device"),
                    "observed_at": route.get("observed_at"),
                    "stale_at": route.get("stale_at"),
                    "freshness": route.get("freshness", "fresh"),
                }
                for route in snapshot.get("bgp_routes", []) or []
            ],
            "events": list(snapshot.get("events", [])),
            "collection_status": [
                {
                    "device": status.get("device"),
                    "success": status.get("success", False),
                    "error": status.get("error"),
                    "attempted_at": status.get("attempted_at"),
                    "last_successful_at": status.get("last_successful_at"),
                    "stale_at": status.get("stale_at"),
                    "reused_data": status.get("reused_data", False),
                    "reused_sections": status.get("reused_sections", []),
                }
                for status in snapshot.get("collection_status", []) or []
            ],
        }
        return normalize_snapshot(legacy)

    raise ValueError("Unsupported snapshot shape")


def load_snapshot_file(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as fh:
        raw = json.load(fh)
    return normalize_snapshot(raw)


def _registry_path_value(path: str | Path) -> str:
    candidate = Path(path)
    try:
        return candidate.resolve().relative_to(ROOT_DIR.resolve()).as_posix()
    except ValueError:
        return str(candidate)


def _resolve_registry_path(path: str | Path) -> Path:
    candidate = Path(path)
    if candidate.exists():
        return candidate
    if not candidate.is_absolute():
        return ROOT_DIR / candidate
    return candidate


def registry_path() -> Path:
    ensure_runtime_dirs()
    return get_settings().graph_rag_data_path / REGISTRY_FILE


def snapshot_storage_dir() -> Path:
    ensure_runtime_dirs()
    path = get_settings().graph_rag_data_path / SNAPSHOT_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_registry(path: str | Path | None = None) -> dict[str, Any]:
    actual_path = Path(path) if path else registry_path()
    if not actual_path.exists():
        return {}
    with actual_path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def save_registry(registry: dict[str, Any], path: str | Path | None = None) -> None:
    actual_path = Path(path) if path else registry_path()
    actual_path.parent.mkdir(parents=True, exist_ok=True)
    actual_path.write_text(json.dumps(registry, indent=2, ensure_ascii=False), encoding="utf-8")


def register_snapshot(snapshot: dict[str, Any], source_path: str | Path | None = None, path: str | Path | None = None) -> dict[str, Any]:
    persisted_source = Path(source_path) if source_path else None
    if persisted_source is None:
        persisted_source = snapshot_storage_dir() / f"{_slug(snapshot['snapshot_id'])}.json"
        persisted_source.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False), encoding="utf-8")

    registry = load_registry(path)
    entry = {
        "snapshot_id": snapshot["snapshot_id"],
        "raw_snapshot_id": snapshot["raw_snapshot_id"],
        "source": snapshot["source"],
        "ts": snapshot["ts"],
        "path": _registry_path_value(persisted_source),
    }
    registry[snapshot["snapshot_id"]] = entry
    save_registry(registry, path)
    return entry


def built_in_snapshot_paths() -> list[Path]:
    return [
        ROOT_DIR / "data" / "snapshot_before.json",
        ROOT_DIR / "data" / "snapshot_after.json",
        ROOT_DIR / "data" / "snapshot_before.live.json",
        ROOT_DIR / "data" / "snapshot_after.live.json",
        ROOT_DIR / "data" / "scale" / "snapshot_before.scale.json",
        ROOT_DIR / "data" / "scale" / "snapshot_after.scale.json",
    ]


def ensure_builtin_snapshots_registered(path: str | Path | None = None) -> dict[str, Any]:
    registry = load_registry(path)
    changed = False
    for candidate in built_in_snapshot_paths():
        if not candidate.exists():
            continue
        normalized = load_snapshot_file(candidate)
        entry = {
            "snapshot_id": normalized["snapshot_id"],
            "raw_snapshot_id": normalized["raw_snapshot_id"],
            "source": normalized["source"],
            "ts": normalized["ts"],
            "path": _registry_path_value(candidate),
        }
        if registry.get(normalized["snapshot_id"]) != entry:
            registry[normalized["snapshot_id"]] = entry
            changed = True
    if changed:
        save_registry(registry, path)
    return registry


def resolve_snapshot(snapshot_id: str, path: str | Path | None = None) -> dict[str, Any]:
    registry = ensure_builtin_snapshots_registered(path)
    entry = registry.get(snapshot_id)
    if not entry or not entry.get("path"):
        raise KeyError(f"snapshot '{snapshot_id}' is not registered")
    return load_snapshot_file(_resolve_registry_path(entry["path"]))
