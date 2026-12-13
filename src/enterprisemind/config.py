"""Application settings.

Secrets and environment-specific values come from environment variables (or a local
``.env`` file that is never committed). Tunable AI/pipeline parameters live in
versioned YAML files under ``configs/`` so that experiments are reproducible.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field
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
