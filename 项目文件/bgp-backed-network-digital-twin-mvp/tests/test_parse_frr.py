from pathlib import Path

from src.diff_snapshots import diff_links
from src.parse_frr import (
    build_snapshot_from_live_data,
    parse_bgp_routes,
    parse_bgp_routes_data,
    parse_bgp_summary,
    parse_bgp_summary_data,
)


def test_parse_bgp_summary_reads_peers():
    sessions = parse_bgp_summary("r1", Path("samples/frr_before/r1_bgp_summary.json"))
    assert {s["remote_device"] for s in sessions} == {"r2", "r3"}
    assert all(s["state"] == "Established" for s in sessions)
    assert all(s["freshness"] == "fresh" for s in sessions)


def test_parse_bgp_routes_reads_best_prefix_and_candidates():
    routes = parse_bgp_routes("r1", Path("samples/frr_before/r1_bgp_ipv4_unicast.json"))
    best = [route for route in routes if route["best"]]
    backup = [route for route in routes if not route["best"]]

    assert len(routes) == 2
    assert best[0]["prefix"] == "10.4.0.0/24"
    assert best[0]["path_devices"] == ["r1", "r2", "r4"]
    assert best[0]["local_pref"] == 200
    assert best[0]["candidate_rank"] == 1
    assert best[0]["bestpath_reason"] == ["higher_local_pref"]
    assert backup[0]["candidate_rank"] == 2


def test_parse_bgp_summary_maps_peer_ip_to_device():
    raw = {
        "localAS": 65001,
        "ipv4Unicast": {
            "peers": {
                "10.0.12.2": {"remoteAs": 65002, "state": "Established", "pfxRcd": 1},
                "10.0.13.3": {"remoteAs": 65003, "state": "Established", "pfxRcd": 1},
            }
        },
    }
    sessions = parse_bgp_summary_data("r1", raw)
    assert {session["remote_device"] for session in sessions} == {"r2", "r3"}


def test_parse_bgp_routes_reads_live_nexthop_ip_and_bgp_attributes():
    raw = {
        "routes": {
            "10.4.0.0/24": [
                {
                    "bestpath": True,
                    "valid": True,
                    "nexthops": [{"ip": "10.0.12.2", "used": True}],
                    "path": "65002 65004",
                    "localPref": 200,
                    "med": 50,
                    "communities": {"string": "65001:200 no-export"},
                },
                {
                    "bestpath": False,
                    "valid": True,
                    "nexthops": [{"ip": "10.0.13.3", "used": True}],
                    "path": "65003 65004",
                    "localPref": 100,
                    "med": 100,
                    "communities": ["65001:100"],
                },
            ]
        }
    }
    routes = parse_bgp_routes_data("r1", raw)
    assert routes[0]["next_hop_device"] == "r2"
    assert routes[0]["as_path"] == [65002, 65004]
    assert routes[0]["communities"] == ["65001:200", "no-export"]
    assert routes[0]["bestpath_reason"] == ["higher_local_pref"]
    assert routes[1]["candidate_rank"] == 2


def test_build_live_snapshot_enriches_before_path():
    snapshot = build_snapshot_from_live_data(
        _live_summaries(),
        {"r1": _r1_route("10.0.12.2", "65002 65004", local_pref=200)},
        _interface_states(),
        "before",
        ts="2026-06-19T00:00:00Z",
    )
    route = next(route for route in snapshot["routes"] if route["device"] == "r1" and route["best"])
    assert snapshot["schema_version"] == "v2"
    assert route["path_devices"] == ["r1", "r2", "r4"]
    assert route["next_hop_device"] == "r2"
    assert route["freshness"] == "fresh"
    assert snapshot["collection_status"][0]["attempted_at"] == "2026-06-19T00:00:00Z"


def test_build_live_snapshot_detects_down_link_and_after_path():
    before = build_snapshot_from_live_data(
        _live_summaries(),
        {"r1": _r1_route("10.0.12.2", "65002 65004", local_pref=200)},
        _interface_states(),
        "before",
        ts="2026-06-19T00:00:00Z",
    )
    after_states = _interface_states()
    after_states["r2"]["eth2"] = "down"
    after = build_snapshot_from_live_data(
        _live_summaries(),
        {"r1": _r1_route("10.0.13.3", "65003 65004", local_pref=100)},
        after_states,
        "after",
        ts="2026-06-19T00:05:00Z",
    )
    assert {change["id"]: (change["before"], change["after"]) for change in diff_links(before, after)}["r2-r4"] == (
        "up",
        "down",
    )
    assert next(route for route in after["routes"] if route["best"])["path_devices"] == ["r1", "r3", "r4"]


def _live_summaries():
    return {
        "r1": {
            "localAS": 65001,
            "ipv4Unicast": {
                "peers": {
                    "10.0.12.2": {"remoteAs": 65002, "state": "Established", "pfxRcd": 1},
                    "10.0.13.3": {"remoteAs": 65003, "state": "Established", "pfxRcd": 1},
                }
            },
        }
    }


def _r1_route(next_hop_ip, as_path, *, local_pref):
    return {
        "routes": {
            "10.4.0.0/24": [
                {
                    "bestpath": True,
                    "valid": True,
                    "nexthops": [{"ip": next_hop_ip, "used": True}],
                    "path": as_path,
                    "localPref": local_pref,
                }
            ]
        }
    }


def _interface_states():
    return {
        "r1": {"eth1": "up", "eth2": "up"},
        "r2": {"eth1": "up", "eth2": "up"},
        "r3": {"eth1": "up", "eth2": "up"},
        "r4": {"eth1": "up", "eth2": "up"},
    }
