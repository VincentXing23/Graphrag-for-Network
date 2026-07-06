"""Build and persist graph payloads from normalized snapshots."""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
from pathlib import Path
from typing import Any

from .graph_db import Neo4jClient
from .snapshot_utils import load_snapshot_file, normalize_snapshot, register_snapshot


def _hash_text(value: str) -> str:
    return hashlib.sha1(value.encode("utf-8")).hexdigest()[:16]


def _route_observation_id(snapshot_id: str, route: dict[str, Any], index: int) -> str:
    signature = json.dumps(
        {
            "device": route.get("device"),
            "prefix": route.get("prefix"),
            "next_hop_device": route.get("next_hop_device"),
            "best": route.get("best"),
            "path_devices": route.get("path_devices", []),
            "as_path": route.get("as_path", []),
            "local_pref": route.get("local_pref"),
            "med": route.get("med"),
            "communities": route.get("communities", []),
        },
        sort_keys=True,
    )
    return f"{snapshot_id}:route:{index}:{_hash_text(signature)}"


def _interface_name(link: dict[str, Any], side: str) -> str:
    interface_key = f"{side}_interface"
    if link.get(interface_key):
        return str(link[interface_key])
    if side == "a":
        return f"to-{link['z']}"
    return f"to-{link['a']}"


def _snapshot_properties(snapshot: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": snapshot["snapshot_id"],
        "properties": {
            "id": snapshot["snapshot_id"],
            "raw_snapshot_id": snapshot["raw_snapshot_id"],
            "schema_version": snapshot.get("schema_version", "v1"),
            "source": snapshot["source"],
            "generated_at": snapshot["ts"],
            "collection_started_at": snapshot.get("collection_started_at"),
            "collection_finished_at": snapshot.get("collection_finished_at"),
            "valid_from": snapshot["ts"],
            "valid_to": None,
            "confidence": 1.0,
        },
    }


