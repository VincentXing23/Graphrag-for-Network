from __future__ import annotations

from pathlib import Path

from src.graph_builder import build_event_chunks, build_graph_payload
from src.snapshot_utils import load_snapshot_file


ROOT = Path(__file__).resolve().parents[1]


def test_build_graph_payload_from_sample_snapshot() -> None:
    snapshot = load_snapshot_file(ROOT / "data" / "snapshot_before.json")
    payload = build_graph_payload(snapshot)

    assert snapshot["snapshot_id"] == "sample:before"
    assert payload["nodes"]["Snapshot"][0]["id"] == "sample:before"
    assert len(payload["nodes"]["Device"]) == 4
    assert len(payload["nodes"]["Link"]) == 4
    assert len(payload["nodes"]["Prefix"]) == 1
    assert len(payload["relationships"]["BEST_PATH_TO"]) == 1
    assert payload["nodes"]["CollectionStatus"]
    route_node = payload["nodes"]["RouteObservation"][0]["properties"]
    assert "local_pref" in route_node
    assert "freshness" in route_node


def test_build_event_chunks_include_route_facts() -> None:
    snapshot = load_snapshot_file(ROOT / "data" / "snapshot_before.json")
    route_chunks = [chunk for chunk in build_event_chunks(snapshot) if chunk["source_type"] == "route"]

    assert route_chunks
    text = route_chunks[0]["text"]
    assert "LOCAL_PREF" in text
    assert "MED" in text
    assert "communities" in text
    assert "freshness" in text
