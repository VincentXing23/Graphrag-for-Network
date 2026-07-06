from __future__ import annotations

from src.models.snapshot import BgpRoute, make_snapshot, snapshot_to_dict
from src.snapshot_utils import normalize_snapshot


def test_normalize_snapshot_reads_v1_legacy_shape() -> None:
    snapshot = {
        "snapshot_id": "before",
        "ts": "2026-06-19T00:00:00Z",
        "source": "sample",
        "devices": [{"id": "r1", "hostname": "r1"}, {"id": "r2", "hostname": "r2"}],
        "links": [{"id": "r1-r2", "a": "r1", "z": "r2", "status": "up"}],
        "bgp_sessions": [],
        "routes": [{"device": "r1", "prefix": "10.0.0.0/24", "best": True, "next_hop_device": "r2"}],
        "events": [],
    }
    normalized = normalize_snapshot(snapshot)
    assert normalized["snapshot_id"] == "sample:before"
    assert normalized["routes"][0]["freshness"] == "fresh"
    assert normalized["collection_status"] == []


def test_normalize_snapshot_reads_v2_wire_shape() -> None:
    snapshot = {
        "schema_version": "v2",
        "snapshot_id": "after",
        "source": "live",
        "ts": "2026-06-19T00:05:00Z",
        "collection_started_at": "2026-06-19T00:04:59Z",
        "collection_finished_at": "2026-06-19T00:05:00Z",
        "devices": [{"id": "r1", "hostname": "r1"}],
        "links": [{"id": "r1-r2", "a": "r1", "z": "r2", "status": "unknown", "freshness": "unknown"}],
        "bgp_sessions": [],
        "routes": [{"device": "r1", "prefix": "10.0.0.0/24", "best": True, "next_hop_device": "r2", "freshness": "stale"}],
        "events": [],
        "collection_status": [{"device": "r1", "success": False, "reused_data": True, "reused_sections": ["routes"]}],
    }
    normalized = normalize_snapshot(snapshot)
    assert normalized["schema_version"] == "v2"
    assert normalized["collection_status"][0]["reused_sections"] == ["routes"]
    assert normalized["routes"][0]["freshness"] == "stale"


def test_normalize_snapshot_reads_dataclass_shape() -> None:
    snapshot = make_snapshot(
        source="sample",
        routers={"r1": {"asn": 65001, "router_id": "1.1.1.1", "role": "router"}},
        links=[{"id": "r1-r2", "a": "r1", "z": "r2", "status": "up"}],
        bgp_routes=[BgpRoute(router="r1", prefix="10.0.0.0/24", next_hop="r2", selected=True, freshness="fresh")],
    )
    normalized = normalize_snapshot(snapshot_to_dict(snapshot))
    assert normalized["snapshot_id"] == "sample:sample"
    assert normalized["routes"][0]["best"] is True
    assert normalized["routes"][0]["freshness"] == "fresh"
