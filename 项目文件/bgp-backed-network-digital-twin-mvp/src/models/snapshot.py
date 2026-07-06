"""Network snapshot schema models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


SCHEMA_VERSION = "v2"


@dataclass
class BgpNeighbor:
    local: str
    peer: str
    peer_asn: int
    state: str
    observed_at: str | None = None
    stale_at: str | None = None
    freshness: str = "unknown"


@dataclass
class BgpRoute:
    router: str
    prefix: str
    next_hop: str
    as_path: list[int] = field(default_factory=list)
    selected: bool = False
    valid: bool = True
    metric: int | None = None
    local_pref: int | None = None
    med: int | None = None
    communities: list[str] = field(default_factory=list)
    candidate_rank: int | None = None
    bestpath_reason: list[str] = field(default_factory=list)
    path_devices: list[str] = field(default_factory=list)
    origin_device: str | None = None
    observed_at: str | None = None
    stale_at: str | None = None
    freshness: str = "unknown"


@dataclass
class CollectionStatus:
    device: str
    success: bool
    error: str | None = None
    attempted_at: str | None = None
    last_successful_at: str | None = None
    stale_at: str | None = None
    reused_data: bool = False
    reused_sections: list[str] = field(default_factory=list)


@dataclass
class InventoryInfo:
    routers: dict[str, dict[str, Any]] = field(default_factory=dict)
    links: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class NetworkSnapshot:
    schema_version: str
    generated_at: str
    source: str
    collection_started_at: str | None = None
    collection_finished_at: str | None = None
    inventory: InventoryInfo = field(default_factory=InventoryInfo)
    bgp_neighbors: list[BgpNeighbor] = field(default_factory=list)
    bgp_routes: list[BgpRoute] = field(default_factory=list)
    collection_status: list[CollectionStatus] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)


def _now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def make_snapshot(
    source: str,
    routers: dict[str, dict[str, Any]],
    links: list[dict[str, Any]],
    bgp_neighbors: list[BgpNeighbor] | None = None,
    bgp_routes: list[BgpRoute] | None = None,
    collection_status: list[CollectionStatus] | None = None,
    events: list[dict[str, Any]] | None = None,
    ts: str | None = None,
    collection_started_at: str | None = None,
    collection_finished_at: str | None = None,
) -> NetworkSnapshot:
    generated_at = ts or collection_finished_at or _now_utc()
    return NetworkSnapshot(
        schema_version=SCHEMA_VERSION,
        generated_at=generated_at,
        source=source,
        collection_started_at=collection_started_at or generated_at,
        collection_finished_at=collection_finished_at or generated_at,
        inventory=InventoryInfo(routers=routers, links=links),
        bgp_neighbors=bgp_neighbors or [],
        bgp_routes=bgp_routes or [],
        collection_status=collection_status or [],
        events=events or [],
    )


def snapshot_to_dict(snapshot: NetworkSnapshot) -> dict[str, Any]:
    return asdict(snapshot)


def validate_snapshot(snapshot: NetworkSnapshot) -> None:
    if not snapshot.schema_version:
        raise ValueError("schema_version is required")
    if not snapshot.generated_at:
        raise ValueError("generated_at is required")

    router_names = set(snapshot.inventory.routers)

    for neighbor in snapshot.bgp_neighbors:
        if neighbor.local not in router_names:
            raise ValueError(f"bgp_neighbor local '{neighbor.local}' not in inventory routers")

    for route in snapshot.bgp_routes:
        if route.router not in router_names:
            raise ValueError(f"bgp_route router '{route.router}' not in inventory routers")

    for status in snapshot.collection_status:
        if status.device not in router_names:
            raise ValueError(f"collection_status device '{status.device}' not in inventory routers")