def build_graph_payload(snapshot_input: dict[str, Any]) -> dict[str, Any]:
    snapshot = normalize_snapshot(snapshot_input)
    device_rows: dict[str, dict[str, Any]] = {}
    interface_rows: dict[str, dict[str, Any]] = {}
    link_rows: dict[str, dict[str, Any]] = {}
    session_rows: dict[str, dict[str, Any]] = {}
    prefix_rows: dict[str, dict[str, Any]] = {}
    route_rows: dict[str, dict[str, Any]] = {}
    event_rows: dict[str, dict[str, Any]] = {}
    collection_status_rows: dict[str, dict[str, Any]] = {}
    relationships: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for device in snapshot["devices"]:
        device_rows[device["id"]] = {
            "id": device["id"],
            "properties": {
                **device,
                "valid_from": snapshot["ts"],
                "valid_to": None,
                "confidence": 1.0,
            },
        }

    for link in snapshot["links"]:
        a_name = _interface_name(link, "a")
        z_name = _interface_name(link, "z")
        a_if_id = f"{link['a']}:{a_name}"
        z_if_id = f"{link['z']}:{z_name}"
        interface_rows[a_if_id] = {
            "id": a_if_id,
            "properties": {
                "id": a_if_id,
                "device_id": link["a"],
                "name": a_name,
                "valid_from": snapshot["ts"],
                "valid_to": None,
                "confidence": 1.0,
            },
        }
        interface_rows[z_if_id] = {
            "id": z_if_id,
            "properties": {
                "id": z_if_id,
                "device_id": link["z"],
                "name": z_name,
                "valid_from": snapshot["ts"],
                "valid_to": None,
                "confidence": 1.0,
            },
        }
        link_rows[link["id"]] = {
            "id": link["id"],
            "properties": {
                "id": link["id"],
                "a": link["a"],
                "z": link["z"],
                "a_interface": a_name,
                "z_interface": z_name,
                "source": link.get("source", snapshot["source"]),
                "status": link.get("status", "unknown"),
                "observed_at": link.get("observed_at"),
                "stale_at": link.get("stale_at"),
                "freshness": link.get("freshness", "unknown"),
                "valid_from": snapshot["ts"],
                "valid_to": None,
                "confidence": 1.0,
            },
        }
        relationships["HAS_INTERFACE"].append({"start": link["a"], "end": a_if_id, "properties": {"snapshot_id": snapshot["snapshot_id"]}})
        relationships["HAS_INTERFACE"].append({"start": link["z"], "end": z_if_id, "properties": {"snapshot_id": snapshot["snapshot_id"]}})
        relationships["CONNECTED_TO"].append(
            {
                "start": a_if_id,
                "end": z_if_id,
                "properties": {
                    "link_id": link["id"],
                    "snapshot_id": snapshot["snapshot_id"],
                    "status": link.get("status", "unknown"),
                    "observed_at": link.get("observed_at"),
                    "stale_at": link.get("stale_at"),
                    "freshness": link.get("freshness", "unknown"),
                    "generated_at": snapshot["ts"],
                    "source": link.get("source", snapshot["source"]),
                    "valid_from": snapshot["ts"],
                    "valid_to": None,
                    "confidence": 1.0,
                },
            }
        )
        relationships["CONNECTED_TO"].append({"start": link["id"], "end": a_if_id, "properties": {"snapshot_id": snapshot["snapshot_id"], "endpoint": "a"}})
        relationships["CONNECTED_TO"].append({"start": link["id"], "end": z_if_id, "properties": {"snapshot_id": snapshot["snapshot_id"], "endpoint": "z"}})
        relationships["CAPTURED_IN"].append(
            {
                "start": link["id"],
                "end": snapshot["snapshot_id"],
                "properties": {
                    "snapshot_id": snapshot["snapshot_id"],
                    "status": link.get("status", "unknown"),
                    "observed_at": link.get("observed_at"),
                    "stale_at": link.get("stale_at"),
                    "freshness": link.get("freshness", "unknown"),
                    "generated_at": snapshot["ts"],
                    "source": link.get("source", snapshot["source"]),
                    "valid_from": snapshot["ts"],
                    "valid_to": None,
                    "confidence": 1.0,
                },
            }
        )

    for session in snapshot["bgp_sessions"]:
        session_id = f"{snapshot['snapshot_id']}:{session['local_device']}->{session['remote_device']}"
        session_rows[session_id] = {
            "id": session_id,
            "properties": {
                "id": session_id,
                "session_key": session.get("id"),
                "router": session.get("router", session["local_device"]),
                "local_device": session["local_device"],
                "remote_device": session["remote_device"],
                "local_as": session.get("local_as"),
                "remote_as": session.get("remote_as"),
                "state": session.get("state", "Unknown"),
                "pfx_rcd": session.get("pfx_rcd", 0),
                "uptime": session.get("uptime", "unknown"),
                "observed_at": session.get("observed_at"),
                "stale_at": session.get("stale_at"),
                "freshness": session.get("freshness", "unknown"),
                "snapshot_id": snapshot["snapshot_id"],
                "generated_at": snapshot["ts"],
                "source": snapshot["source"],
                "valid_from": snapshot["ts"],
                "valid_to": None,
                "confidence": 1.0,
            },
        }
        relationships["PEERS_WITH"].append({"start": session_id, "end": session["local_device"], "properties": {"endpoint_role": "local", "snapshot_id": snapshot["snapshot_id"]}})
        relationships["PEERS_WITH"].append({"start": session_id, "end": session["remote_device"], "properties": {"endpoint_role": "remote", "snapshot_id": snapshot["snapshot_id"]}})
        relationships["CAPTURED_IN"].append({"start": session_id, "end": snapshot["snapshot_id"], "properties": {"snapshot_id": snapshot["snapshot_id"], "generated_at": snapshot["ts"], "source": snapshot["source"]}})

    for index, route in enumerate(snapshot["routes"]):
        prefix_rows[route["prefix"]] = {
            "cidr": route["prefix"],
            "properties": {
                "cidr": route["prefix"],
                "prefix": route["prefix"],
                "valid_from": snapshot["ts"],
                "valid_to": None,
                "confidence": 1.0,
            },
        }
        route_id = _route_observation_id(snapshot["snapshot_id"], route, index)
        route_rows[route_id] = {
            "id": route_id,
            "properties": {
                "id": route_id,
                "device": route["device"],
                "prefix": route["prefix"],
                "next_hop_device": route.get("next_hop_device"),
                "best": bool(route.get("best", False)),
                "valid": bool(route.get("valid", True)),
                "metric": route.get("metric"),
                "local_pref": route.get("local_pref"),
                "med": route.get("med"),
                "communities": list(route.get("communities", [])),
                "candidate_rank": route.get("candidate_rank"),
                "bestpath_reason": list(route.get("bestpath_reason", [])),
                "origin_device": route.get("origin_device"),
                "path_devices": list(route.get("path_devices", [])),
                "as_path": list(route.get("as_path", [])),
                "observed_at": route.get("observed_at"),
                "stale_at": route.get("stale_at"),
                "freshness": route.get("freshness", "unknown"),
                "snapshot_id": snapshot["snapshot_id"],
                "generated_at": snapshot["ts"],
                "source": route.get("source", snapshot["source"]),
                "valid_from": snapshot["ts"],
                "valid_to": None,
                "confidence": 1.0,
            },
        }
        relationships["ANNOUNCES"].append({"start": route_id, "end": route["prefix"], "properties": {"snapshot_id": snapshot["snapshot_id"]}})
        relationships["CAPTURED_IN"].append({"start": route_id, "end": snapshot["snapshot_id"], "properties": {"snapshot_id": snapshot["snapshot_id"], "generated_at": snapshot["ts"], "source": route.get("source", snapshot["source"])}})
        if route.get("next_hop_device"):
            relationships["LEARNED_FROM"].append({"start": route_id, "end": route["next_hop_device"], "properties": {"snapshot_id": snapshot["snapshot_id"], "relationship": "next_hop"}})
        if route.get("best"):
            relationships["BEST_PATH_TO"].append(
                {
                    "start": route["device"],
                    "end": route["prefix"],
                    "properties": {
                        "snapshot_id": snapshot["snapshot_id"],
                        "route_observation_id": route_id,
                        "next_hop_device": route.get("next_hop_device"),
                        "path_devices": list(route.get("path_devices", [])),
                        "valid": bool(route.get("valid", True)),
                        "observed_at": route.get("observed_at"),
                        "stale_at": route.get("stale_at"),
                        "freshness": route.get("freshness", "unknown"),
                        "generated_at": snapshot["ts"],
                        "source": route.get("source", snapshot["source"]),
                        "confidence": 1.0,
                    },
                }
            )

    for index, event in enumerate(snapshot["events"]):
        event_id = f"{snapshot['snapshot_id']}:event:{index}"
        event_rows[event_id] = {
            "id": event_id,
            "properties": {
                "id": event_id,
                **event,
                "snapshot_id": snapshot["snapshot_id"],
                "generated_at": snapshot["ts"],
                "source": snapshot["source"],
                "valid_from": snapshot["ts"],
                "valid_to": None,
                "confidence": 1.0,
            },
        }
        relationships["CAPTURED_IN"].append({"start": event_id, "end": snapshot["snapshot_id"], "properties": {"snapshot_id": snapshot["snapshot_id"], "generated_at": snapshot["ts"], "source": snapshot["source"]}})
        target = event.get("target")
        if target in link_rows:
            relationships["AFFECTS"].append({"start": event_id, "end": target, "properties": {"snapshot_id": snapshot["snapshot_id"], "target_type": "Link"}})
        elif target in device_rows:
            relationships["AFFECTS"].append({"start": event_id, "end": target, "properties": {"snapshot_id": snapshot["snapshot_id"], "target_type": "Device"}})
        elif target in prefix_rows:
            relationships["AFFECTS"].append({"start": event_id, "end": target, "properties": {"snapshot_id": snapshot["snapshot_id"], "target_type": "Prefix"}})

    for status in snapshot.get("collection_status", []):
        status_id = f"{snapshot['snapshot_id']}:collection:{status['device']}"
        collection_status_rows[status_id] = {
            "id": status_id,
            "properties": {
                "id": status_id,
                "device": status.get("device"),
                "success": bool(status.get("success", False)),
                "error": status.get("error"),
                "attempted_at": status.get("attempted_at"),
                "last_successful_at": status.get("last_successful_at"),
                "stale_at": status.get("stale_at"),
                "reused_data": bool(status.get("reused_data", False)),
                "reused_sections": list(status.get("reused_sections", [])),
                "snapshot_id": snapshot["snapshot_id"],
                "generated_at": snapshot["ts"],
            },
        }
        relationships["CAPTURED_IN"].append({"start": status_id, "end": snapshot["snapshot_id"], "properties": {"snapshot_id": snapshot["snapshot_id"], "generated_at": snapshot["ts"], "source": snapshot["source"]}})
        if status.get("device") in device_rows:
            relationships["OBSERVED_ON"].append({"start": status_id, "end": status["device"], "properties": {"snapshot_id": snapshot["snapshot_id"]}})

    return {
        "snapshot": snapshot,
        "nodes": {
            "Snapshot": [_snapshot_properties(snapshot)],
            "Device": list(device_rows.values()),
            "Interface": list(interface_rows.values()),
            "Link": list(link_rows.values()),
            "BgpSession": list(session_rows.values()),
            "Prefix": list(prefix_rows.values()),
            "RouteObservation": list(route_rows.values()),
            "Event": list(event_rows.values()),
            "CollectionStatus": list(collection_status_rows.values()),
        },
        "relationships": dict(relationships),
    }


