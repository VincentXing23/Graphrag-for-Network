#!/usr/bin/env python3
"""Test if the GraphRAG dependencies are importable."""

from __future__ import annotations

import sys


def test_imports() -> bool:
    dependencies = {
        "neo4j": "Neo4j driver",
        "qdrant_client": "Qdrant client",
        "sentence_transformers": "Sentence Transformers",
        "fastapi": "FastAPI",
        "uvicorn": "Uvicorn",
        "openai": "OpenAI SDK",
        "pydantic": "Pydantic",
        "dotenv": "python-dotenv",
    }

    print("Testing GraphRAG dependencies...")
    print("-" * 50)

    success_count = 0
    failed_packages: list[str] = []

    for package, description in dependencies.items():
        try:
            __import__(package)
            print(f"[OK]      {package:24} {description}")
            success_count += 1
        except ImportError as exc:
            print(f"[MISSING] {package:24} {description} - {exc}")
            failed_packages.append(package)

    print("-" * 50)
    print(f"Success: {success_count}/{len(dependencies)}")

    if failed_packages:
        print(f"Failed packages: {', '.join(failed_packages)}")
        print("Install command: python -m pip install -r requirements.txt")
        return False

    print("All GraphRAG dependencies are installed successfully.")
    return True


if __name__ == "__main__":
    success = test_imports()
    sys.exit(0 if success else 1)
