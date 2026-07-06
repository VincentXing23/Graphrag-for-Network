"""One-command local demo for the no-admin MVP."""

from __future__ import annotations

from .diff_snapshots import summarize_changes
from .explain import load_snapshot, render_explanation
from .parse_frr import build_network_snapshot_from_samples
from .models.snapshot import snapshot_to_dict


def main() -> int:
    before = load_snapshot("data/snapshot_before.json")
    after = load_snapshot("data/snapshot_after.json")

    print("=== Snapshot Patch (new schema) ===")
    ns_before = build_network_snapshot_from_samples("samples/frr_before", "before")
    ns_dict = snapshot_to_dict(ns_before)
    print(f"schema_version: {ns_dict['schema_version']}")
    print(f"generated_at: {ns_dict['generated_at']}")
    print(f"source: {ns_dict['source']}")
    print(f"inventory routers: {list(ns_dict['inventory']['routers'].keys())}")
    print(f"inventory links: {len(ns_dict['inventory']['links'])}")
    print(f"bgp_neighbors: {len(ns_dict['bgp_neighbors'])}")
    print(f"bgp_routes: {len(ns_dict['bgp_routes'])}")
    print(f"collection_status: {len(ns_dict['collection_status'])}")

    print("\n=== Snapshot Diff ===")
    summary = summarize_changes(before, after)
    for link in summary["links"]:
        print(f"link {link['id']}: {link['before']} -> {link['after']}")
    for route in summary["routes"]:
        before_path = " -> ".join(route["before_path"])
        after_path = " -> ".join(route["after_path"])
        print(f"{route['device']} to {route['prefix']}: {before_path} changed to {after_path}; reachable={route['reachable']}")
    print("\n=== Explanation ===")
    print(render_explanation(before, after, "r1", "10.4.0.0/24"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())