"""Graph query helpers with Neo4j and deterministic local fallback."""

from __future__ import annotations

import time
from typing import Any

from .diff_snapshots import summarize_changes
from .graph_db import Neo4jClient
from .graph_model import get_prefix_path as local_get_prefix_path
from .snapshot_utils import resolve_snapshot


class _TTLCache:
    def __init__(self, ttl_seconds: int = 30) -> None:
        self.ttl_seconds = ttl_seconds
        self._store: dict[tuple[Any, ...], tuple[float, Any]] = {}

    def get(self, key: tuple[Any, ...]) -> Any | None:
        record = self._store.get(key)
        if record is None:
            return None
        expires_at, value = record
        if expires_at < time.time():
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: tuple[Any, ...], value: Any) -> None:
        self._store[key] = (time.time() + self.ttl_seconds, value)


class GraphQueryService:
    def __init__(self, graph_client: Neo4jClient | None = None, allow_fallback: bool = True) -> None:
        self.graph_client = graph_client
        self.allow_fallback = allow_fallback
        self.cache = _TTLCache(ttl_seconds=30)

    def get_prefix_path(self, snapshot_id: str, src_device: str, prefix: str) -> dict[str, Any]:
        cache_key = ("path", snapshot_id, src_device, prefix)
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached

        if self.graph_client and self.graph_client.available:
            result = self._get_prefix_path_neo4j(snapshot_id, src_device, prefix)
            if result is not None:
                self.cache.set(cache_key, result)
                return result

        if not self.allow_fallback:
            raise RuntimeError("Graph query backend unavailable")
        snapshot = resolve_snapshot(snapshot_id)
        path = local_get_prefix_path(snapshot, src_device, prefix)
        result = {
            "snapshot_id": snapshot_id,
            "src_device": src_device,
            "prefix": prefix,
            **path,
            "topology": _topology_from_snapshot(snapshot, highlight_path=path.get("path", [])),
            "backend": "local",
        }
        self.cache.set(cache_key, result)
        return result

    def get_path_diff(self, before_snapshot_id: str, after_snapshot_id: str, src_device: str, prefix: str) -> dict[str, Any]:
        before = self.get_prefix_path(before_snapshot_id, src_device, prefix)
        after = self.get_prefix_path(after_snapshot_id, src_device, prefix)
        return {
            "before_snapshot_id": before_snapshot_id,
            "after_snapshot_id": after_snapshot_id,
            "src_device": src_device,
            "prefix": prefix,
            "before_path": before.get("path", []),
            "after_path": after.get("path", []),
            "before_next_hop": before.get("next_hop"),
            "after_next_hop": after.get("next_hop"),
            "changed": before.get("path", []) != after.get("path", []),
            "reachable": after.get("reachable", False),
            "before_observed_at": before.get("observed_at"),
            "after_observed_at": after.get("observed_at"),
            "before_stale_at": before.get("stale_at"),
            "after_stale_at": after.get("stale_at"),
            "before_freshness": before.get("freshness"),
            "after_freshness": after.get("freshness"),
            "topology": after.get("topology"),
            "backend": after.get("backend"),
        }

    def get_failure_impact(self, before_snapshot_id: str, after_snapshot_id: str) -> dict[str, Any]:
        cache_key = ("impact", before_snapshot_id, after_snapshot_id)
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached

        if self.graph_client and self.graph_client.available:
            neo4j_result = self._get_failure_impact_neo4j(before_snapshot_id, after_snapshot_id)
            if neo4j_result is not None:
                self.cache.set(cache_key, neo4j_result)
                return neo4j_result

        before_snapshot = resolve_snapshot(before_snapshot_id)
        after_snapshot = resolve_snapshot(after_snapshot_id)
        summary = summarize_changes(before_snapshot, after_snapshot)
        result = {
            "before_snapshot_id": before_snapshot_id,
            "after_snapshot_id": after_snapshot_id,
            "link_changes": summary["links"],
            "route_changes": summary["routes"],
            "events": summary["events"],
            "topology": _topology_from_snapshot(after_snapshot),
            "backend": "local",
        }
        self.cache.set(cache_key, result)
        return result

    def get_topology_summary(self, snapshot_id: str) -> dict[str, Any]:
        cache_key = ("summary", snapshot_id)
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached

        if self.graph_client and self.graph_client.available:
            query = """
            MATCH (s:Snapshot {id: $snapshot_id})
            OPTIONAL MATCH (d:Device)
            OPTIONAL MATCH (l:Link)-[c:CAPTURED_IN]->(s)
            OPTIONAL MATCH (r:RouteObservation)-[:CAPTURED_IN]->(s)
            OPTIONAL MATCH (b:BgpSession)-[:CAPTURED_IN]->(s)
            OPTIONAL MATCH (e:Event)-[:CAPTURED_IN]->(s)
            RETURN count(DISTINCT d) AS device_count,
                   count(DISTINCT l) AS link_count,
                   count(DISTINCT r) AS route_count,
                   count(DISTINCT b) AS bgp_session_count,
                   count(DISTINCT e) AS event_count
            """
            rows = self.graph_client.run_query(query, {"snapshot_id": snapshot_id})
            if rows:
                result = {"snapshot_id": snapshot_id, **rows[0], "backend": "neo4j"}
                self.cache.set(cache_key, result)
                return result

        snapshot = resolve_snapshot(snapshot_id)
        result = {
            "snapshot_id": snapshot_id,
            "device_count": len(snapshot.get("devices", [])),
            "link_count": len(snapshot.get("links", [])),
            "route_count": len(snapshot.get("routes", [])),
            "bgp_session_count": len(snapshot.get("bgp_sessions", [])),
            "event_count": len(snapshot.get("events", [])),
            "backend": "local",
        }
        self.cache.set(cache_key, result)
        return result

    def _get_prefix_path_neo4j(self, snapshot_id: str, src_device: str, prefix: str) -> dict[str, Any] | None:
        query = """
        MATCH (d:Device {id: $src_device})-[best:BEST_PATH_TO {snapshot_id: $snapshot_id}]->(p:Prefix {cidr: $prefix})
        OPTIONAL MATCH (ro:RouteObservation {id: best.route_observation_id})-[:CAPTURED_IN]->(s:Snapshot {id: $snapshot_id})
        RETURN coalesce(ro.path_devices, best.path_devices, []) AS path,
               best.next_hop_device AS next_hop,
               coalesce(ro.valid, best.valid, false) AS reachable,
               coalesce(ro.observed_at, best.observed_at) AS observed_at,
               coalesce(ro.stale_at, best.stale_at) AS stale_at,
               coalesce(ro.freshness, best.freshness, 'unknown') AS freshness,
               ro.local_pref AS local_pref,
               ro.med AS med,
               coalesce(ro.communities, []) AS communities,
               ro.candidate_rank AS candidate_rank,
               coalesce(ro.bestpath_reason, []) AS bestpath_reason,
               coalesce(ro.as_path, []) AS as_path,
               s.id AS snapshot_id
        """
        rows = self.graph_client.run_query(
            query,
            {"snapshot_id": snapshot_id, "src_device": src_device, "prefix": prefix},
        )
        if not rows:
            return None
        topology = self._get_topology_neo4j(snapshot_id, highlight_path=rows[0].get("path") or [])
        return {
            "snapshot_id": snapshot_id,
            "src_device": src_device,
            "prefix": prefix,
            "path": rows[0].get("path") or [],
            "next_hop": rows[0].get("next_hop"),
            "reachable": bool(rows[0].get("reachable")),
            "observed_at": rows[0].get("observed_at"),
            "stale_at": rows[0].get("stale_at"),
            "freshness": rows[0].get("freshness"),
            "local_pref": rows[0].get("local_pref"),
            "med": rows[0].get("med"),
            "communities": rows[0].get("communities") or [],
            "candidate_rank": rows[0].get("candidate_rank"),
            "bestpath_reason": rows[0].get("bestpath_reason") or [],
            "as_path": rows[0].get("as_path") or [],
            "topology": topology,
            "backend": "neo4j",
        }

    def _get_failure_impact_neo4j(self, before_snapshot_id: str, after_snapshot_id: str) -> dict[str, Any] | None:
        query = """
        MATCH (d:Device)-[b:BEST_PATH_TO {snapshot_id: $before_snapshot_id}]->(p:Prefix)
        MATCH (d)-[a:BEST_PATH_TO {snapshot_id: $after_snapshot_id}]->(p)
        WHERE coalesce(b.path_devices, []) <> coalesce(a.path_devices, [])
        RETURN d.id AS device,
               p.cidr AS prefix,
               coalesce(b.path_devices, []) AS before_path,
               coalesce(a.path_devices, []) AS after_path,
               coalesce(a.valid, true) AS reachable,
               coalesce(b.observed_at, '') AS before_observed_at,
               coalesce(a.observed_at, '') AS after_observed_at,
               coalesce(b.stale_at, '') AS before_stale_at,
               coalesce(a.stale_at, '') AS after_stale_at,
               coalesce(b.freshness, 'unknown') AS before_freshness,
               coalesce(a.freshness, 'unknown') AS after_freshness
        ORDER BY device, prefix
        """
        rows = self.graph_client.run_query(
            query,
            {"before_snapshot_id": before_snapshot_id, "after_snapshot_id": after_snapshot_id},
        )
        if rows is None:
            return None
        topology = self._get_topology_neo4j(after_snapshot_id)
        return {
            "before_snapshot_id": before_snapshot_id,
            "after_snapshot_id": after_snapshot_id,
            "link_changes": [],
            "route_changes": rows,
            "events": [],
            "topology": topology,
            "backend": "neo4j",
        }

    def _get_topology_neo4j(self, snapshot_id: str, highlight_path: list[str] | None = None) -> dict[str, Any]:
        device_rows = self.graph_client.run_query(
            "MATCH (d:Device) RETURN d.id AS id, d.hostname AS hostname, d.role AS role, d.asn AS asn ORDER BY d.id"
        )
        link_rows = self.graph_client.run_query(
            """
            MATCH (l:Link)-[c:CAPTURED_IN]->(s:Snapshot {id: $snapshot_id})
            RETURN l.id AS id,
                   l.a AS a,
                   l.z AS z,
                   coalesce(c.status, l.status, 'unknown') AS status,
                   coalesce(c.freshness, l.freshness, 'unknown') AS freshness,
                   coalesce(c.observed_at, l.observed_at) AS observed_at,
                   coalesce(c.stale_at, l.stale_at) AS stale_at
            ORDER BY l.id
            """,
            {"snapshot_id": snapshot_id},
        )
        return _topology_from_graph_rows(device_rows, link_rows, highlight_path or [])


