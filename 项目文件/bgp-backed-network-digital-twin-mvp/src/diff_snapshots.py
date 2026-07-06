"""Diff normalized network snapshots."""

from __future__ import annotations

from typing import Any

from .graph_model import affected_prefixes, link_status_map


def diff_links(before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, Any]]:
    before_map = link_status_map(before)
    after_map = link_status_map(after)
    changes = []
    for link_id in sorted(set(before_map) | set(after_map)):
        old = before_map.get(link_id, "missing")
        new = after_map.get(link_id, "missing")
        if old != new:
            changes.append({"id": link_id, "before": old, "after": new})
    return changes


def diff_routes(before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "device": item["device"],
            "prefix": item["prefix"],
            "before_path": item["before_path"],
            "after_path": item["after_path"],
            "reachable": item["reachable"],
            "before_observed_at": item["before_observed_at"],
            "after_observed_at": item["after_observed_at"],
            "before_stale_at": item["before_stale_at"],
            "after_stale_at": item["after_stale_at"],
            "before_freshness": item["before_freshness"],
            "after_freshness": item["after_freshness"],
        }
        for item in affected_prefixes(before, after)
    ]


def summarize_changes(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    return {
        "links": diff_links(before, after),
        "routes": diff_routes(before, after),
        "events": after.get("events", []),
    }
