from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys


def test_explain_with_rag_falls_back_without_llm() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env.update(
        {
            "LLM_API_KEY": "",
            "DEEPSEEK_API_KEY": "",
            "OPENAI_API_KEY": "",
            "LLM_DISABLE": "1",
            "EMBEDDING_BACKEND": "hash",
        }
    )
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "src.explain",
            "--before",
            "data/snapshot_before.json",
            "--after",
            "data/snapshot_after.json",
            "--src",
            "r1",
            "--prefix",
            "10.4.0.0/24",
            "--with-rag",
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=repo_root,
        env=env,
    )

    assert "local evidence summary" in result.stdout
    assert "Current path: r1 -> r3 -> r4" in result.stdout
    assert "[Evidence IDs]" in result.stdout