def persist_graph_payload(client: Neo4jClient, payload: dict[str, Any]) -> None:
    if not client.available:
        return
    client.ensure_schema()
    node_key_fields = {
        "Snapshot": "id",
        "Device": "id",
        "Interface": "id",
        "Link": "id",
        "BgpSession": "id",
        "Prefix": "cidr",
        "RouteObservation": "id",
        "Event": "id",
        "CollectionStatus": "id",
        "DocumentChunk": "id",
        "Explanation": "id",
    }
    for label, rows in payload["nodes"].items():
        client.upsert_nodes(label, rows, key_field=node_key_fields[label])

    relationship_specs = {
        "HAS_INTERFACE": ("Device", "Interface", "id", "id"),
        "CONNECTED_TO": ("Link", "Interface", "id", "id"),
        "PEERS_WITH": ("BgpSession", "Device", "id", "id"),
        "ANNOUNCES": ("RouteObservation", "Prefix", "id", "cidr"),
        "LEARNED_FROM": ("RouteObservation", "Device", "id", "id"),
        "CAPTURED_IN": (None, "Snapshot", "id", "id"),
        "BEST_PATH_TO": ("Device", "Prefix", "id", "cidr"),
        "OBSERVED_ON": ("CollectionStatus", "Device", "id", "id"),
        "AFFECTS": (None, None, "id", "id"),
        "MENTIONS": (None, None, "id", "id"),
        "EXPLAINS": (None, None, "id", "id"),
    }
    for rel_type, rows in payload["relationships"].items():
        if not rows:
            continue
        if rel_type == "CONNECTED_TO":
            link_rows = [row for row in rows if ":" not in row["start"] and ":" in row["end"]]
            interface_rows = [row for row in rows if ":" in row["start"] and ":" in row["end"]]
            if link_rows:
                client.upsert_relationships(rel_type, link_rows, "Link", "Interface")
            if interface_rows:
                client.upsert_relationships(rel_type, interface_rows, "Interface", "Interface")
            continue
        if rel_type == "CAPTURED_IN":
            for row in rows:
                start_label = _dynamic_label_for_id(payload, row["start"])
                client.upsert_relationships(rel_type, [row], start_label, "Snapshot")
            continue
        if rel_type in {"AFFECTS", "MENTIONS", "EXPLAINS"}:
            for row in rows:
                start_label = _dynamic_label_for_id(payload, row["start"])
                end_label = _dynamic_label_for_id(payload, row["end"])
                client.upsert_relationships(rel_type, [row], start_label, end_label)
            continue
        start_label, end_label, start_key, end_key = relationship_specs[rel_type]
        client.upsert_relationships(rel_type, rows, start_label, end_label, start_key, end_key)