def _topology_from_graph_rows(device_rows: list[dict[str, Any]], link_rows: list[dict[str, Any]], highlight_path: list[str]) -> dict[str, Any]:
    highlight_edges = {frozenset((left, right)) for left, right in zip(highlight_path, highlight_path[1:])}
    return {
        "nodes": [
            {"data": {"id": row["id"], "label": row.get("hostname") or row["id"], "role": row.get("role"), "asn": row.get("asn")}}
            for row in device_rows
        ],
        "edges": [
            {
                "data": {
                    "id": row["id"],
                    "source": row["a"],
                    "target": row["z"],
                    "status": row.get("status", "unknown"),
                    "freshness": row.get("freshness", "unknown"),
                    "observed_at": row.get("observed_at"),
                    "stale_at": row.get("stale_at"),
                    "highlighted": frozenset((row["a"], row["z"])) in highlight_edges,
                }
            }
            for row in link_rows
        ],
    }


def _topology_from_snapshot(snapshot: dict[str, Any], highlight_path: list[str] | None = None) -> dict[str, Any]:
    device_rows = snapshot.get("devices", [])
    link_rows = snapshot.get("links", [])
    highlight_edges = {frozenset((left, right)) for left, right in zip((highlight_path or []), (highlight_path or [])[1:])}
    return {
        "nodes": [
            {"data": {"id": row["id"], "label": row.get("hostname") or row["id"], "role": row.get("role"), "asn": row.get("asn")}}
            for row in device_rows
        ],
        "edges": [
            {
                "data": {
                    "id": row["id"],
                    "source": row["a"],
                    "target": row["z"],
                    "status": row.get("status", "unknown"),
                    "freshness": row.get("freshness", "unknown"),
                    "observed_at": row.get("observed_at"),
                    "stale_at": row.get("stale_at"),
                    "highlighted": frozenset((row["a"], row["z"])) in highlight_edges,
                }
            }
            for row in link_rows
        ],
    }
