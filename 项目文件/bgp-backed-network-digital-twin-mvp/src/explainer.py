"""GraphRAG explanation orchestration."""

from __future__ import annotations

import json
from typing import Any
import uuid

from .graph_db import Neo4jClient
from .llm_client import OpenAIChatClient
from .retrieval import GraphRAGRetriever


class GraphRAGExplainer:
    def __init__(
        self,
        retriever: GraphRAGRetriever,
        llm_client: OpenAIChatClient | None = None,
        graph_client: Neo4jClient | None = None,
    ) -> None:
        self.retriever = retriever
        self.llm_client = llm_client or OpenAIChatClient()
        self.graph_client = graph_client
        self.sessions: dict[str, list[str]] = {}

    def answer_question(
        self,
        question: str,
        snapshot_id: str | None = None,
        before_snapshot_id: str | None = None,
        after_snapshot_id: str | None = None,
        session_id: str | None = None,
    ) -> dict[str, Any]:
        session_id = session_id or str(uuid.uuid4())
        retrieval = self.retriever.retrieve(
            question=question,
            snapshot_id=snapshot_id,
            before_snapshot_id=before_snapshot_id,
            after_snapshot_id=after_snapshot_id,
        )
        prompt = self._build_prompt(question, retrieval, session_id)
        answer = self._generate_answer(prompt, retrieval)
        result = {
            "session_id": session_id,
            "answer": answer,
            "graph_evidence_ids": retrieval["graph_evidence_ids"],
            "doc_evidence_ids": retrieval["doc_evidence_ids"],
            "event_evidence_ids": retrieval["event_evidence_ids"],
            "graph_facts": retrieval["graph_facts"],
            "doc_chunks": retrieval["doc_chunks"],
            "event_chunks": retrieval["event_chunks"],
        }
        self._remember(session_id, question, answer)
        self._persist_explanation(session_id, question, result)
        return result

    def _build_prompt(self, question: str, retrieval: dict[str, Any], session_id: str) -> str:
        history = "\n".join(self.sessions.get(session_id, [])) or "none"
        graph_json = json.dumps(retrieval["graph_facts"], ensure_ascii=False, indent=2)
        doc_context = "\n\n".join(item["text"] for item in retrieval["doc_chunks"][:3]) or "none"
        event_context = "\n\n".join(item["text"] for item in retrieval["event_chunks"][:3]) or "none"
        return (
            "You are a Network GraphRAG explainer.\n"
            "Graph facts are the source of truth for path selection and impact analysis.\n"
            "Do not invent topology state that is not present in the evidence.\n\n"
            f"Conversation history:\n{history}\n\n"
            f"User question:\n{question}\n\n"
            f"Graph facts (JSON):\n{graph_json or '[]'}\n\n"
            f"Event evidence:\n{event_context}\n\n"
            f"Document evidence:\n{doc_context}\n\n"
            "Answer concisely. State the conclusion first, then explain which graph facts and documents support it."
        )

    def _generate_answer(self, prompt: str, retrieval: dict[str, Any]) -> str:
        if self.llm_client and self.llm_client.available:
            try:
                return self.llm_client.generate(
                    prompt,
                    system_prompt="You explain network state changes using deterministic graph facts and cited evidence.",
                )
            except Exception as exc:
                return self._fallback_answer(retrieval, failure_reason=f"{type(exc).__name__}: {exc}")
        return self._fallback_answer(retrieval)

    def _fallback_answer(self, retrieval: dict[str, Any], failure_reason: str | None = None) -> str:
        if failure_reason:
            lines = [f"LLM request failed, so this is a local evidence summary. Reason: {failure_reason}."]
        else:
            lines = ["LLM is not configured, so this is a local evidence summary."]
        for fact in retrieval["graph_facts"]:
            if fact["type"] == "prefix_path":
                data = fact["data"]
                path = " -> ".join(data.get("path", [])) or "unreachable"
                lines.append(f"Current path: {path}. Next hop: {data.get('next_hop') or 'none'}.")
            elif fact["type"] == "path_diff":
                data = fact["data"]
                before_path = " -> ".join(data.get("before_path", [])) or "unreachable"
                after_path = " -> ".join(data.get("after_path", [])) or "unreachable"
                lines.append(f"Path changed from {before_path} to {after_path}.")
            elif fact["type"] == "failure_impact":
                data = fact["data"]
                lines.append(f"Impacted route entries: {len(data.get('route_changes', []))}.")
            elif fact["type"] == "bgp_policy_hint":
                lines.append(fact["data"]["summary"])

        if retrieval["doc_chunks"]:
            source_path = retrieval["doc_chunks"][0]["payload"].get("source_path")
            lines.append(f"Top document evidence: {source_path}.")
        if retrieval["event_chunks"]:
            lines.append(f"Matched event evidence chunks: {len(retrieval['event_chunks'])}.")
        return "\n".join(lines)

    def _remember(self, session_id: str, question: str, answer: str) -> None:
        history = self.sessions.setdefault(session_id, [])
        history.append(f"Q: {question}\nA: {answer}")
        if len(history) > 20:
            self.sessions[session_id] = history[-20:]

    def _persist_explanation(self, session_id: str, question: str, result: dict[str, Any]) -> None:
        if not self.graph_client or not self.graph_client.available:
            return
        explanation_id = f"explanation:{session_id}:{uuid.uuid4().hex[:8]}"
        self.graph_client.upsert_nodes(
            "Explanation",
            [
                {
                    "id": explanation_id,
                    "properties": {
                        "id": explanation_id,
                        "session_id": session_id,
                        "question": question,
                        "answer": result["answer"],
                    },
                }
            ],
        )
        for entity_id in result["graph_evidence_ids"]:
            end_label = "Prefix" if "/" in entity_id else "Device"
            end_key = "cidr" if end_label == "Prefix" else "id"
            self.graph_client.upsert_relationships(
                "EXPLAINS",
                [{"start": explanation_id, "end": entity_id, "properties": {"session_id": session_id}}],
                "Explanation",
                end_label,
                "id",
                end_key,
            )
        for chunk_id in [*result["doc_evidence_ids"], *result["event_evidence_ids"]]:
            self.graph_client.upsert_relationships(
                "MENTIONS",
                [{"start": explanation_id, "end": chunk_id, "properties": {"session_id": session_id}}],
                "Explanation",
                "DocumentChunk",
            )
