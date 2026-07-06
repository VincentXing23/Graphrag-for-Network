from __future__ import annotations

from typing import Any

from src.explainer import GraphRAGExplainer


class _StubRetriever:
    def retrieve(self, **_kwargs: Any) -> dict[str, Any]:
        return {
            "graph_evidence_ids": ["r1", "10.4.0.0/24"],
            "doc_evidence_ids": ["doc:test:0"],
            "event_evidence_ids": ["sample:after:event:0"],
            "graph_facts": [
                {
                    "type": "prefix_path",
                    "data": {"path": ["r1", "r3", "r4"], "next_hop": "r3"},
                }
            ],
            "doc_chunks": [{"payload": {"source_path": "README.md"}, "text": "doc"}],
            "event_chunks": [{"payload": {"source_path": "event"}, "text": "event"}],
        }


class _FailingClient:
    available = True

    def generate(self, _prompt: str, system_prompt: str | None = None) -> str:
        raise RuntimeError("401 invalid_api_key")


def test_explainer_falls_back_when_llm_request_fails() -> None:
    explainer = GraphRAGExplainer(
        retriever=_StubRetriever(),
        llm_client=_FailingClient(),
    )

    result = explainer.answer_question(
        question="show the current path",
        after_snapshot_id="sample:after",
    )

    assert "LLM request failed" in result["answer"]
    assert "Current path: r1 -> r3 -> r4" in result["answer"]
