from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from src.collect import collect_live_from_frr
from src.parse_frr import build_snapshot_from_live_data


ROOT = Path(__file__).resolve().parents[1]


def test_collect_live_reuses_route_data_when_router_routes_fail() -> None:
    baseline = _baseline_snapshot()

    def fake_vtysh(container: str, command: str):
        if container.endswith("-r1") and command == "show bgp ipv4 unicast json":
            return {}, "routes failed"
        if command.endswith("summary json"):
            return {"localAS": 65001, "ipv4Unicast": {"peers": {}}}, None
        return {"routes": {}}, None

    with patch("src.collect._try_docker_vtysh_json", side_effect=fake_vtysh), patch(
        "src.collect._collect_router_interface_states",
        return_value=(_interface_states()["r1"], None),
    ):
        snapshot = collect_live_from_frr(
            "after",
            topology_file=ROOT / "lab" / "containerlab" / "topology.clab.yml",
            previous_snapshot=baseline,
        )

    r1_best = next(route for route in snapshot["routes"] if route["device"] == "r1" and route["best"])
    r1_status = next(item for item in snapshot["collection_status"] if item["device"] == "r1")
    assert r1_best["freshness"] == "stale"
    assert r1_best["stale_at"] == snapshot["ts"]
    assert r1_status["success"] is False
    assert "routes" in r1_status["reused_sections"]


def test_collect_live_reuses_all_sections_for_failed_router_with_baseline() -> None:
    baseline = _baseline_snapshot()

    def fake_vtysh(container: str, command: str):
        if container.endswith("-r2"):
            return {}, "router unavailable"
        if command.endswith("summary json"):
            return {"localAS": 65001, "ipv4Unicast": {"peers": {}}}, None
        return {"routes": {}}, None

    def fake_interfaces(_lab_name: str, router: str):
        if router == "r2":
            return {}, "interfaces unavailable"
        return _interface_states()[router], None

    with patch("src.collect._try_docker_vtysh_json", side_effect=fake_vtysh), patch(
        "src.collect._collect_router_interface_states",
        side_effect=fake_interfaces,
    ):
        snapshot = collect_live_from_frr(
            "after",
            topology_file=ROOT / "lab" / "containerlab" / "topology.clab.yml",
            previous_snapshot=baseline,
        )

    r2_status = next(item for item in snapshot["collection_status"] if item["device"] == "r2")
    reused_links = [link for link in snapshot["links"] if link["id"] in {"r1-r2", "r2-r4"}]
    assert r2_status["reused_data"] is True
    assert set(r2_status["reused_sections"]) == {"summary", "routes", "interfaces"}
    assert all(link["freshness"] == "stale" for link in reused_links)


def test_collect_live_marks_links_unknown_without_baseline() -> None:
    def fake_vtysh(_container: str, command: str):
        if command.endswith("summary json"):
            return {"localAS": 65001, "ipv4Unicast": {"peers": {}}}, None
        return {"routes": {}}, None

    def fake_interfaces(_lab_name: str, router: str):
        if router == "r2":
            return {}, "interfaces unavailable"
        return _interface_states()[router], None

    with patch("src.collect._try_docker_vtysh_json", side_effect=fake_vtysh), patch(
        "src.collect._collect_router_interface_states",
        side_effect=fake_interfaces,
    ), patch("src.collect._load_output_snapshot_candidate", return_value=None), patch(
        "src.collect._load_latest_live_snapshot_candidate",
        return_value=None,
    ):
        snapshot = collect_live_from_frr(
            "after",
            topology_file=ROOT / "lab" / "containerlab" / "topology.clab.yml",
        )

    unknown_links = {link["id"] for link in snapshot["links"] if link["status"] == "unknown"}
    assert {"r1-r2", "r2-r4"} <= unknown_links


def _baseline_snapshot() -> dict[str, object]:
    return build_snapshot_from_live_data(
        _live_summaries(),
        {
            "r1": _r1_route("10.0.12.2", "65002 65004", local_pref=200),
            "r2": _r2_route(),
            "r3": _r3_route(),
            "r4": _r4_route(),
        },
        _interface_states(),
        "before",
        ts="2026-06-19T00:00:00Z",
    )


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
        ,
        "r2": {
            "localAS": 65002,
            "ipv4Unicast": {
                "peers": {
                    "10.0.12.1": {"remoteAs": 65001, "state": "Established", "pfxRcd": 0},
                    "10.0.24.4": {"remoteAs": 65004, "state": "Established", "pfxRcd": 1},
                }
            },
        },
        "r3": {
            "localAS": 65003,
            "ipv4Unicast": {
                "peers": {
                    "10.0.13.1": {"remoteAs": 65001, "state": "Established", "pfxRcd": 0},
                    "10.0.34.4": {"remoteAs": 65004, "state": "Established", "pfxRcd": 1},
                }
            },
        },
        "r4": {
            "localAS": 65004,
            "ipv4Unicast": {
                "peers": {
                    "10.0.24.2": {"remoteAs": 65002, "state": "Established", "pfxRcd": 0},
                    "10.0.34.3": {"remoteAs": 65003, "state": "Established", "pfxRcd": 0},
                }
            },
        },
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


def _r2_route():
    return {
        "routes": {
            "10.4.0.0/24": [
                {
                    "bestpath": True,
                    "valid": True,
                    "nexthops": [{"ip": "10.0.24.4", "used": True}],
                    "path": "65004",
                    "localPref": 100,
                }
            ]
        }
    }


def _r3_route():
    return {
        "routes": {
            "10.4.0.0/24": [
                {
                    "bestpath": True,
                    "valid": True,
                    "nexthops": [{"ip": "10.0.34.4", "used": True}],
                    "path": "65004",
                    "localPref": 100,
                }
            ]
        }
    }


def _r4_route():
    return {
        "routes": {
            "10.4.0.0/24": [
                {
                    "bestpath": True,
                    "valid": True,
                    "nexthop": "0.0.0.0",
                    "path": "",
                    "localPref": 100,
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
