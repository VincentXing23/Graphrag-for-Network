from __future__ import annotations

import os

os.environ["LLM_DISABLE"] = "1"
os.environ["EMBEDDING_BACKEND"] = "hash"

from fastapi.testclient import TestClient

from src.api import create_app


def test_api_health_and_rag_query() -> None:
    app = create_app()
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    path_response = client.get(
        "/graph/path",
        params={"snapshot_id": "sample:after", "src_device": "r1", "prefix": "10.4.0.0/24"},
    )
    assert path_response.status_code == 200
    path_payload = path_response.json()
    assert path_payload["path"] == ["r1", "r3", "r4"]
    assert "local_pref" in path_payload
    assert "bestpath_reason" in path_payload

    snapshots_response = client.get("/snapshots")
    assert snapshots_response.status_code == 200
    snapshots = snapshots_response.json()["snapshots"]
    assert any(snapshot["snapshot_id"] == "sample:after" for snapshot in snapshots)
    assert any(snapshot["scenario"] == "scale" for snapshot in snapshots)

    summary_response = client.get("/graph/summary", params={"snapshot_id": "sample:after"})
    assert summary_response.status_code == 200
    summary_payload = summary_response.json()
    assert summary_payload["snapshot_id"] == "sample:after"
    assert summary_payload["freshness"]["routes"]["fresh"] >= 1

    rag_response = client.post(
        "/rag/query",
        json={
            "question": "显示 r1 到 10.4.0.0/24 现在走哪条路径，为什么？",
            "before_snapshot_id": "sample:before",
            "after_snapshot_id": "sample:after",
        },
    )
    assert rag_response.status_code == 200
    payload = rag_response.json()
    assert "answer" in payload
    assert "graph_evidence_ids" in payload
