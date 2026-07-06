"""Parse FRR JSON into normalized BGP facts."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from .lab_inventory import (
    device_for_peer_ip,
    devices,
    link_statuses_from_interfaces,
    links_with_status,
    origin_device_for_route,
    router_asns,
    router_names,
    shortest_device_path,
)
from .models.snapshot import (
    SCHEMA_VERSION,
    BgpNeighbor,
    BgpRoute,
    CollectionStatus,
    NetworkSnapshot,
    make_snapshot,
    validate_snapshot,
)

ROUTER_ASN = router_asns()
BESTPATH_REASON_ORDER = (
    "higher_local_pref",
    "shorter_as_path",
    "lower_origin_code",
    "lower_med",
    "only_path",
    "unknown",
)


def load_json(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _pick_peer_container(raw: dict[str, Any]) -> dict[str, Any]:
    ipv4 = raw.get("ipv4Unicast") or raw.get("ipv4_unicast") or {}
    return ipv4.get("peers") or raw.get("peers") or {}


def _pick_routes(raw: dict[str, Any]) -> dict[str, Any]:
    ipv4 = raw.get("ipv4Unicast") or raw.get("ipv4_unicast") or {}
    return raw.get("routes") or ipv4.get("routes") or {}


def _local_as(router_name: str, raw: dict[str, Any]) -> int | None:
    ipv4 = raw.get("ipv4Unicast") or raw.get("ipv4_unicast") or {}
    value = raw.get("localAS") or raw.get("local_as") or raw.get("as") or ipv4.get("localAS") or ipv4.get("as")
    if value is None:
        value = ROUTER_ASN.get(router_name)
    return int(value) if value is not None else None


def _intish(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _boolish(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, dict):
        return any(_boolish(item) for item in value.values())
    if isinstance(value, str):
        return value.lower() in {"true", "yes", "1", "best"}
    return bool(value)


def _session_id(local: str, remote: str) -> str:
    return "-".join(sorted([local, remote]))


def _as_path(value: Any) -> list[int]:
    if isinstance(value, dict):
        if isinstance(value.get("segments"), list):
            return [int(v) for v in value["segments"]]
        value = value.get("string", "")
    if isinstance(value, list):
        return [int(v) for v in value]
    if isinstance(value, str):
        return [int(part) for part in value.split() if part.isdigit()]
    return []


def _next_hop_value(entry: dict[str, Any]) -> Any:
    for key in ("nexthop", "nextHop", "next_hop_device", "nextHopDevice"):
        if entry.get(key):
            return entry[key]

    nexthops = entry.get("nexthops") or entry.get("nextHops") or []
    if isinstance(nexthops, dict):
        nexthops = [nexthops]
    used = [next_hop for next_hop in nexthops if next_hop.get("used")]
    candidates = used or nexthops
    if not candidates:
        return None
    first = candidates[0]
    return first.get("ip") or first.get("address") or first.get("hostname")


def _normalize_next_hop(value: Any) -> str | None:
    if isinstance(value, dict):
        value = value.get("ip") or value.get("address") or value.get("hostname")
    if value in (None, "", "0.0.0.0"):
        return None
    return device_for_peer_ip(str(value)) or str(value)


def _route_prefix(route_key: str, entry: dict[str, Any]) -> str:
    if entry.get("network"):
        return str(entry["network"])
    if entry.get("prefix") and entry.get("prefixLen") is not None:
        return f"{entry['prefix']}/{entry['prefixLen']}"
    return str(entry.get("prefix") or route_key)


def _local_pref_value(entry: dict[str, Any]) -> int | None:
    return _intish(
        entry.get("localPref")
        or entry.get("local_pref")
        or entry.get("locPrf")
        or entry.get("localPreference")
    )


def _med_value(entry: dict[str, Any]) -> int | None:
    med = entry.get("med") or entry.get("MED")
    if med is not None:
        return _intish(med)
    return _intish(entry.get("metric"))


def _normalize_communities(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, dict):
        if isinstance(value.get("string"), str):
            value = value["string"]
        elif isinstance(value.get("list"), list):
            value = value["list"]
        else:
            merged: list[str] = []
            for item in value.values():
                merged.extend(_normalize_communities(item))
            return merged
    if isinstance(value, list):
        result: list[str] = []
        for item in value:
            result.extend(_normalize_communities(item))
        return list(dict.fromkeys(result))
    if isinstance(value, str):
        normalized = value.replace(",", " ")
        return [part for part in normalized.split() if part]
    return [str(value)]


def _origin_score(entry: dict[str, Any]) -> int:
    value = str(entry.get("origin") or entry.get("originCode") or entry.get("origin_code") or "").lower()
    mapping = {"igp": 0, "egp": 1, "incomplete": 2}
    return mapping.get(value, 99)


def _candidate_strength_key(route: dict[str, Any]) -> tuple[Any, ...]:
    local_pref = route.get("local_pref")
    med = route.get("med")
    return (
        -(local_pref if local_pref is not None else -1),
        len(route.get("as_path", [])) or 0,
        route.get("_origin_score", 99),
        med if med is not None else 1_000_000,
        route.get("next_hop_device") or "",
        route.get("device") or "",
    )


def _bestpath_reason(best_route: dict[str, Any], competitor: dict[str, Any] | None) -> list[str]:
    if competitor is None:
        return ["only_path"]
    if _local_pref_value(best_route) is not None or _local_pref_value(competitor) is not None:
        best_local_pref = best_route.get("local_pref")
        competitor_local_pref = competitor.get("local_pref")
        if best_local_pref is not None and competitor_local_pref is not None and best_local_pref > competitor_local_pref:
            return ["higher_local_pref"]
    if len(best_route.get("as_path", [])) < len(competitor.get("as_path", [])):
        return ["shorter_as_path"]
    if best_route.get("_origin_score", 99) < competitor.get("_origin_score", 99):
        return ["lower_origin_code"]
    best_med = best_route.get("med")
    competitor_med = competitor.get("med")
    if best_med is not None and competitor_med is not None and best_med < competitor_med:
        return ["lower_med"]
    return ["unknown"]


def _annotate_route_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not candidates:
        return candidates

    best_candidates = [route for route in candidates if route.get("best")]
    if best_candidates:
        best_route = sorted(best_candidates, key=_candidate_strength_key)[0]
    else:
        best_route = sorted(candidates, key=_candidate_strength_key)[0]
        best_route["best"] = True

    ranked = sorted(
        candidates,
        key=lambda route: (0 if route is best_route else 1, _candidate_strength_key(route)),
    )
    competitors = sorted(
        [route for route in candidates if route is not best_route],
        key=_candidate_strength_key,
    )
    reason = _bestpath_reason(best_route, competitors[0] if competitors else None)

    for index, route in enumerate(ranked, start=1):
        route["candidate_rank"] = index
        route["bestpath_reason"] = list(reason) if route is best_route else (list(reason) if reason != ["only_path"] else ["unknown"])

    for route in candidates:
        route.pop("_origin_score", None)
    return candidates


def parse_bgp_summary_data(
    router_name: str,
    raw: dict[str, Any],
    *,
    observed_at: str | None = None,
    stale_at: str | None = None,
    freshness: str = "fresh",
) -> list[dict[str, Any]]:
    local_as = _local_as(router_name, raw)
    sessions: list[dict[str, Any]] = []
    for peer_addr, peer in _pick_peer_container(raw).items():
        remote_device = (
            peer.get("remoteDevice")
            or peer.get("hostname")
            or peer.get("remote_peer")
            or device_for_peer_ip(str(peer_addr))
            or str(peer_addr)
        )
        remote_as = peer.get("remoteAs") or peer.get("remote_as") or peer.get("as")
        state = peer.get("state") or peer.get("bgpState") or peer.get("peerState") or "Unknown"
        sessions.append(
            {
                "id": _session_id(router_name, remote_device),
                "router": router_name,
                "local_device": router_name,
                "remote_device": remote_device,
                "local_as": local_as,
                "remote_as": _intish(remote_as),
                "state": state,
                "uptime": peer.get("uptime") or peer.get("peerUptime") or "unknown",
                "pfx_rcd": _intish(peer.get("pfxRcd") or peer.get("pfx_rcd") or peer.get("acceptedPrefixCounter")) or 0,
                "observed_at": observed_at,
                "stale_at": stale_at,
                "freshness": freshness,
            }
        )
    return sessions


def parse_bgp_summary(
    router_name: str,
    path: str | Path,
    *,
    observed_at: str | None = None,
    stale_at: str | None = None,
    freshness: str = "fresh",
) -> list[dict[str, Any]]:
    return parse_bgp_summary_data(
        router_name,
        load_json(path),
        observed_at=observed_at,
        stale_at=stale_at,
        freshness=freshness,
    )


def parse_bgp_routes_data(
    router_name: str,
    raw: dict[str, Any],
    *,
    observed_at: str | None = None,
    stale_at: str | None = None,
    freshness: str = "fresh",
) -> list[dict[str, Any]]:
    routes: list[dict[str, Any]] = []
    for prefix, entries in _pick_routes(raw).items():
        if isinstance(entries, dict) and isinstance(entries.get("paths"), list):
            entries = entries["paths"]
        if isinstance(entries, dict):
            entries = [entries]

        candidates: list[dict[str, Any]] = []
        for entry in entries or []:
            next_hop = _normalize_next_hop(_next_hop_value(entry))
            candidate = {
                "device": router_name,
                "prefix": _route_prefix(prefix, entry),
                "best": _boolish(entry.get("bestpath") or entry.get("best"), default=False),
                "next_hop_device": next_hop,
                "as_path": _as_path(entry.get("aspath") or entry.get("as_path") or entry.get("path")),
                "path_devices": list(entry.get("path_devices") or []),
                "valid": _boolish(entry.get("valid"), default=True),
                "metric": _intish(entry.get("metric")),
                "local_pref": _local_pref_value(entry),
                "med": _med_value(entry),
                "communities": _normalize_communities(entry.get("community") or entry.get("communities")),
                "candidate_rank": None,
                "bestpath_reason": [],
                "observed_at": observed_at,
                "stale_at": stale_at,
                "freshness": freshness,
                "_origin_score": _origin_score(entry),
            }
            candidates.append(candidate)

        routes.extend(_annotate_route_candidates(candidates))
    return routes


def parse_bgp_routes(
    router_name: str,
    path: str | Path,
    *,
    observed_at: str | None = None,
    stale_at: str | None = None,
    freshness: str = "fresh",
) -> list[dict[str, Any]]:
    return parse_bgp_routes_data(
        router_name,
        load_json(path),
        observed_at=observed_at,
        stale_at=stale_at,
        freshness=freshness,
    )


def enrich_route_paths(routes: list[dict[str, Any]], links: list[dict[str, Any]]) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for route in routes:
        item = dict(route)
        origin = origin_device_for_route(item["prefix"], item.get("as_path", []))
        if origin:
            item["origin_device"] = origin
        if item.get("path_devices"):
            enriched.append(item)
            continue

        if origin == item["device"]:
            item["path_devices"] = [item["device"]]
        elif origin and item.get("next_hop_device"):
            tail = shortest_device_path(item["next_hop_device"], origin, links)
            item["path_devices"] = [item["device"]] + tail if tail else []
        else:
            item["path_devices"] = []
        enriched.append(item)
    return enriched


def build_snapshot_from_samples(sample_dir: str | Path, snapshot_id: str) -> dict[str, Any]:
    parts = _sample_snapshot_parts(sample_dir, snapshot_id)
    return _make_wire_snapshot_from_parts(**parts)


def build_network_snapshot_from_samples(sample_dir: str | Path, snapshot_id: str) -> NetworkSnapshot:
    parts = _sample_snapshot_parts(sample_dir, snapshot_id)
    return _make_snapshot_from_parts(**parts)


def build_snapshot_from_live_data(
    summary_by_router: dict[str, dict[str, Any]],
    routes_by_router: dict[str, dict[str, Any]],
    interface_states: dict[str, dict[str, str]],
    snapshot_id: str,
    ts: str | None = None,
    *,
    collection_status: list[dict[str, Any]] | None = None,
    collection_started_at: str | None = None,
    collection_finished_at: str | None = None,
    links: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    parts = _live_snapshot_parts(
        summary_by_router,
        routes_by_router,
        interface_states,
        snapshot_id,
        ts,
        collection_status=collection_status,
        collection_started_at=collection_started_at,
        collection_finished_at=collection_finished_at,
        links=links,
    )
    return _make_wire_snapshot_from_parts(**parts)


def build_network_snapshot_from_live_data(
    summary_by_router: dict[str, dict[str, Any]],
    routes_by_router: dict[str, dict[str, Any]],
    interface_states: dict[str, dict[str, str]],
    snapshot_id: str,
    ts: str | None = None,
    *,
    collection_status: list[dict[str, Any]] | None = None,
    collection_started_at: str | None = None,
    collection_finished_at: str | None = None,
    links: list[dict[str, Any]] | None = None,
) -> NetworkSnapshot:
    parts = _live_snapshot_parts(
        summary_by_router,
        routes_by_router,
        interface_states,
        snapshot_id,
        ts,
        collection_status=collection_status,
        collection_started_at=collection_started_at,
        collection_finished_at=collection_finished_at,
        links=links,
    )
    return _make_snapshot_from_parts(**parts)


def build_snapshot_from_parsed_components(
    *,
    source: str,
    snapshot_id: str,
    router_devices: list[dict[str, Any]],
    links: list[dict[str, Any]],
    sessions: list[dict[str, Any]],
    routes: list[dict[str, Any]],
    events: list[dict[str, Any]] | None = None,
    ts: str | None = None,
    collection_status: list[dict[str, Any]] | None = None,
    collection_started_at: str | None = None,
    collection_finished_at: str | None = None,
) -> dict[str, Any]:
    parts = {
        "source": source,
        "ts": ts or collection_finished_at or _now_utc(),
        "collection_started_at": collection_started_at or ts or collection_finished_at or _now_utc(),
        "collection_finished_at": collection_finished_at or ts or _now_utc(),
        "router_devices": router_devices,
        "links": links,
        "sessions": sessions,
        "routes": routes,
        "events": events or [],
        "snapshot_id": snapshot_id,
        "collection_status": collection_status or _default_collection_status(router_devices, ts or collection_finished_at or _now_utc()),
    }
    return _make_wire_snapshot_from_parts(**parts)


def _default_collection_status(router_devices: list[dict[str, Any]], ts: str) -> list[dict[str, Any]]:
    return [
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
        for device in router_devices
    ]


def _sample_snapshot_parts(sample_dir: str | Path, snapshot_id: str) -> dict[str, Any]:
    sample_path = Path(sample_dir)
    ts = "2026-06-19T00:00:00Z" if snapshot_id == "before" else "2026-06-19T00:05:00Z"
    sessions: list[dict[str, Any]] = []
    routes: list[dict[str, Any]] = []
    for router in router_names():
        summary_path = sample_path / f"{router}_bgp_summary.json"
        route_path = sample_path / f"{router}_bgp_ipv4_unicast.json"
        if summary_path.exists():
            sessions.extend(parse_bgp_summary(router, summary_path, observed_at=ts, freshness="fresh"))
        if route_path.exists():
            routes.extend(parse_bgp_routes(router, route_path, observed_at=ts, freshness="fresh"))

    status_by_id = {}
    events: list[dict[str, Any]] = []
    if snapshot_id == "after":
        status_by_id["r2-r4"] = "down"
        events.append({"type": "link_down", "target": "r2-r4", "before": "up", "after": "down"})

    links = links_with_status(
        status_by_id=status_by_id,
        source="sample",
        observed_at_by_id={link["id"]: ts for link in links_with_status()},
        stale_at_by_id={},
        freshness_by_id={link["id"]: "fresh" for link in links_with_status()},
    )
    return {
        "source": "sample",
        "ts": ts,
        "collection_started_at": ts,
        "collection_finished_at": ts,
        "router_devices": devices(),
        "links": links,
        "sessions": sessions,
        "routes": routes,
        "events": events,
        "snapshot_id": snapshot_id,
        "collection_status": _default_collection_status(devices(), ts),
    }


def _live_snapshot_parts(
    summary_by_router: dict[str, dict[str, Any]],
    routes_by_router: dict[str, dict[str, Any]],
    interface_states: dict[str, dict[str, str]],
    snapshot_id: str,
    ts: str | None = None,
    *,
    collection_status: list[dict[str, Any]] | None = None,
    collection_started_at: str | None = None,
    collection_finished_at: str | None = None,
    links: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    ts_value = ts or collection_finished_at or _now_utc()
    sessions: list[dict[str, Any]] = []
    routes: list[dict[str, Any]] = []
    for router in router_names():
        sessions.extend(parse_bgp_summary_data(router, summary_by_router.get(router, {}), observed_at=ts_value, freshness="fresh"))
        routes.extend(parse_bgp_routes_data(router, routes_by_router.get(router, {}), observed_at=ts_value, freshness="fresh"))

    if links is None:
        status_map = link_statuses_from_interfaces(interface_states)
        links = links_with_status(
            status_map,
            source="live",
            observed_at_by_id={link["id"]: ts_value for link in links_with_status()},
            stale_at_by_id={},
            freshness_by_id={
                link["id"]: ("fresh" if status_map.get(link["id"]) in {"up", "down"} else "unknown")
                for link in links_with_status()
            },
        )

    return {
        "source": "live",
        "ts": ts_value,
        "collection_started_at": collection_started_at or ts_value,
        "collection_finished_at": collection_finished_at or ts_value,
        "router_devices": devices(),
        "links": links,
        "sessions": sessions,
        "routes": routes,
        "events": [],
        "snapshot_id": snapshot_id,
        "collection_status": collection_status or _default_collection_status(devices(), ts_value),
    }


def _make_wire_snapshot_from_parts(
    source: str,
    ts: str,
    collection_started_at: str,
    collection_finished_at: str,
    router_devices: list[dict[str, Any]],
    links: list[dict[str, Any]],
    sessions: list[dict[str, Any]],
    routes: list[dict[str, Any]],
    events: list[dict[str, Any]],
    snapshot_id: str = "",
    collection_status: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    enriched_routes = enrich_route_paths(routes, links)
    return {
        "schema_version": SCHEMA_VERSION,
        "snapshot_id": snapshot_id or source,
        "source": source,
        "ts": ts,
        "collection_started_at": collection_started_at,
        "collection_finished_at": collection_finished_at,
        "devices": [
            {
                "id": device["id"],
                "hostname": device.get("hostname", device["id"]),
                "asn": device["asn"],
                "router_id": device.get("router_id"),
                "role": device.get("role"),
                **({"region": device["region"]} if "region" in device else {}),
            }
            for device in router_devices
        ],
        "links": links,
        "bgp_sessions": sessions,
        "routes": enriched_routes,
        "events": events,
        "collection_status": list(collection_status or []),
    }


def _make_snapshot_from_parts(
    source: str,
    ts: str,
    collection_started_at: str,
    collection_finished_at: str,
    router_devices: list[dict[str, Any]],
    links: list[dict[str, Any]],
    sessions: list[dict[str, Any]],
    routes: list[dict[str, Any]],
    events: list[dict[str, Any]],
    snapshot_id: str = "",
    collection_status: list[dict[str, Any]] | None = None,
) -> NetworkSnapshot:
    enriched_routes = enrich_route_paths(routes, links)
    routers: dict[str, dict[str, Any]] = {
        device["id"]: {
            "asn": device["asn"],
            "router_id": device.get("router_id"),
            "role": device.get("role"),
            **({"region": device["region"]} if "region" in device else {}),
        }
        for device in router_devices
    }

    bgp_neighbors: list[BgpNeighbor] = [
        BgpNeighbor(
            local=session.get("local_device", ""),
            peer=session.get("remote_device", ""),
            peer_asn=int(session.get("remote_as", 0) or 0),
            state=str(session.get("state", "Unknown")),
            observed_at=session.get("observed_at"),
            stale_at=session.get("stale_at"),
            freshness=str(session.get("freshness", "unknown")),
        )
        for session in sessions
    ]

    bgp_routes: list[BgpRoute] = [
        BgpRoute(
            router=route.get("device", ""),
            prefix=route.get("prefix", ""),
            next_hop=route.get("next_hop_device", "") or "",
            as_path=list(route.get("as_path", [])),
            selected=bool(route.get("best", False)),
            valid=bool(route.get("valid", True)),
            metric=_intish(route.get("metric")),
            local_pref=_intish(route.get("local_pref")),
            med=_intish(route.get("med")),
            communities=list(route.get("communities", [])),
            candidate_rank=_intish(route.get("candidate_rank")),
            bestpath_reason=list(route.get("bestpath_reason", [])),
            path_devices=list(route.get("path_devices", [])),
            origin_device=route.get("origin_device"),
            observed_at=route.get("observed_at"),
            stale_at=route.get("stale_at"),
            freshness=str(route.get("freshness", "unknown")),
        )
        for route in enriched_routes
    ]

    snapshot = make_snapshot(
        source=source,
        routers=routers,
        links=links,
        bgp_neighbors=bgp_neighbors,
        bgp_routes=bgp_routes,
        collection_status=[
            CollectionStatus(
                device=status.get("device", ""),
                success=bool(status.get("success", False)),
                error=status.get("error"),
                attempted_at=status.get("attempted_at"),
                last_successful_at=status.get("last_successful_at"),
                stale_at=status.get("stale_at"),
                reused_data=bool(status.get("reused_data", False)),
                reused_sections=list(status.get("reused_sections", [])),
            )
            for status in (collection_status or [])
        ],
        events=events,
        ts=ts,
        collection_started_at=collection_started_at,
        collection_finished_at=collection_finished_at,
    )
    validate_snapshot(snapshot)
    return snapshot


def to_legacy_dict(snapshot: NetworkSnapshot) -> dict[str, Any]:
    """Convert a dataclass snapshot into the v2 wire shape."""

    return {
        "schema_version": snapshot.schema_version,
        "snapshot_id": snapshot.source,
        "source": snapshot.source,
        "ts": snapshot.generated_at,
        "collection_started_at": snapshot.collection_started_at,
        "collection_finished_at": snapshot.collection_finished_at,
        "devices": [
            {"id": name, "hostname": name, **router}
            for name, router in snapshot.inventory.routers.items()
        ],
        "links": snapshot.inventory.links,
        "bgp_sessions": [
            {
                "id": f"{neighbor.local}-{neighbor.peer}",
                "router": neighbor.local,
                "local_device": neighbor.local,
                "remote_device": neighbor.peer,
                "remote_as": neighbor.peer_asn,
                "state": neighbor.state,
                "observed_at": neighbor.observed_at,
                "stale_at": neighbor.stale_at,
                "freshness": neighbor.freshness,
            }
            for neighbor in snapshot.bgp_neighbors
        ],
        "routes": [
            {
                "device": route.router,
                "prefix": route.prefix,
                "best": route.selected,
                "next_hop_device": route.next_hop,
                "as_path": list(route.as_path),
                "path_devices": list(route.path_devices),
                "valid": route.valid,
                "metric": route.metric,
                "local_pref": route.local_pref,
                "med": route.med,
                "communities": list(route.communities),
                "candidate_rank": route.candidate_rank,
                "bestpath_reason": list(route.bestpath_reason),
                "origin_device": route.origin_device,
                "observed_at": route.observed_at,
                "stale_at": route.stale_at,
                "freshness": route.freshness,
            }
            for route in snapshot.bgp_routes
        ],
        "events": snapshot.events,
        "collection_status": [
            {
                "device": status.device,
                "success": status.success,
                "error": status.error,
                "attempted_at": status.attempted_at,
                "last_successful_at": status.last_successful_at,
                "stale_at": status.stale_at,
                "reused_data": status.reused_data,
                "reused_sections": list(status.reused_sections),
            }
            for status in snapshot.collection_status
        ],
    }
