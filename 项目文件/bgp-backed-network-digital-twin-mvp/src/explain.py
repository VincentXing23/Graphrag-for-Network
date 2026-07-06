"""CLI explanation for a before/after BGP path change."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .config import ROOT_DIR
from .diff_snapshots import summarize_changes
from .explainer import GraphRAGExplainer
from .graph_builder import build_graph_payload, persist_graph_payload
from .graph_db import Neo4jClient
from .graph_model import get_prefix_path
from .graph_queries import GraphQueryService
from .retrieval import GraphRAGRetriever
from .snapshot_utils import normalize_snapshot, register_snapshot
from .vector_store import QdrantStore


def load_snapshot(path: str | Path) -> dict[str, Any]:
    snapshot_path = Path(path)
    if not snapshot_path.is_absolute() and not snapshot_path.exists():
        snapshot_path = ROOT_DIR / snapshot_path
    with snapshot_path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _fmt_path(path: list[str]) -> str:
    return " -> ".join(path) if path else "unreachable"


def _freshness_warnings(snapshot: dict[str, Any], path_result: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    route_freshness = path_result.get("freshness")
    if route_freshness and route_freshness != "fresh":
        stale_at = path_result.get("stale_at") or "unknown"
        warnings.append(f"Best-path data is {route_freshness}; reused route data is marked stale at {stale_at}.")

    stale_links = sorted(link["id"] for link in snapshot.get("links", []) if link.get("freshness") == "stale")
    unknown_links = sorted(link["id"] for link in snapshot.get("links", []) if link.get("freshness") == "unknown")
    if stale_links:
        warnings.append(f"Some link states were reused from a baseline snapshot: {', '.join(stale_links)}.")
    if unknown_links:
        warnings.append(f"Some link states are unknown because interface data was unavailable: {', '.join(unknown_links)}.")
    return warnings


def render_explanation(before: dict[str, Any], after: dict[str, Any], src: str, prefix: str) -> str:
    before_path = get_prefix_path(before, src, prefix)
    after_path = get_prefix_path(after, src, prefix)
    summary = summarize_changes(before, after)
    link_change = summary["links"][0] if summary["links"] else None

    lines = [
        "[Before]",
        f"Prefix: {prefix}",
        f"Best path from {src}: {_fmt_path(before_path['path'])}",
        f"Next hop: {before_path.get('next_hop')}",
        "",
        "[Event]",
    ]
    if link_change:
        lines.append(f"Link {link_change['id']} changed: {link_change['before']} -> {link_change['after']}")
    else:
        lines.append("No link status change detected")
    lines.extend(
        [
            "",
            "[After]",
            f"Prefix: {prefix}",
            f"Best path from {src}: {_fmt_path(after_path['path'])}",
            f"Next hop: {after_path.get('next_hop')}",
        ]
    )
    freshness_warnings = _freshness_warnings(after, after_path)
    if freshness_warnings:
        lines.extend(["", "[Freshness]", *freshness_warnings])
    lines.extend(["", "[Explanation]"])
    if link_change and before_path["path"] != after_path["path"]:
        reachable = "still reachable" if after_path.get("reachable") else "not reachable"
        lines.extend(
            [
                f"The path changed because link {link_change['id']} went {link_change['before']} -> {link_change['after']}.",
                f"Before the event, {src} reached {prefix} through {_fmt_path(before_path['path'])}.",
                f"After reconvergence, {src} selected {_fmt_path(after_path['path'])}.",
                f"The prefix is {reachable}; the impact is a path switch, not a loss of reachability.",
            ]
        )
    else:
        lines.append("No path change was detected for this query.")
    return "\n".join(lines)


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
    explainer = GraphRAGExplainer(
        retriever=retriever,
        graph_client=graph_client if graph_client.available else None,
    )
    return normalized_before, normalized_after, explainer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explain a BGP path change from normalized snapshots.")
    parser.add_argument("--before", default="data/snapshot_before.json")
    parser.add_argument("--after", default="data/snapshot_after.json")
    parser.add_argument("--src", default="r1")
    parser.add_argument("--prefix", default="10.4.0.0/24")
    parser.add_argument("--backend", choices=["local", "neo4j"], default="local")
    parser.add_argument("--with-rag", action="store_true")
    parser.add_argument("--question", default=None)
    parser.add_argument("--session-id", default=None)
    args = parser.parse_args(argv)
    before = load_snapshot(args.before)
    after = load_snapshot(args.after)

    if args.with_rag or args.question:
        normalized_before, normalized_after, explainer = _build_graphrag_services(before, after, args.backend)
        question = args.question or f"Show the current path from {args.src} to {args.prefix}, and explain why it changed."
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
        print(render_explanation(before, after, args.src, args.prefix))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
