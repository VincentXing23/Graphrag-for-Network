"""Dependency-free test runner for environments without pytest."""

from __future__ import annotations

from tests.test_diff_snapshots import (
    test_demo_runs,
    test_diff_links_detects_r2_r4_down,
    test_diff_routes_detects_path_change,
)
from tests.test_collect_v2 import (
    test_collect_live_marks_links_unknown_without_baseline,
    test_collect_live_reuses_all_sections_for_failed_router_with_baseline,
    test_collect_live_reuses_route_data_when_router_routes_fail,
)
from tests.test_graph_model import (
    test_build_topology_graph_only_includes_up_links,
    test_get_prefix_path_after,
    test_get_prefix_path_before,
)
from tests.test_inventory_yaml import (
    test_asn_is_int,
    test_inventory_types,
    test_link_source_target_in_routers,
    test_loads_links,
    test_loads_routers,
    test_prefix_origins_loaded,
    test_router_id_exists,
)
from tests.test_parse_frr import (
    test_build_live_snapshot_detects_down_link_and_after_path,
    test_build_live_snapshot_enriches_before_path,
    test_parse_bgp_routes_reads_best_prefix_and_candidates,
    test_parse_bgp_routes_reads_live_nexthop_ip_and_bgp_attributes,
    test_parse_bgp_summary_maps_peer_ip_to_device,
    test_parse_bgp_summary_reads_peers,
)
from tests.test_scale_graph import (
    test_scale_explain_and_writer_outputs,
    test_scale_failure_changes_example_path_and_diff_routes,
    test_scale_graph_generates_expected_device_hierarchy,
    test_scale_graph_uses_existing_snapshot_shape_and_stable_ids,
)
from tests.test_snapshot_schema import (
    test_json_roundtrip,
    test_minimal_snapshot,
    test_snapshot_with_bgp_data,
    test_validate_missing_router_in_collection_status,
    test_validate_missing_router_in_neighbor,
    test_validate_missing_router_in_route,
)
from tests.test_snapshot_utils import (
    test_normalize_snapshot_reads_dataclass_shape,
    test_normalize_snapshot_reads_v1_legacy_shape,
    test_normalize_snapshot_reads_v2_wire_shape,
)

TESTS = [
    test_parse_bgp_summary_reads_peers,
    test_parse_bgp_routes_reads_best_prefix_and_candidates,
    test_parse_bgp_summary_maps_peer_ip_to_device,
    test_parse_bgp_routes_reads_live_nexthop_ip_and_bgp_attributes,
    test_build_live_snapshot_enriches_before_path,
    test_build_live_snapshot_detects_down_link_and_after_path,
    test_collect_live_reuses_route_data_when_router_routes_fail,
    test_collect_live_reuses_all_sections_for_failed_router_with_baseline,
    test_collect_live_marks_links_unknown_without_baseline,
    test_build_topology_graph_only_includes_up_links,
    test_get_prefix_path_before,
    test_get_prefix_path_after,
    test_diff_links_detects_r2_r4_down,
    test_diff_routes_detects_path_change,
    test_demo_runs,
    test_scale_graph_generates_expected_device_hierarchy,
    test_scale_graph_uses_existing_snapshot_shape_and_stable_ids,
    test_scale_failure_changes_example_path_and_diff_routes,
    test_scale_explain_and_writer_outputs,
    test_loads_routers,
    test_loads_links,
    test_asn_is_int,
    test_router_id_exists,
    test_link_source_target_in_routers,
    test_prefix_origins_loaded,
    test_inventory_types,
    test_minimal_snapshot,
    test_snapshot_with_bgp_data,
    test_validate_missing_router_in_route,
    test_validate_missing_router_in_neighbor,
    test_validate_missing_router_in_collection_status,
    test_json_roundtrip,
    test_normalize_snapshot_reads_v1_legacy_shape,
    test_normalize_snapshot_reads_v2_wire_shape,
    test_normalize_snapshot_reads_dataclass_shape,
]


def main() -> int:
    for test in TESTS:
        test()
        print(f"PASS {test.__name__}")
    print(f"{len(TESTS)} tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
