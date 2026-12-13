from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.search import SearchFiltersIn


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    top_k: int | None = Field(None, ge=1, le=20, description="Chunks retrieved for the context")
    index: str | None = None
    filters: SearchFiltersIn = Field(default_factory=SearchFiltersIn)


class CitationOut(BaseModel):
    id: str = Field(description="Source id used in the answer text, e.g. S1")
    chunk_id: str
    document_id: str
    external_id: str | None
    title: str
    heading_path: str | None
    page_start: int | None
    page_end: int | None
    snippet: str


class AskOut(BaseModel):
    question: str
    answer: str
    abstained: bool
    abstain_reason: str | None
    clarification: bool
    citations: list[CitationOut]
    retrieval_method: str
    top_score: float | None
    context_tokens: int
    llm: dict
    timings_ms: dict
    prompt_version: str
