"""Tests for network snapshot schema."""

from __future__ import annotations

import json

from src.models.snapshot import (
    BgpNeighbor,
    BgpRoute,
    CollectionStatus,
    make_snapshot,
    snapshot_to_dict,
    validate_snapshot,
)


def _sample_routers() -> dict[str, dict[str, object]]:
    return {
        "r1": {"asn": 65001, "router_id": "1.1.1.1", "role": "router"},
        "r2": {"asn": 65002, "router_id": "2.2.2.2", "role": "router"},
    }


def _sample_links() -> list[dict[str, object]]:
    return [
        {
            "id": "r1-r2",
            "a": "r1",
            "z": "r2",
            "a_interface": "eth1",
            "z_interface": "eth1",
            "status": "up",
            "observed_at": "2026-06-19T00:00:00Z",
            "stale_at": None,
            "freshness": "fresh",
        }
    ]


def test_minimal_snapshot() -> None:
    snapshot = make_snapshot(
        source="sample",
        routers=_sample_routers(),
        links=_sample_links(),
    )
    assert snapshot.schema_version == "v2"
    assert snapshot.generated_at
    assert snapshot.collection_started_at
    assert snapshot.collection_finished_at
    assert snapshot.source == "sample"
    assert len(snapshot.inventory.routers) == 2
    assert len(snapshot.inventory.links) == 1


def test_snapshot_with_bgp_data() -> None:
    snapshot = make_snapshot(
        source="live",
        routers=_sample_routers(),
        links=_sample_links(),
        bgp_neighbors=[
            BgpNeighbor(
                local="r1",
                peer="r2",
                peer_asn=65002,
                state="Established",
                observed_at="2026-06-19T00:00:00Z",
                freshness="fresh",
            ),
        ],
        bgp_routes=[
            BgpRoute(
                router="r1",
                prefix="10.0.0.0/24",
                next_hop="r2",
                as_path=[65002],
                selected=True,
                local_pref=200,
                med=50,
                communities=["65001:200"],
                candidate_rank=1,
                bestpath_reason=["only_path"],
                observed_at="2026-06-19T00:00:00Z",
                freshness="fresh",
            ),
        ],
        collection_status=[
            CollectionStatus(device="r1", success=True, attempted_at="2026-06-19T00:00:00Z"),
            CollectionStatus(device="r2", success=True, attempted_at="2026-06-19T00:00:00Z"),
        ],
    )
    assert len(snapshot.bgp_neighbors) == 1
    assert len(snapshot.bgp_routes) == 1
    assert snapshot.bgp_routes[0].local_pref == 200
    assert snapshot.bgp_routes[0].bestpath_reason == ["only_path"]
    assert len(snapshot.collection_status) == 2


def test_validate_missing_router_in_route() -> None:
    snapshot = make_snapshot(
        source="sample",
        routers=_sample_routers(),
        links=_sample_links(),
        bgp_routes=[
            BgpRoute(router="r99", prefix="10.0.0.0/24", next_hop="r1", as_path=[65001], selected=True),
        ],
    )
    try:
        validate_snapshot(snapshot)
        assert False, "expected ValueError"
    except ValueError as e:
        assert "r99" in str(e)


def test_validate_missing_router_in_neighbor() -> None:
    snapshot = make_snapshot(
        source="sample",
        routers=_sample_routers(),
        links=_sample_links(),
        bgp_neighbors=[
            BgpNeighbor(local="r99", peer="r2", peer_asn=65002, state="Established"),
        ],
    )
    try:
        validate_snapshot(snapshot)
        assert False, "expected ValueError"
    except ValueError as e:
        assert "r99" in str(e)


def test_validate_missing_router_in_collection_status() -> None:
    snapshot = make_snapshot(
        source="sample",
        routers=_sample_routers(),
        links=_sample_links(),
        collection_status=[
            CollectionStatus(device="r99", success=False, error="timeout"),
        ],
    )
    try:
        validate_snapshot(snapshot)
        assert False, "expected ValueError"
    except ValueError as e:
        assert "r99" in str(e)


def test_json_roundtrip() -> None:
    snapshot = make_snapshot(
        source="sample",
        routers=_sample_routers(),
        links=_sample_links(),
        bgp_neighbors=[
            BgpNeighbor(local="r1", peer="r2", peer_asn=65002, state="Established", freshness="fresh"),
        ],
        bgp_routes=[
            BgpRoute(
                router="r1",
                prefix="10.0.0.0/24",
                next_hop="r2",
                as_path=[65002],
                selected=True,
                local_pref=200,
                med=50,
                communities=["65001:200"],
                candidate_rank=1,
                bestpath_reason=["only_path"],
                freshness="fresh",
            ),
        ],
        collection_status=[
            CollectionStatus(
                device="r1",
                success=True,
                attempted_at="2026-06-19T00:00:00Z",
                last_successful_at="2026-06-19T00:00:00Z",
            ),
        ],
    )
    restored = json.loads(json.dumps(snapshot_to_dict(snapshot)))

    assert restored["schema_version"] == "v2"
    assert restored["source"] == "sample"
    assert restored["generated_at"] == snapshot.generated_at
    assert restored["collection_started_at"] == snapshot.collection_started_at
    assert len(restored["inventory"]["routers"]) == 2
    assert len(restored["inventory"]["links"]) == 1
    assert len(restored["bgp_neighbors"]) == 1
    assert len(restored["bgp_routes"]) == 1
    assert len(restored["collection_status"]) == 1
    assert restored["bgp_routes"][0]["prefix"] == "10.0.0.0/24"
    assert restored["bgp_routes"][0]["local_pref"] == 200
    assert restored["bgp_routes"][0]["bestpath_reason"] == ["only_path"]
    assert restored["bgp_neighbors"][0]["state"] == "Established"
