from src.explain import load_snapshot
from src.graph_model import build_topology_graph, get_prefix_path


def test_build_topology_graph_only_includes_up_links():
    after = load_snapshot("data/snapshot_after.json")
    graph = build_topology_graph(after)
    assert graph.has_edge("r1", "r2")
    assert not graph.has_edge("r2", "r4")


def test_get_prefix_path_before():
    before = load_snapshot("data/snapshot_before.json")
    result = get_prefix_path(before, "r1", "10.4.0.0/24")
    assert result["path"] == ["r1", "r2", "r4"]
    assert result["next_hop"] == "r2"
    assert result["freshness"] == "fresh"


def test_get_prefix_path_after():
    after = load_snapshot("data/snapshot_after.json")
    result = get_prefix_path(after, "r1", "10.4.0.0/24")
    assert result["path"] == ["r1", "r3", "r4"]
    assert result["next_hop"] == "r3"
    assert result["freshness"] == "fresh"
