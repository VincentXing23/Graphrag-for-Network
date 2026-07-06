"""Collection entry points for sample and live FRR modes."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from typing import Any, Sequence

from .config import ROOT_DIR
from .lab_inventory import DEFAULT_LAB_NAME, DEFAULT_TOPOLOGY_FILE, LINKS, container_name, devices, router_names
from .parse_frr import (
    build_snapshot_from_live_data,
    build_snapshot_from_parsed_components,
    build_snapshot_from_samples,
    parse_bgp_routes_data,
    parse_bgp_summary_data,
)
from .snapshot_utils import ensure_builtin_snapshots_registered, load_snapshot_file, normalize_snapshot


COLLECTION_SECTIONS = ("summary", "routes", "interfaces")


def collect_samples(sample_dir: str | Path, snapshot_id: str, output_path: str | Path | None = None) -> dict[str, Any]:
    snapshot = build_snapshot_from_samples(sample_dir, snapshot_id)
    _write_snapshot(snapshot, output_path)
    return snapshot


def collect_live_from_frr(
    snapshot_id: str,
    lab_name: str = DEFAULT_LAB_NAME,
    topology_file: str | Path = DEFAULT_TOPOLOGY_FILE,
    output_path: str | Path | None = None,
    previous_snapshot: dict[str, Any] | None = None,
    previous_snapshot_path: str | Path | None = None,
) -> dict[str, Any]:
    topology_path = Path(topology_file)
    if not topology_path.exists():
        raise FileNotFoundError(f"containerlab topology file not found: {topology_path}")

    baseline = _resolve_previous_snapshot(previous_snapshot, previous_snapshot_path, output_path)
    baseline_sessions = _group_by_device((baseline or {}).get("bgp_sessions", []), "local_device")
    baseline_routes = _group_by_device((baseline or {}).get("routes", []), "device")
    baseline_links = {link["id"]: link for link in (baseline or {}).get("links", [])}
    baseline_status = {
        status.get("device"): status
        for status in (baseline or {}).get("collection_status", [])
        if status.get("device")
    }

    collection_started_at = _now_utc()
    router_results: dict[str, dict[str, Any]] = {}
    parsed_sessions: list[dict[str, Any]] = []
    parsed_routes: list[dict[str, Any]] = []

    for router in router_names():
        attempted_at = _now_utc()
        container = container_name(lab_name, router)
        router_result = {
            "attempted_at": attempted_at,
            "summary": {"success": False, "reused": False, "error": None, "records": []},
            "routes": {"success": False, "reused": False, "error": None, "records": []},
            "interfaces": {"success": False, "reused": False, "error": None, "data": {}, "observed_at": None},
        }

        summary_raw, summary_error = _try_docker_vtysh_json(container, "show bgp ipv4 unicast summary json")
        if summary_error is None:
            summary_records = parse_bgp_summary_data(router, summary_raw, observed_at=attempted_at, freshness="fresh")
            router_result["summary"] = {"success": True, "reused": False, "error": None, "records": summary_records}
        else:
            router_result["summary"] = _reuse_or_fail(
                baseline_sessions.get(router, []),
                section="summary",
                error=summary_error,
                stale_at=None,
            )

        routes_raw, routes_error = _try_docker_vtysh_json(container, "show bgp ipv4 unicast json")
        if routes_error is None:
            route_records = parse_bgp_routes_data(router, routes_raw, observed_at=attempted_at, freshness="fresh")
            router_result["routes"] = {"success": True, "reused": False, "error": None, "records": route_records}
        else:
            router_result["routes"] = _reuse_or_fail(
                baseline_routes.get(router, []),
                section="routes",
                error=routes_error,
                stale_at=None,
            )

        interface_states, interface_error = _collect_router_interface_states(lab_name, router)
        if interface_error is None:
            router_result["interfaces"] = {
                "success": True,
                "reused": False,
                "error": None,
                "data": interface_states,
                "observed_at": attempted_at,
            }
        else:
            router_result["interfaces"] = {
                "success": False,
                "reused": bool(baseline),
                "error": interface_error,
                "data": {},
                "observed_at": None,
            }

        router_results[router] = router_result

    collection_finished_at = _now_utc()

    for router, result in router_results.items():
        parsed_sessions.extend(_finalize_records(result["summary"]["records"], collection_finished_at, result["summary"]["reused"]))
        parsed_routes.extend(_finalize_records(result["routes"]["records"], collection_finished_at, result["routes"]["reused"]))

    links = _build_link_snapshot(router_results, baseline_links, collection_finished_at)
    collection_status = _build_collection_status(router_results, baseline_status, collection_finished_at)
    snapshot = build_snapshot_from_parsed_components(
        source="live",
        snapshot_id=snapshot_id,
        router_devices=devices(),
        links=links,
        sessions=parsed_sessions,
        routes=parsed_routes,
        events=[],
        ts=collection_finished_at,
        collection_status=collection_status,
        collection_started_at=collection_started_at,
        collection_finished_at=collection_finished_at,
    )
    _write_snapshot(snapshot, output_path)
    return snapshot


def _reuse_or_fail(records: list[dict[str, Any]], *, section: str, error: str, stale_at: str | None) -> dict[str, Any]:
    if records:
        return {
            "success": False,
            "reused": True,
            "error": error,
            "records": _copy_records(records, freshness="stale", stale_at=stale_at),
            "section": section,
        }
    return {"success": False, "reused": False, "error": error, "records": [], "section": section}


def _copy_records(records: list[dict[str, Any]], *, freshness: str, stale_at: str | None) -> list[dict[str, Any]]:
    copied: list[dict[str, Any]] = []
    for record in records:
        item = dict(record)
        item["freshness"] = freshness
        item["stale_at"] = stale_at
        copied.append(item)
    return copied


def _finalize_records(records: list[dict[str, Any]], collection_finished_at: str, reused: bool) -> list[dict[str, Any]]:
    if not reused:
        return [dict(record) for record in records]
    return _copy_records(records, freshness="stale", stale_at=collection_finished_at)


def _group_by_device(records: list[dict[str, Any]], key: str) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        device = record.get(key)
        if not device:
            continue
        grouped.setdefault(str(device), []).append(dict(record))
    return grouped


def _build_link_snapshot(
    router_results: dict[str, dict[str, Any]],
    baseline_links: dict[str, dict[str, Any]],
    collection_finished_at: str,
) -> list[dict[str, Any]]:
    links: list[dict[str, Any]] = []
    for link in LINKS:
        a_result = router_results[link["a"]]["interfaces"]
        z_result = router_results[link["z"]]["interfaces"]
        fresh = a_result["success"] and z_result["success"]

        if fresh:
            a_state = a_result["data"].get(link["a_interface"])
            z_state = z_result["data"].get(link["z_interface"])
            status = "unknown" if a_state is None or z_state is None else ("up" if a_state == "up" and z_state == "up" else "down")
            freshness = "fresh" if status in {"up", "down"} else "unknown"
            observed_at = max(filter(None, [a_result.get("observed_at"), z_result.get("observed_at")]), default=None)
            stale_at = None
        else:
            baseline_link = baseline_links.get(link["id"])
            if baseline_link:
                status = baseline_link.get("status", "unknown")
                freshness = "stale"
                observed_at = baseline_link.get("observed_at")
                stale_at = collection_finished_at
            else:
                status = "unknown"
                freshness = "unknown"
                observed_at = None
                stale_at = None

        links.append(
            {
                "id": link["id"],
                "a": link["a"],
                "z": link["z"],
                "a_interface": link["a_interface"],
                "z_interface": link["z_interface"],
                "status": status,
                "source": "live",
                "observed_at": observed_at,
                "stale_at": stale_at,
                "freshness": freshness,
            }
        )
    return links


def _build_collection_status(
    router_results: dict[str, dict[str, Any]],
    baseline_status: dict[str, dict[str, Any]],
    collection_finished_at: str,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for router in router_names():
        result = router_results[router]
        section_errors = [
            f"{section}: {result[section]['error']}"
            for section in COLLECTION_SECTIONS
            if result[section].get("error")
        ]
        reused_sections = [
            section
            for section in COLLECTION_SECTIONS
            if result[section].get("reused")
        ]
        success = all(result[section].get("success") and not result[section].get("reused") for section in COLLECTION_SECTIONS)
        baseline_row = baseline_status.get(router, {})
        rows.append(
            {
                "device": router,
                "success": success,
                "error": "; ".join(section_errors) or None,
                "attempted_at": result["attempted_at"],
                "last_successful_at": result["attempted_at"] if success else baseline_row.get("last_successful_at"),
                "stale_at": collection_finished_at if reused_sections else None,
                "reused_data": bool(reused_sections),
                "reused_sections": reused_sections,
            }
        )
    return rows


def _collect_router_interface_states(lab_name: str, router: str) -> tuple[dict[str, str], str | None]:
    container = container_name(lab_name, router)
    interface_names = sorted(
        {
            link["a_interface"]
            for link in LINKS
            if link["a"] == router
        }
        | {
            link["z_interface"]
            for link in LINKS
            if link["z"] == router
        }
    )

    states: dict[str, str] = {}
    errors: list[str] = []
    for interface_name in interface_names:
        output, error = _try_run(["docker", "exec", container, "cat", f"/sys/class/net/{interface_name}/operstate"])
        if error is not None:
            errors.append(error)
            continue
        states[interface_name] = output.strip().lower()

    if errors:
        return {}, " | ".join(errors)
    return states, None


def _try_docker_vtysh_json(container: str, command: str) -> tuple[dict[str, Any], str | None]:
    output, error = _try_run(["docker", "exec", container, "vtysh", "-c", command])
    if error is not None:
        return {}, error
    try:
        return json.loads(output or "{}"), None
    except json.JSONDecodeError:
        return {}, f"{container}: command did not return JSON: {command}"


def _try_run(command: Sequence[str]) -> tuple[str, str | None]:
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        rendered = " ".join(command)
        stderr = result.stderr.strip() or result.stdout.strip() or "unknown error"
        return "", f"command failed ({result.returncode}): {rendered}\n{stderr}"
    return result.stdout.strip(), None


def _resolve_previous_snapshot(
    previous_snapshot: dict[str, Any] | None,
    previous_snapshot_path: str | Path | None,
    output_path: str | Path | None,
) -> dict[str, Any] | None:
    if previous_snapshot is not None:
        return normalize_snapshot(previous_snapshot)

    for candidate in (_load_snapshot_candidate(previous_snapshot_path), _load_output_snapshot_candidate(output_path), _load_latest_live_snapshot_candidate()):
        if candidate is not None:
            return candidate
    return None


def _load_snapshot_candidate(path: str | Path | None) -> dict[str, Any] | None:
    if path is None:
        return None
    candidate = Path(path)
    if not candidate.exists():
        return None
    return load_snapshot_file(candidate)


def _load_output_snapshot_candidate(output_path: str | Path | None) -> dict[str, Any] | None:
    if output_path is None:
        return None
    candidate = Path(output_path)
    if not candidate.exists():
        return None
    snapshot = load_snapshot_file(candidate)
    return snapshot if snapshot.get("source") == "live" else None


def _load_latest_live_snapshot_candidate() -> dict[str, Any] | None:
    registry = ensure_builtin_snapshots_registered()
    live_entries = [entry for entry in registry.values() if entry.get("source") == "live" and entry.get("path")]
    if not live_entries:
        return None
    latest = max(live_entries, key=lambda entry: str(entry.get("ts") or ""))
    candidate = Path(str(latest["path"]))
    if not candidate.is_absolute():
        candidate = ROOT_DIR / candidate
    if not candidate.exists():
        return None
    return load_snapshot_file(candidate)


def _write_snapshot(snapshot: dict[str, Any], output_path: str | Path | None) -> None:
    if output_path:
        Path(output_path).write_text(json.dumps(snapshot, indent=2, ensure_ascii=False), encoding="utf-8")


def _now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect normalized BGP snapshots.")
    parser.add_argument("--mode", choices=["sample", "live"], default="sample")
    parser.add_argument("--sample-dir", default="samples/frr_before")
    parser.add_argument("--snapshot-id", default="before")
    parser.add_argument("--output", default=None)
    parser.add_argument("--lab-name", default=DEFAULT_LAB_NAME)
    parser.add_argument("--topology-file", default=DEFAULT_TOPOLOGY_FILE)
    parser.add_argument("--previous-snapshot", default=None)
    args = parser.parse_args(argv)

    if args.mode == "live":
        snapshot = collect_live_from_frr(
            args.snapshot_id,
            args.lab_name,
            args.topology_file,
            args.output,
            previous_snapshot_path=args.previous_snapshot,
        )
    else:
        snapshot = collect_samples(args.sample_dir, args.snapshot_id, args.output)
    print(json.dumps(snapshot, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
