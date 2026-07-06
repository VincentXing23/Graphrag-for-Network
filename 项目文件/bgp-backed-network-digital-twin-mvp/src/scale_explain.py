"""CLI explanation for synthetic scale graph failures."""

from __future__ import annotations

import argparse
from collections import Counter
from typing import Any

from .diff_snapshots import summarize_changes
from .explainer import GraphRAGExplainer
from .explain import load_snapshot
from .graph_builder import build_graph_payload, persist_graph_payload
from .graph_db import Neo4jClient
from .graph_model import get_prefix_path
from .graph_queries import GraphQueryService
from .retrieval import GraphRAGRetriever
from .snapshot_utils import normalize_snapshot, register_snapshot
from .vector_store import QdrantStore


def render_scale_explanation(
    before: dict[str, Any],
    after: dict[str, Any],
    src: str,
    prefix: str,
    top_regions: int = 4,
) -> str:
    before_path = get_prefix_path(before, src, prefix)
    after_path = get_prefix_path(after, src, prefix)
    summary = summarize_changes(before, after)
    route_changes = summary["routes"]

    impacted_prefixes = {change["prefix"] for change in route_changes}
    impacted_devices = {change["device"] for change in route_changes}
    region_counts = _region_impact_counts(route_changes, before)

    lines = [
        "[Scale Query]",
        f"Source: {src}",
        f"Prefix: {prefix}",
        "",
        "[Event]",
        _event_line(after, summary["links"]),
        "",
        "[Before]",
        f"Path: {_fmt_path(before_path['path'])}",
        f"Next hop: {before_path.get('next_hop')}",
        "",
        "[After]",
        f"Path: {_fmt_path(after_path['path'])}",
        f"Next hop: {after_path.get('next_hop')}",
        f"Reachability: {'reachable' if after_path.get('reachable') else 'unreachable'}",
        "",
        "[Impact]",
        f"Impacted route entries: {len(route_changes)}",
        f"Impacted prefixes: {len(impacted_prefixes)}",
        f"Impacted devices: {len(impacted_devices)}",
        f"Top impacted regions: {_fmt_regions(region_counts, top_regions)}",
        "",
        "[Explanation]",
    ]

    if before_path["path"] != after_path["path"]:
        lines.extend(
            [
                "The selected path changed after deterministic graph recomputation.",
                f"Before the event, {src} reached {prefix} through {_fmt_path(before_path['path'])}.",
                f"After the event, {src} selected {_fmt_path(after_path['path'])}.",
            ]
        )
    else:
        lines.append("No path change was detected for this query, although other routes may be impacted.")

    lines.append("Routing is computed from graph state only; RAG/evidence retrieval is not used for path decisions.")
    return "\n".join(lines)


def _event_line(after: dict[str, Any], link_changes: list[dict[str, Any]]) -> str:
    events = after.get("events", [])
    if events:
        event = events[0]
        return f"Event {event.get('type', 'unknown')} on {event.get('target')}: {event.get('before')} -> {event.get('after')}"
    if link_changes:
        change = link_changes[0]
        return f"Link {change['id']} changed: {change['before']} -> {change['after']}"
    return "No link status change detected"


def _region_impact_counts(route_changes: list[dict[str, Any]], snapshot: dict[str, Any]) -> Counter[str]:
    device_regions = {device["id"]: device.get("region", "unknown") for device in snapshot.get("devices", [])}
    counts: Counter[str] = Counter()
    for change in route_changes:
        counts[device_regions.get(change["device"], "unknown")] += 1
    return counts


def _fmt_regions(region_counts: Counter[str], limit: int) -> str:
    if not region_counts:
        return "none"
    pairs = sorted(region_counts.items(), key=lambda item: (-item[1], item[0]))[:limit]
    return ", ".join(f"{region}={count}" for region, count in pairs)


def _fmt_path(path: list[str]) -> str:
    return " -> ".join(path) if path else "unreachable"


def _build_graphrag_services(
    before: dict[str, Any],
    after: dict[str, Any],
    backend: str,
) -> tuple[dict[str, Any], dict[str, Any], GraphRAGExplainer]:
    normalized_before = normalize_snapshot(before)
    normalized_after = normalize_snapshot(after)
    register_snapshot(normalized_before)
    register_snapshot(normalized_after)

    graph_client = Neo4jClient().connect() if backend == "neo4j" else Neo4jClient()
    if graph_client.available:
        persist_graph_payload(graph_client, build_graph_payload(normalized_before))
        persist_graph_payload(graph_client, build_graph_payload(normalized_after))

    query_service = GraphQueryService(graph_client=graph_client, allow_fallback=True)
    retriever = GraphRAGRetriever(
        query_service=query_service,
        vector_store=QdrantStore().connect() if backend == "neo4j" else None,
        graph_client=graph_client if graph_client.available else None,
    )
    retriever.index_snapshot(normalized_before)
    retriever.index_snapshot(normalized_after)
    retriever.ensure_knowledge_indexed()
    return normalized_before, normalized_after, GraphRAGExplainer(
        retriever=retriever,
        graph_client=graph_client if graph_client.available else None,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explain impact in deterministic 100-device scale snapshots.")
    parser.add_argument("--before", default="data/scale/snapshot_before.scale.json")
    parser.add_argument("--after", default="data/scale/snapshot_after.scale.json")
    parser.add_argument("--src", default="region1-edge01")
    parser.add_argument("--prefix", default="10.4.15.0/24")
    parser.add_argument("--top-regions", type=int, default=4)
    parser.add_argument("--backend", choices=["local", "neo4j"], default="local")
    parser.add_argument("--with-rag", action="store_true")
    parser.add_argument("--question", default=None)
    parser.add_argument("--session-id", default=None)
    args = parser.parse_args(argv)
    before = load_snapshot(args.before)
    after = load_snapshot(args.after)

    if args.with_rag or args.question:
        normalized_before, normalized_after, explainer = _build_graphrag_services(before, after, args.backend)
        question = args.question or f"What path does {args.src} use to reach {args.prefix} after the failure, and what is the impact?"
        result = explainer.answer_question(
            question=question,
            snapshot_id=normalized_after["snapshot_id"],
            before_snapshot_id=normalized_before["snapshot_id"],
            after_snapshot_id=normalized_after["snapshot_id"],
            session_id=args.session_id,
        )
        print(result["answer"])
        print("")
        print("[Evidence IDs]")
        print(f"Graph: {', '.join(result['graph_evidence_ids']) or 'none'}")
        print(f"Docs: {', '.join(result['doc_evidence_ids']) or 'none'}")
        print(f"Events: {', '.join(result['event_evidence_ids']) or 'none'}")
    else:
        print(
            render_scale_explanation(
                before,
                after,
                args.src,
                args.prefix,
                top_regions=args.top_regions,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
