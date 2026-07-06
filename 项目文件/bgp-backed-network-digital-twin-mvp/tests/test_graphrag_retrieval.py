from __future__ import annotations

from pathlib import Path

from src.graph_queries import GraphQueryService
from src.retrieval import GraphRAGRetriever
from src.snapshot_utils import load_snapshot_file, register_snapshot


ROOT = Path(__file__).resolve().parents[1]


def test_hybrid_retrieval_returns_graph_and_document_evidence() -> None:
    before = load_snapshot_file(ROOT / "data" / "snapshot_before.json")
    after = load_snapshot_file(ROOT / "data" / "snapshot_after.json")
    register_snapshot(before, ROOT / "data" / "snapshot_before.json")
    register_snapshot(after, ROOT / "data" / "snapshot_after.json")

    retriever = GraphRAGRetriever(query_service=GraphQueryService(allow_fallback=True))
    retriever.index_snapshot(before)
    retriever.index_snapshot(after)

    result = retriever.retrieve(
        question="如果 r2-r4 断了，哪些 prefix 受影响？",
        before_snapshot_id=before["snapshot_id"],
        after_snapshot_id=after["snapshot_id"],
    )

    assert any(item["type"] == "failure_impact" for item in result["graph_facts"])
    assert result["event_evidence_ids"]
    assert result["doc_chunks"]