def _dynamic_label_for_id(payload: dict[str, Any], node_id: str) -> str:
    for label, rows in payload["nodes"].items():
        for row in rows:
            if row.get("id") == node_id or row.get("cidr") == node_id:
                return label
    if node_id.count(":") >= 2 and ":event:" in node_id:
        return "Event"
    raise KeyError(f"Unable to resolve label for node id '{node_id}'")


def build_event_chunks(snapshot_input: dict[str, Any]) -> list[dict[str, Any]]:
    snapshot = normalize_snapshot(snapshot_input)
    chunks: list[dict[str, Any]] = []
    for index, event in enumerate(snapshot["events"]):
        target = event.get("target", "unknown")
        text = (
            f"时间 {snapshot['ts']}，事件 {event.get('type', 'unknown')} 影响 {target}。"
            f" 状态变化 {event.get('before', 'unknown')} -> {event.get('after', 'unknown')}。"
        )
        chunks.append(
            {
                "chunk_id": f"{snapshot['snapshot_id']}:event:{index}",
                "text": text,
                "source_type": "event",
                "source_path": snapshot["snapshot_id"],
                "entity_ids": [target] if isinstance(target, str) else [],
                "snapshot_id": snapshot["snapshot_id"],
                "timestamp": snapshot["ts"],
                "tags": ["event", event.get("type", "unknown")],
            }
        )
    for index, route in enumerate(snapshot["routes"]):
        if not route.get("best"):
            continue
        path = " -> ".join(route.get("path_devices", [])) or "unreachable"
        text = (
            f"快照 {snapshot['snapshot_id']} 中，设备 {route['device']} 到前缀 {route['prefix']} 的最佳路径是 {path}。"
            f" 下一跳 {route.get('next_hop_device') or 'none'}，AS_PATH {route.get('as_path', [])}。"
        )
        communities = ",".join(route.get("communities", [])) or "none"
        bestpath_reason = ",".join(route.get("bestpath_reason", [])) or "unknown"
        text = (
            f"SNAPSHOT {snapshot['snapshot_id']} route {route['device']} -> {route['prefix']} "
            f"BEST_PATH {path}. NEXT_HOP {route.get('next_hop_device') or 'none'} "
            f"AS_PATH {route.get('as_path', [])}. LOCAL_PREF {route.get('local_pref')} "
            f"MED {route.get('med')} communities {communities} freshness {route.get('freshness', 'unknown')} "
            f"observed_at {route.get('observed_at') or 'unknown'} stale_at {route.get('stale_at') or 'none'} "
            f"bestpath_reason {bestpath_reason}."
        )
        chunks.append(
            {
                "chunk_id": f"{snapshot['snapshot_id']}:route:{index}",
                "text": text,
                "source_type": "route",
                "source_path": snapshot["snapshot_id"],
                "entity_ids": [route["device"], route["prefix"], *(route.get("path_devices", []))],
                "snapshot_id": snapshot["snapshot_id"],
                "timestamp": snapshot["ts"],
                "tags": ["route", "best_path"],
            }
        )
    return chunks


def load_snapshot_for_ingest(path: str | Path) -> dict[str, Any]:
    snapshot = load_snapshot_file(path)
    register_snapshot(snapshot, path)
    return snapshot
