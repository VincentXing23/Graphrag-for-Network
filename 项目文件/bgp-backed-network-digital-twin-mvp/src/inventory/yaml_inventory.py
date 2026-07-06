"""Inventory loader from YAML configuration."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class RouterInfo:
    name: str
    asn: int
    router_id: str
    role: str


@dataclass
class LinkInfo:
    id: str
    source: str
    target: str
    source_interface: str
    target_interface: str
    source_ip: str
    target_ip: str
    metric: int = 1


@dataclass
class Inventory:
    routers: dict[str, RouterInfo] = field(default_factory=dict)
    links: list[LinkInfo] = field(default_factory=list)
    prefix_origins: dict[str, str] = field(default_factory=dict)


def load_inventory(path: str | Path) -> Inventory:
    raw = _load_yaml(path)
    routers = _parse_routers(raw.get("routers", {}))
    links = _parse_links(raw.get("links", []))
    prefix_origins = dict(raw.get("prefix_origins", {}))

    _validate(routers, links)
    return Inventory(routers=routers, links=links, prefix_origins=prefix_origins)


def _load_yaml(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"YAML root must be a mapping, got {type(data).__name__}")
    return data


def _parse_routers(raw: dict[str, Any]) -> dict[str, RouterInfo]:
    routers: dict[str, RouterInfo] = {}
    for name, entry in raw.items():
        routers[name] = RouterInfo(
            name=name,
            asn=int(entry["asn"]),
            router_id=str(entry["router_id"]),
            role=str(entry.get("role", "router")),
        )
    return routers


def _parse_links(raw: list[dict[str, Any]]) -> list[LinkInfo]:
    links: list[LinkInfo] = []
    for entry in raw:
        links.append(
            LinkInfo(
                id=str(entry["id"]),
                source=str(entry["source"]),
                target=str(entry["target"]),
                source_interface=str(entry["source_interface"]),
                target_interface=str(entry["target_interface"]),
                source_ip=str(entry["source_ip"]),
                target_ip=str(entry["target_ip"]),
                metric=int(entry.get("metric", 1)),
            )
        )
    return links


def _validate(routers: dict[str, RouterInfo], links: list[LinkInfo]) -> None:
    for link in links:
        if link.source not in routers:
            raise ValueError(f"link '{link.id}' source '{link.source}' not found in routers")
        if link.target not in routers:
            raise ValueError(f"link '{link.id}' target '{link.target}' not found in routers")