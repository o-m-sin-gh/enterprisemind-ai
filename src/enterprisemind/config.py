"""Application settings.

Secrets and environment-specific values come from environment variables (or a local
``.env`` file that is never committed). Tunable AI/pipeline parameters live in
versioned YAML files under ``configs/`` so that experiments are reproducible.
"""

from __future__ import annotations

import os
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_project_root() -> Path:
    """Repository root: EM_PROJECT_ROOT if set, else the source checkout (editable install),
    else the working directory (e.g. /app in the Docker image, where the package is installed
    into site-packages and __file__ no longer points into the repository)."""
    if env := os.environ.get("EM_PROJECT_ROOT"):
        return Path(env).resolve()
    source_root = Path(__file__).resolve().parents[2]
    if (source_root / "configs").is_dir():
        return source_root
    return Path.cwd().resolve()


PROJECT_ROOT = _find_project_root()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="EM_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    environment: str = "development"
    # PostgreSQL (+pgvector) is the target store. SQLite is accepted for fast unit tests.
    database_url: str = (
        "postgresql+psycopg://enterprisemind:enterprisemind@localhost:5432/enterprisemind"
    )
    storage_dir: Path = PROJECT_ROOT / "storage" / "documents"
    max_upload_mb: float = Field(default=20.0, gt=0)
    allowed_extensions: tuple[str, ...] = (".pdf", ".txt", ".md")
    log_level: str = "INFO"
    log_json: bool = True
    ingestion_config_path: Path = PROJECT_ROOT / "configs" / "ingestion.yaml"
    # Retrieval (Phase 2). The model id is configuration, never hard-coded in services.
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_device: str = "cpu"
    auto_index_on_upload: bool = True
    # Hybrid retrieval + reranking (Phase 3). Defaults chosen on the dev split only
    # (reports/retrieval/hybrid_dev_comparison.md).
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    keyword_method: str = Field(default="bm25", pattern="^(bm25|fts)$")
    rrf_k: int = Field(default=60, ge=1)
    hybrid_candidates: int = Field(default=10, ge=1, le=200)
    rerank_depth: int = Field(default=20, ge=1, le=100)
    # The pipeline behind POST /api/v1/search (and the RAG pipeline in Phase 4).
    retrieval_pipeline: str = Field(
        default="hybrid_rerank", pattern="^(semantic|semantic_rerank|hybrid|hybrid_rerank)$"
    )

    # RAG (Phase 4). Keys live only in .env / environment, never in the repo or responses.
    llm_provider: str = Field(default="groq", pattern="^(groq|openai|ollama|hf_local|none)$")
    llm_model: str | None = None  # None -> provider default (enterprisemind.llm.factory)
    llm_api_key: SecretStr | None = None  # or GROQ_API_KEY / OPENAI_API_KEY
    llm_base_url: str | None = None
    llm_timeout_s: float = Field(default=30.0, gt=0)
    llm_temperature: float = Field(default=0.0, ge=0, le=2)
    llm_max_tokens: int = Field(default=600, ge=16, le=4096)
    rag_top_k: int = Field(default=5, ge=1, le=20)
    rag_context_tokens: int = Field(default=1500, ge=100, le=12000)
    # Abstain before calling the LLM when the best cross-encoder score is below this logit.
    # Chosen on dev (reports/rag/rag_dev_qwen1.5b_v3.md, D-026); None disables the gate.
    rag_min_rerank_score: float | None = -7.5
    rag_require_citations: bool = True
    # Intent classification (Phase 5). Train with scripts/train_intent.py; artifacts are not
    # committed. If the directory is missing, intent routing is simply switched off.
    intent_model_dir: Path = PROJECT_ROOT / "artifacts" / "intent" / "minilm_lr"
    intent_threshold: float = Field(default=0.5, ge=0, le=1)
    intent_shortcircuit_threshold: float = Field(default=0.6, ge=0, le=1)
    intent_escalation_floor: float = Field(default=0.15, ge=0, le=1)
    intent_routing: bool = True
    # Agents (Phase 6). Loop guards are enforced in code (enterprisemind.agents.graph).
    agent_max_llm_calls: int = Field(default=6, ge=1, le=20)
    agent_max_tool_calls: int = Field(default=4, ge=1, le=10)
    agent_max_tokens: int = Field(default=300, ge=32, le=2000)
    # Fixed "today" for demos and reproducible evaluation; None = the real date.
    agent_today: date | None = None
    # Where agent tools run (Phase 7): in process, or on the MCP server over stdio.
    agent_tool_backend: str = Field(default="local", pattern="^(local|mcp)$")
    # Committed evaluation reports, read by the dashboard (Phase 9).
    reports_dir: Path = PROJECT_ROOT / "reports"

    # Phase 10: per-request traces (timings, token counts; never message or document text)
    tracing_enabled: bool = True
    trace_retention_days: int = Field(default=14, ge=1, le=365)
    # Security (Phase 8). The API refuses to start without a JWT secret of 32+ characters.
    # Generate one: python -c "import secrets; print(secrets.token_urlsafe(48))"
    jwt_secret: SecretStr | None = None
    jwt_ttl_minutes: int = Field(default=30, ge=5, le=720)
    login_max_failures: int = Field(default=5, ge=1, le=50)
    login_lockout_minutes: int = Field(default=15, ge=1, le=1440)
    # Agent and MCP writes need the employee's confirmation (approval request) by default.
    agent_write_approval: bool = True
    approval_ttl_minutes: int = Field(default=15, ge=1, le=1440)

    @property
    def max_upload_bytes(self) -> int:
        return int(self.max_upload_mb * 1024 * 1024)


@lru_cache
def get_settings() -> Settings:
    return Settings()


def load_yaml_config(path: Path) -> dict[str, Any]:
    """Load a YAML config file; an empty file yields an empty dict."""
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}
