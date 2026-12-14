from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from enterprisemind.db.models import AccessLevel


class SearchFiltersIn(BaseModel):
    access_levels: list[AccessLevel] | None = Field(
        None,
        description=(
            "Optional narrowing. Default: every level your role may read. Levels your role "
            "may not read are ignored (Phase 8 RBAC; filtering happens in SQL)."
        ),
    )
    departments: list[str] | None = None
    document_ids: list[str] | None = Field(None, description="Internal ids or manifest doc_ids")
    include_superseded: bool = False


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(5, ge=1, le=50)
    index: str | None = Field(None, description="Index name; defaults to the active index")
    filters: SearchFiltersIn = Field(default_factory=SearchFiltersIn)


class KeywordSearchIn(SearchIn):
    method: Literal["bm25", "fts"] = Field(
        "bm25", description="bm25 (in-memory Okapi BM25) or fts (PostgreSQL full-text)"
    )


class HybridSearchIn(SearchIn):
    keyword_method: Literal["bm25", "fts"] | None = Field(
        None, description="Keyword side of the fusion; defaults to EM_KEYWORD_METHOD"
    )
    rerank: bool = Field(True, description="Re-score fused candidates with the cross-encoder")
    candidates: int | None = Field(
        None, ge=1, le=200, description="Candidates per retriever before fusion"
    )


class SearchHitOut(BaseModel):
    rank: int
    score: float
    chunk_id: str
    document_id: str
    external_id: str | None
    title: str
    department: str
    access_level: str
    heading_path: str | None
    section_headings: list[str]
    page_start: int | None
    page_end: int | None
    content: str
    context: str
    content_tokens: int


class SearchOut(BaseModel):
    query: str
    method: str
    index: str
    embedding_model: str
    hits: list[SearchHitOut]
    timings_ms: dict[str, float]


class IndexOut(BaseModel):
    name: str
    embedding_model: str
    dimension: int
    chunk_strategy: str
    chunk_size: int
    chunk_overlap: int
    prepend_context: bool
    status: str
    is_active: bool
    document_count: int
    chunk_count: int
    truncated_chunk_count: int
    build_seconds: float | None

    model_config = {"from_attributes": True}
