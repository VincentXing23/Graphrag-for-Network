#!/usr/bin/env python3
"""Verify the local GraphRAG demo environment."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def check_dependencies() -> bool:
    print("=" * 60)
    print("GraphRAG dependency check")
    print("=" * 60)

    dependencies = [
        ("neo4j", "Neo4j driver"),
        ("qdrant_client", "Qdrant client"),
        ("sentence_transformers", "Sentence Transformers"),
        ("fastapi", "FastAPI"),
        ("uvicorn", "Uvicorn"),
        ("openai", "OpenAI SDK"),
        ("pydantic", "Pydantic"),
        ("dotenv", "python-dotenv"),
    ]

    missing: list[str] = []
    for package, description in dependencies:
        try:
            __import__(package)
            print(f"[OK]      {package:24} {description}")
        except ImportError:
            print(f"[MISSING] {package:24} {description}")
            missing.append(package)

    print("=" * 60)
    if missing:
        print(f"Missing packages: {', '.join(missing)}")
        print("Install command: python -m pip install -r requirements.txt")
        return False

    print("All listed dependencies are importable.")
    return True


def check_config() -> None:
    print("\n" + "=" * 60)
    print("Configuration check")
    print("=" * 60)

    env_file = Path(".env")
    env_example = Path(".env.example")

    if env_file.exists():
        print("[OK]      .env exists")
        print("Required keys to verify:")
        print("  - NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD")
        print("  - QDRANT_URL")
        print("  - LLM_API_KEY or DEEPSEEK_API_KEY")
        print("  - LLM_API_BASE=https://api.deepseek.com")
        print("  - LLM_MODEL=deepseek-v4-flash")
        print("  - GRAPH_RAG_DATA_DIR, DOCS_KB_DIR")
    else:
        print("[WARN]    .env not found")
        if env_example.exists():
            print("Create it from .env.example before running the API.")
            print("WSL/Linux: cp .env.example .env")
            print("PowerShell: Copy-Item .env.example .env")

    print("=" * 60)


def check_docker() -> None:
    print("\n" + "=" * 60)
    print("Docker check")
    print("=" * 60)

    try:
        result = subprocess.run(
            ["docker", "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except FileNotFoundError:
        print("[WARN]    docker is not available in this shell")
        print("For the live demo, use WSL2 Ubuntu 22.04 + Docker Desktop integration.")
        print("=" * 60)
        return
    except Exception as exc:
        print(f"[WARN]    docker check failed: {exc}")
        print("=" * 60)
        return

    if result.returncode == 0:
        print(f"[OK]      {result.stdout.strip()}")
        print("Recommended startup: docker compose up -d")
    else:
        print("[WARN]    docker is installed but not responding correctly")

    print("=" * 60)


def main() -> int:
    print("\nGraphRAG environment verifier\n")

    deps_ok = check_dependencies()
    check_config()
    check_docker()

    print("\n" + "=" * 60)
    print("Summary")
    print("=" * 60)

    if deps_ok:
        print("[OK] Dependency baseline is ready.")
        print("Next steps:")
        print("1. Create .env and fill the runtime configuration.")
        print("2. Run docker compose up -d to start neo4j, qdrant, and api.")
        print("3. Open http://localhost:8000 for the static demo UI.")
        print("4. Optionally run: python -m src.explain --with-rag")
        print("5. See GRAPHRAG_PLAN.md for the staged implementation plan.")
        return 0

    print("[FAIL] Install the missing dependencies first.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
