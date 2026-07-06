from __future__ import annotations

from collections import Counter
import json
from tempfile import TemporaryDirectory

from src.diff_snapshots import diff_links, diff_routes
from src.generate_scale_graph import DEFAULT_FAILURE_LINK_ID, build_scale_snapshots, write_scale_snapshots
from src.graph_model import get_prefix_path
from src.scale_explain import render_scale_explanation


def test_scale_graph_generates_expected_device_hierarchy():
    before, _ = build_scale_snapshots()
    devices = before["devices"]

    assert len(devices) == 100
    assert {device["region"] for device in devices} == {"region1", "region2", "region3", "region4"}

    for region in sorted({device["region"] for device in devices}):
        counts = Counter(device["role"] for device in devices if device["region"] == region)
        assert counts == {"core": 2, "aggregation": 8, "edge": 15}


def test_scale_graph_uses_existing_snapshot_shape_and_stable_ids():
    before, after = build_scale_snapshots()
    before_again, after_again = build_scale_snapshots()

    for snapshot in (before, after):
        assert {
            "schema_version",
            "snapshot_id",
            "source",
            "ts",
            "collection_started_at",
            "collection_finished_at",
            "devices",
            "links",
            "bgp_sessions",
            "routes",
            "events",
            "collection_status",
        } <= set(snapshot)
        assert len(snapshot["links"]) == 194
        assert len(snapshot["bgp_sessions"]) == 388
        assert len(snapshot["routes"]) == 12000
        assert snapshot["schema_version"] == "v2"

    assert [device["id"] for device in before["devices"]] == [device["id"] for device in before_again["devices"]]
    assert [link["id"] for link in before["links"]] == [link["id"] for link in before_again["links"]]
    assert before["routes"] == before_again["routes"]
    assert after["routes"] == after_again["routes"]


def test_scale_failure_changes_example_path_and_diff_routes():
    before, after = build_scale_snapshots()
    before_path = get_prefix_path(before, "region1-edge01", "10.4.15.0/24")
    after_path = get_prefix_path(after, "region1-edge01", "10.4.15.0/24")

    assert before_path["path"]
    assert after_path["path"]
    assert before_path["path"] != after_path["path"]
    assert after_path["reachable"] is True
    assert DEFAULT_FAILURE_LINK_ID in _path_link_ids(before_path["path"])
    assert DEFAULT_FAILURE_LINK_ID not in _path_link_ids(after_path["path"])

    link_changes = {change["id"]: (change["before"], change["after"]) for change in diff_links(before, after)}
    assert link_changes[DEFAULT_FAILURE_LINK_ID] == ("up", "down")

    route_changes = diff_routes(before, after)
    assert route_changes
    assert any(
        change["device"] == "region1-edge01" and change["prefix"] == "10.4.15.0/24"
        for change in route_changes
    )


def test_scale_explain_and_writer_outputs():
    before, after = build_scale_snapshots()
    explanation = render_scale_explanation(before, after, "region1-edge01", "10.4.15.0/24")

    assert DEFAULT_FAILURE_LINK_ID in explanation
    assert "Impacted prefixes:" in explanation
    assert "Impacted devices:" in explanation
    assert "Top impacted regions:" in explanation
    assert "RAG/evidence retrieval is not used" in explanation

    with TemporaryDirectory() as tmp:
        before_path, after_path = write_scale_snapshots(tmp)
        saved_before = json.loads(before_path.read_text(encoding="utf-8"))
        saved_after = json.loads(after_path.read_text(encoding="utf-8"))
        assert saved_before["snapshot_id"] == "before"
        assert saved_after["events"][0]["target"] == DEFAULT_FAILURE_LINK_ID


def _path_link_ids(path: list[str]) -> set[str]:
    link_ids: set[str] = set()
    for index in range(len(path) - 1):
        a = path[index]
        z = path[index + 1]
        link_ids.add(f"{a}-{z}")
        link_ids.add(f"{z}-{a}")
    return link_ids
