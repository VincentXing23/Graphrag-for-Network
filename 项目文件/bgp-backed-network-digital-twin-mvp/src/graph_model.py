"""Topology and path helpers for normalized snapshots."""

from __future__ import annotations

from collections import deque
from typing import Any

try:
    import networkx as nx  # type: ignore
except ModuleNotFoundError:  # pragma: no cover - exercised in this environment
    nx = None


class SimpleGraph:
    """Small fallback used when NetworkX is not installed."""

    def __init__(self) -> None:
        self.adj: dict[str, set[str]] = {}
        self.edge_data: dict[tuple[str, str], dict[str, Any]] = {}

    def add_node(self, node: str, **attrs: Any) -> None:
        self.adj.setdefault(node, set())

    def add_edge(self, left: str, right: str, **attrs: Any) -> None:
        self.add_node(left)
        self.add_node(right)
        self.adj[left].add(right)
        self.adj[right].add(left)
        self.edge_data[tuple(sorted([left, right]))] = attrs

    def has_edge(self, a: str, z: str) -> bool:
        return tuple(sorted([a, z])) in self.edge_data


def build_topology_graph(snapshot: dict[str, Any]):
    graph = nx.Graph() if nx else SimpleGraph()
    for device in snapshot.get("devices", []):
        graph.add_node(device["id"], **device)
    for link in snapshot.get("links", []):
        if link.get("status") == "up":
            graph.add_edge(link["a"], link["z"], **link)
    return graph


def link_status_map(snapshot: dict[str, Any]) -> dict[str, str]:
    return {link["id"]: link.get("status", "unknown") for link in snapshot.get("links", [])}


def _shortest_path(graph: Any, src: str, dst: str) -> list[str] | None:
    if nx:
        try:
            return list(nx.shortest_path(graph, src, dst))
        except Exception:
            return None
    seen = {src}
    queue: deque[tuple[str, list[str]]] = deque([(src, [src])])
    while queue:
        node, path = queue.popleft()
        if node == dst:
            return path
        for nxt in sorted(graph.adj.get(node, [])):
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, path + [nxt]))
    return None


def get_prefix_path(snapshot: dict[str, Any], src_device: str, prefix: str) -> dict[str, Any]:
    candidates = [
        route for route in snapshot.get("routes", [])
        if route.get("device") == src_device and route.get("prefix") == prefix and route.get("best")
    ]
    if not candidates:
        return {
            "reachable": False,
            "prefix": prefix,
            "src_device": src_device,
            "path": [],
            "next_hop": None,
            "observed_at": None,
            "stale_at": None,
            "freshness": "unknown",
        }

    route = candidates[0]
    route_facts = _route_facts(route)
    if route.get("path_devices"):
        return {
            "reachable": bool(route.get("valid", True)),
            "prefix": prefix,
            "src_device": src_device,
            "path": route["path_devices"],
            "next_hop": route.get("next_hop_device"),
            "source": "route.path_devices",
            "observed_at": route.get("observed_at"),
            "stale_at": route.get("stale_at"),
            "freshness": route.get("freshness", "unknown"),
            **route_facts,
        }

    graph = build_topology_graph(snapshot)
    origin = route.get("origin_device") or "r4"
    path = _shortest_path(graph, src_device, origin) or []
    return {
        "reachable": bool(path),
        "prefix": prefix,
        "src_device": src_device,
        "path": path,
        "next_hop": path[1] if len(path) > 1 else None,
        "source": "computed.shortest_path",
        "observed_at": route.get("observed_at"),
        "stale_at": route.get("stale_at"),
        "freshness": route.get("freshness", "unknown"),
        **route_facts,
    }


def _route_facts(route: dict[str, Any]) -> dict[str, Any]:
    return {
        "local_pref": route.get("local_pref"),
        "med": route.get("med"),
        "communities": list(route.get("communities", [])),
        "candidate_rank": route.get("candidate_rank"),
        "bestpath_reason": list(route.get("bestpath_reason", [])),
        "as_path": list(route.get("as_path", [])),
    }


def affected_prefixes(before_snapshot: dict[str, Any], after_snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    impacts: list[dict[str, Any]] = []
    before_routes = {(r.get("device"), r.get("prefix")): r for r in before_snapshot.get("routes", []) if r.get("best")}
    after_routes = {(r.get("device"), r.get("prefix")): r for r in after_snapshot.get("routes", []) if r.get("best")}
    for key, before in sorted(before_routes.items()):
        after = after_routes.get(key)
        if not after:
            impacts.append(
                {
                    "device": key[0],
                    "prefix": key[1],
                    "before_path": before.get("path_devices", []),
                    "after_path": [],
                    "reachable": False,
                    "before_observed_at": before.get("observed_at"),
                    "after_observed_at": None,
                    "before_stale_at": before.get("stale_at"),
                    "after_stale_at": None,
                    "before_freshness": before.get("freshness", "unknown"),
                    "after_freshness": "unknown",
                }
            )
            continue
        if before.get("path_devices") != after.get("path_devices"):
            impacts.append(
                {
                    "device": key[0],
                    "prefix": key[1],
                    "before_path": before.get("path_devices", []),
                    "after_path": after.get("path_devices", []),
                    "reachable": bool(after.get("valid", True)),
                    "before_observed_at": before.get("observed_at"),
                    "after_observed_at": after.get("observed_at"),
                    "before_stale_at": before.get("stale_at"),
                    "after_stale_at": after.get("stale_at"),
                    "before_freshness": before.get("freshness", "unknown"),
                    "after_freshness": after.get("freshness", "unknown"),
                }
            )
    return impacts
