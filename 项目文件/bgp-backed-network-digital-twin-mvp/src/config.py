"""Runtime configuration for the GraphRAG demo."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ModuleNotFoundError:  # pragma: no cover - optional dependency
    def load_dotenv(*_args: object, **_kwargs: object) -> bool:
        return False


ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")


def _env(*names: str, default: str | None = None) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value not in (None, ""):
            return value
    return default


@dataclass(frozen=True)
class GraphRagSettings:
    neo4j_uri: str = _env("NEO4J_URI", default="bolt://localhost:7687") or "bolt://localhost:7687"
    neo4j_username: str = _env("NEO4J_USERNAME", "NEO4J_USER", default="neo4j") or "neo4j"
    neo4j_password: str = _env("NEO4J_PASSWORD", default="graphrag-demo") or "graphrag-demo"
    neo4j_database: str = _env("NEO4J_DATABASE", default="neo4j") or "neo4j"
    qdrant_url: str = _env("QDRANT_URL", default="http://localhost:6333") or "http://localhost:6333"
    qdrant_api_key: str | None = _env("QDRANT_API_KEY", default=None)
    llm_provider: str = _env("LLM_PROVIDER", default="deepseek") or "deepseek"
    llm_api_key: str | None = _env("LLM_API_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY", default=None)
    llm_api_base: str | None = _env("LLM_API_BASE", "DEEPSEEK_API_BASE", "OPENAI_API_BASE", default="https://api.deepseek.com")
    llm_model: str = _env("LLM_MODEL", "DEEPSEEK_MODEL", "OPENAI_MODEL", default="deepseek-v4-flash") or "deepseek-v4-flash"
    llm_timeout_seconds: float = float(_env("LLM_TIMEOUT_SECONDS", "DEEPSEEK_TIMEOUT_SECONDS", "OPENAI_TIMEOUT_SECONDS", default="20") or "20")
    embedding_model: str = _env("EMBEDDING_MODEL", default="sentence-transformers/all-MiniLM-L6-v2") or "sentence-transformers/all-MiniLM-L6-v2"
    graph_rag_data_dir: str = _env("GRAPH_RAG_DATA_DIR", default=str(ROOT_DIR / "data" / "indexed")) or str(ROOT_DIR / "data" / "indexed")
    docs_kb_dir: str = _env("DOCS_KB_DIR", default=str(ROOT_DIR / "docs_kb")) or str(ROOT_DIR / "docs_kb")
    log_level: str = _env("LOG_LEVEL", default="INFO") or "INFO"
    batch_size: int = int(_env("BATCH_SIZE", default="100") or "100")
    max_retries: int = int(_env("MAX_RETRIES", default="3") or "3")
    api_host: str = _env("API_HOST", default="0.0.0.0") or "0.0.0.0"
    api_port: int = int(_env("API_PORT", default="8000") or "8000")

    @property
    def graph_rag_data_path(self) -> Path:
        return Path(self.graph_rag_data_dir)

    @property
    def docs_kb_path(self) -> Path:
        return Path(self.docs_kb_dir)

    @property
    def openai_api_key(self) -> str | None:
        return self.llm_api_key

    @property
    def openai_api_base(self) -> str | None:
        return self.llm_api_base

    @property
    def openai_model(self) -> str:
        return self.llm_model

    @property
    def openai_timeout_seconds(self) -> float:
        return self.llm_timeout_seconds


_SETTINGS: GraphRagSettings | None = None


def get_settings() -> GraphRagSettings:
    global _SETTINGS
    if _SETTINGS is None:
        _SETTINGS = GraphRagSettings()
    return _SETTINGS


def ensure_runtime_dirs() -> None:
    settings = get_settings()
    settings.graph_rag_data_path.mkdir(parents=True, exist_ok=True)
    settings.docs_kb_path.mkdir(parents=True, exist_ok=True)
