"""Static inventory for the four-router FRR/containerlab demo.

Compatibility layer: loads topology from configs/lab_topology.yaml.
"""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any

from .inventory.yaml_inventory import load_inventory

DEFAULT_LAB_NAME = "bgp-backed-network-digital-twin-mvp"
DEFAULT_TOPOLOGY_FILE = "lab/containerlab/topology.clab.yml"
DEFAULT_CONFIG_PATH = "configs/lab_topology.yaml"


def _resolve_config_path() -> Path:
    candidate = Path(__file__).resolve().parent.parent / DEFAULT_CONFIG_PATH
    if candidate.exists():
        return candidate
    return Path(DEFAULT_CONFIG_PATH)


_inventory = load_inventory(_resolve_config_path())

ROUTERS: dict[str, dict[str, Any]] = {
    name: {"asn": router.asn, "router_id": router.router_id, "role": router.role}
    for name, router in _inventory.routers.items()
}

LINKS: list[dict[str, str]] = [
    {
        "id": link.id,
        "a": link.source,
        "z": link.target,
        "a_interface": link.source_interface,
        "z_interface": link.target_interface,
        "a_ip": link.source_ip,
        "z_ip": link.target_ip,
    }
    for link in _inventory.links
]

PREFIX_ORIGINS = dict(_inventory.prefix_origins)


def router_names() -> list[str]:
    return sorted(ROUTERS)


def router_asns() -> dict[str, int]:
    return {name: int(router["asn"]) for name, router in ROUTERS.items()}


def devices() -> list[dict[str, Any]]:
    return [
        {
            "id": name,
            "hostname": name,
            "asn": router["asn"],
            "router_id": router["router_id"],
            "role": router["role"],
        }
        for name, router in sorted(ROUTERS.items())
    ]


def container_name(lab_name: str, router_name: str) -> str:
    return f"clab-{lab_name}-{router_name}"


def peer_ip_to_device() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for link in LINKS:
        mapping[_host_ip(link["a_ip"])] = link["a"]
        mapping[_host_ip(link["z_ip"])] = link["z"]
    return mapping


def device_for_peer_ip(peer_ip: str | None) -> str | None:
    if not peer_ip:
        return None
    if peer_ip in ROUTERS:
        return peer_ip
    return peer_ip_to_device().get(str(peer_ip))


def origin_device_for_route(prefix: str, as_path: list[int]) -> str | None:
    if prefix in PREFIX_ORIGINS:
        return PREFIX_ORIGINS[prefix]
    if not as_path:
        return None
    asn_to_router = {int(router["asn"]): name for name, router in ROUTERS.items()}
    return asn_to_router.get(as_path[-1])


def links_with_status(
    status_by_id: dict[str, str] | None = None,
    source: str = "inventory",
    observed_at_by_id: dict[str, str | None] | None = None,
    stale_at_by_id: dict[str, str | None] | None = None,
    freshness_by_id: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    statuses = status_by_id or {}
    observed_at_by_id = observed_at_by_id or {}
    stale_at_by_id = stale_at_by_id or {}
    freshness_by_id = freshness_by_id or {}
    return [
        {
            "id": link["id"],
            "a": link["a"],
            "z": link["z"],
            "a_interface": link["a_interface"],
            "z_interface": link["z_interface"],
            "status": statuses.get(link["id"], "up"),
            "source": source,
            "observed_at": observed_at_by_id.get(link["id"]),
            "stale_at": stale_at_by_id.get(link["id"]),
            "freshness": freshness_by_id.get(link["id"], "unknown"),
        }
        for link in LINKS
    ]


def link_statuses_from_interfaces(interface_states: dict[str, dict[str, str]]) -> dict[str, str]:
    statuses: dict[str, str] = {}
    for link in LINKS:
        a_state = interface_states.get(link["a"], {}).get(link["a_interface"])
        z_state = interface_states.get(link["z"], {}).get(link["z_interface"])
        if a_state is None or z_state is None:
            statuses[link["id"]] = "unknown"
            continue
        statuses[link["id"]] = "up" if a_state == "up" and z_state == "up" else "down"
    return statuses


def shortest_device_path(src: str, dst: str, links: list[dict[str, Any]]) -> list[str]:
    if src == dst:
        return [src]

    adjacency: dict[str, set[str]] = {name: set() for name in ROUTERS}
    for link in links:
        if link.get("status") != "up":
            continue
        adjacency.setdefault(link["a"], set()).add(link["z"])
        adjacency.setdefault(link["z"], set()).add(link["a"])

    seen = {src}
    queue: deque[tuple[str, list[str]]] = deque([(src, [src])])
    while queue:
        node, path = queue.popleft()
        for next_node in sorted(adjacency.get(node, set())):
            if next_node in seen:
                continue
            next_path = path + [next_node]
            if next_node == dst:
                return next_path
            seen.add(next_node)
            queue.append((next_node, next_path))
    return []


def _host_ip(cidr: str) -> str:
    return cidr.split("/", 1)[0]
