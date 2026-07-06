"""Tests for YAML-based inventory loader."""

from __future__ import annotations

from pathlib import Path

from src.inventory.yaml_inventory import Inventory, LinkInfo, RouterInfo, load_inventory


CONFIG_PATH = Path(__file__).resolve().parent.parent / "configs" / "lab_topology.yaml"


def test_loads_routers() -> None:
    inv = load_inventory(CONFIG_PATH)
    assert "r1" in inv.routers
    assert "r2" in inv.routers
    assert "r3" in inv.routers
    assert "r4" in inv.routers
    assert len(inv.routers) == 4


def test_loads_links() -> None:
    inv = load_inventory(CONFIG_PATH)
    assert len(inv.links) == 4
    link_ids = {link.id for link in inv.links}
    assert "r1-r2" in link_ids
    assert "r2-r4" in link_ids
    assert "r1-r3" in link_ids
    assert "r3-r4" in link_ids


def test_asn_is_int() -> None:
    inv = load_inventory(CONFIG_PATH)
    for router in inv.routers.values():
        assert isinstance(router.asn, int)
        assert router.asn > 0


def test_router_id_exists() -> None:
    inv = load_inventory(CONFIG_PATH)
    for router in inv.routers.values():
        assert router.router_id
        assert "." in router.router_id


def test_link_source_target_in_routers() -> None:
    inv = load_inventory(CONFIG_PATH)
    router_names = set(inv.routers)
    for link in inv.links:
        assert link.source in router_names, f"link {link.id} source {link.source} not in routers"
        assert link.target in router_names, f"link {link.id} target {link.target} not in routers"


def test_prefix_origins_loaded() -> None:
    inv = load_inventory(CONFIG_PATH)
    assert "10.4.0.0/24" in inv.prefix_origins
    assert inv.prefix_origins["10.4.0.0/24"] == "r4"


def test_inventory_types() -> None:
    inv = load_inventory(CONFIG_PATH)
    assert isinstance(inv, Inventory)
    for link in inv.links:
        assert isinstance(link, LinkInfo)
    for router in inv.routers.values():
        assert isinstance(router, RouterInfo)