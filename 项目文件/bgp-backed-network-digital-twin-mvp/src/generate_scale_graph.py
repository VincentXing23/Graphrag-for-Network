"""Generate deterministic 100-device synthetic scale snapshots."""

from __future__ import annotations

import argparse
from collections import defaultdict
from heapq import heappop, heappush
import json
from pathlib import Path
from typing import Any

REGION_COUNT = 4
CORES_PER_REGION = 2
AGGS_PER_REGION = 8
EDGES_PER_REGION = 15
PREFIXES_PER_EDGE = 2
SCHEMA_VERSION = "v2"

DEFAULT_FAILURE_LINK_ID = "region2-core01-region3-core01"
BEFORE_TS = "2026-06-20T00:00:00Z"
AFTER_TS = "2026-06-20T00:05:00Z"


def build_scale_snapshots(failed_link_id: str = DEFAULT_FAILURE_LINK_ID) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build before/after snapshots for the synthetic enterprise topology."""
    devices = _build_devices()
    links = _build_links()
    prefixes = _build_prefixes()

    if failed_link_id and not any(link["id"] == failed_link_id for link in links):
        raise ValueError(f"unknown failed link id: {failed_link_id}")

    before_links = _links_with_status(links)
    after_links = _links_with_status(links, failed_link_id=failed_link_id)
    event = {
        "type": "link_down",
        "target": failed_link_id,
        "before": "up",
        "after": "down",
        "scope": "scale.synthetic",
        "description": "Synthetic inter-region core failure for deterministic impact analysis.",
    }

    before = _build_snapshot("before", BEFORE_TS, devices, before_links, prefixes, events=[])
    after = _build_snapshot("after", AFTER_TS, devices, after_links, prefixes, events=[event])
    return before, after


def write_scale_snapshots(output_dir: str | Path, failed_link_id: str = DEFAULT_FAILURE_LINK_ID) -> tuple[Path, Path]:
    """Write scale snapshots and return the before/after paths."""
    before, after = build_scale_snapshots(failed_link_id)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    before_path = output_path / "snapshot_before.scale.json"
    after_path = output_path / "snapshot_after.scale.json"
    before_path.write_text(json.dumps(before, indent=2, sort_keys=True), encoding="utf-8")
    after_path.write_text(json.dumps(after, indent=2, sort_keys=True), encoding="utf-8")
    return before_path, after_path


def _build_devices() -> list[dict[str, Any]]:
    devices: list[dict[str, Any]] = []
    for region in range(1, REGION_COUNT + 1):
        for index in range(1, CORES_PER_REGION + 1):
            devices.append(_device(region, "core", index))
        for index in range(1, AGGS_PER_REGION + 1):
            devices.append(_device(region, "aggregation", index))
        for index in range(1, EDGES_PER_REGION + 1):
            devices.append(_device(region, "edge", index))
    return devices


def _device(region: int, role: str, index: int) -> dict[str, Any]:
    role_octets = {"core": 1, "aggregation": 2, "edge": 3}
    role_offsets = {"core": 0, "aggregation": 20, "edge": 40}
    device_id = _device_id(region, role, index)
    return {
        "id": device_id,
        "hostname": device_id,
        "asn": 65000 + (region * 100) + role_offsets[role] + index,
        "router_id": f"{region}.{role_octets[role]}.{index}.1",
        "role": role,
        "region": f"region{region}",
    }


def _build_links() -> list[dict[str, Any]]:
    links: list[dict[str, Any]] = []
    interface_numbers: dict[str, int] = defaultdict(int)

    def add_link(a: str, z: str, link_type: str, cost: int) -> None:
        interface_numbers[a] += 1
        interface_numbers[z] += 1
        link_number = len(links) + 1
        links.append(
            {
                "id": f"{a}-{z}",
                "a": a,
                "z": z,
                "a_interface": f"eth{interface_numbers[a]}",
                "z_interface": f"eth{interface_numbers[z]}",
                "a_ip": f"172.31.{link_number}.1/30",
                "z_ip": f"172.31.{link_number}.2/30",
                "cost": cost,
                "status": "up",
                "source": "scale.synthetic",
                "type": link_type,
                "observed_at": BEFORE_TS,
                "stale_at": None,
                "freshness": "fresh",
            }
        )

    for region in range(1, REGION_COUNT + 1):
        core1 = _device_id(region, "core", 1)
        core2 = _device_id(region, "core", 2)
        add_link(core1, core2, "intra_region_core", cost=2)

        for agg in range(1, AGGS_PER_REGION + 1):
            aggregation = _device_id(region, "aggregation", agg)
            add_link(aggregation, core1, "aggregation_to_core", cost=1)
            add_link(aggregation, core2, "aggregation_to_core", cost=2)

        for edge in range(1, EDGES_PER_REGION + 1):
            edge_device = _device_id(region, "edge", edge)
            primary_agg = ((edge - 1) % AGGS_PER_REGION) + 1
            secondary_agg = (edge % AGGS_PER_REGION) + 1
            add_link(edge_device, _device_id(region, "aggregation", primary_agg), "edge_to_aggregation", cost=1)
            add_link(edge_device, _device_id(region, "aggregation", secondary_agg), "edge_to_aggregation", cost=2)

    for region in range(1, REGION_COUNT):
        add_link(
            _device_id(region, "core", 1),
            _device_id(region + 1, "core", 1),
            "inter_region_primary",
            cost=1,
        )
    for region in range(1, REGION_COUNT):
        add_link(
            _device_id(region, "core", 2),
            _device_id(region + 1, "core", 2),
            "inter_region_backup",
            cost=4,
        )

    return links


def _build_prefixes() -> list[dict[str, str]]:
    prefixes: list[dict[str, str]] = []
    for region in range(1, REGION_COUNT + 1):
        for edge in range(1, EDGES_PER_REGION + 1):
            origin = _device_id(region, "edge", edge)
            prefixes.append(
                {
                    "prefix": f"10.{region}.{edge}.0/24",
                    "origin_device": origin,
                    "region": f"region{region}",
                }
            )
            prefixes.append(
                {
                    "prefix": f"10.{region}.{edge + 100}.0/24",
                    "origin_device": origin,
                    "region": f"region{region}",
                }
            )
    return prefixes


def _links_with_status(links: list[dict[str, Any]], failed_link_id: str | None = None) -> list[dict[str, Any]]:
    updated: list[dict[str, Any]] = []
    for link in links:
        item = dict(link)
        item["status"] = "down" if failed_link_id and item["id"] == failed_link_id else "up"
        item["observed_at"] = AFTER_TS if failed_link_id else BEFORE_TS
        updated.append(item)
    return updated


def _build_snapshot(
    snapshot_id: str,
    ts: str,
    devices: list[dict[str, Any]],
    links: list[dict[str, Any]],
    prefixes: list[dict[str, str]],
    events: list[dict[str, Any]],
) -> dict[str, Any]:
    collection_status = [
        {
            "device": device["id"],
            "success": True,
            "error": None,
            "attempted_at": ts,
            "last_successful_at": ts,
            "stale_at": None,
            "reused_data": False,
            "reused_sections": [],
        }
        for device in devices
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "snapshot_id": snapshot_id,
        "source": "scale.synthetic",
        "ts": ts,
        "collection_started_at": ts,
        "collection_finished_at": ts,
        "devices": devices,
        "links": links,
        "bgp_sessions": _build_bgp_sessions(devices, links, prefixes),
        "routes": _build_routes(devices, links, prefixes),
        "events": events,
        "collection_status": collection_status,
        "metadata": {
            "mode": "scale.synthetic",
            "regions": REGION_COUNT,
            "cores_per_region": CORES_PER_REGION,
            "aggregation_per_region": AGGS_PER_REGION,
            "edges_per_region": EDGES_PER_REGION,
            "prefixes_per_edge": PREFIXES_PER_EDGE,
        },
    }


def _build_bgp_sessions(
    devices: list[dict[str, Any]],
    links: list[dict[str, Any]],
    prefixes: list[dict[str, str]],
) -> list[dict[str, Any]]:
    asn_by_device = {device["id"]: device["asn"] for device in devices}
    sessions: list[dict[str, Any]] = []
    for link in links:
        state = "Established" if link.get("status") == "up" else "Idle"
        prefix_count = len(prefixes) if state == "Established" else 0
        for local, remote in ((link["a"], link["z"]), (link["z"], link["a"])):
            sessions.append(
                {
                    "id": f"{local}-to-{remote}",
                    "router": local,
                    "local_device": local,
                    "remote_device": remote,
                    "local_as": asn_by_device[local],
                    "remote_as": asn_by_device[remote],
                    "state": state,
                    "uptime": "synthetic" if state == "Established" else "0",
                    "pfx_rcd": prefix_count,
                    "type": "bgp_session",
                    "observed_at": BEFORE_TS if link.get("status") == "up" else AFTER_TS,
                    "stale_at": None,
                    "freshness": "fresh",
                }
            )
    return sessions


def _build_routes(
    devices: list[dict[str, Any]],
    links: list[dict[str, Any]],
    prefixes: list[dict[str, str]],
) -> list[dict[str, Any]]:
    asn_by_device = {device["id"]: device["asn"] for device in devices}
    routes: list[dict[str, Any]] = []
    for device in devices:
        src = device["id"]
        for prefix in prefixes:
            path = _shortest_path(src, prefix["origin_device"], links)
            valid = bool(path)
            routes.append(
                {
                    "device": src,
                    "prefix": prefix["prefix"],
                    "best": True,
                    "valid": valid,
                    "next_hop_device": path[1] if len(path) > 1 else None,
                    "as_path": [asn_by_device[node] for node in path[1:]] if path else [],
                    "path_devices": path,
                    "origin_device": prefix["origin_device"],
                    "metric": len(path) - 1 if path else None,
                    "source": "scale.synthetic",
                    "local_pref": None,
                    "med": len(path) - 1 if path else None,
                    "communities": [],
                    "candidate_rank": 1,
                    "bestpath_reason": ["only_path"],
                    "observed_at": AFTER_TS if any(link.get("status") == "down" for link in links) else BEFORE_TS,
                    "stale_at": None,
                    "freshness": "fresh",
                }
            )
    return routes


def _shortest_path(src: str, dst: str, links: list[dict[str, Any]]) -> list[str]:
    if src == dst:
        return [src]

    adjacency: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for link in links:
        if link.get("status") != "up":
            continue
        cost = int(link.get("cost", 1))
        adjacency[link["a"]].append((link["z"], cost))
        adjacency[link["z"]].append((link["a"], cost))

    heap: list[tuple[int, tuple[str, ...], str]] = [(0, (src,), src)]
    best: dict[str, tuple[int, tuple[str, ...]]] = {src: (0, (src,))}

    while heap:
        cost, path, node = heappop(heap)
        if best.get(node) != (cost, path):
            continue
        if node == dst:
            return list(path)

        for neighbor, edge_cost in sorted(adjacency.get(node, [])):
            next_cost = cost + edge_cost
            next_path = path + (neighbor,)
            current = best.get(neighbor)
            if current is None or next_cost < current[0] or (next_cost == current[0] and next_path < current[1]):
                best[neighbor] = (next_cost, next_path)
                heappush(heap, (next_cost, next_path, neighbor))

    return []


def _device_id(region: int, role: str, index: int) -> str:
    role_tokens = {"core": "core", "aggregation": "agg", "edge": "edge"}
    return f"region{region}-{role_tokens[role]}{index:02d}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate deterministic 100-device scale snapshots.")
    parser.add_argument("--output-dir", default="data/scale")
    parser.add_argument("--failed-link", default=DEFAULT_FAILURE_LINK_ID)
    args = parser.parse_args(argv)

    before_path, after_path = write_scale_snapshots(args.output_dir, args.failed_link)
    before, after = build_scale_snapshots(args.failed_link)
    print(f"Generated scale before snapshot: {before_path}")
    print(f"Generated scale after snapshot: {after_path}")
    print(f"Devices: {len(before['devices'])}")
    print(f"Links: {len(before['links'])}")
    print(f"BGP sessions: {len(before['bgp_sessions'])}")
    print(f"Routes per snapshot: {len(before['routes'])}")
    print(f"Failure: {after['events'][0]['target']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
