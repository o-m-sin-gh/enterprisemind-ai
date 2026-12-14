"""Shared retrieval types and helpers: filters, hits, results, index resolution, hydration.

Every retriever (semantic, keyword, hybrid, reranked) returns the same SearchResult shape, so
the API, the evaluator and later the RAG pipeline can swap retrieval methods freely.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import and_, false, or_, select, true
from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.db.models import (
    AccessLevel,
    Document,
    DocumentChunk,
    DocumentSection,
    IngestionStatus,
    RetrievalIndex,
)
from enterprisemind.retrieval.indexing import IndexError_, IndexingService

DEFAULT_ACCESS = frozenset({AccessLevel.PUBLIC.value, AccessLevel.INTERNAL.value})


@dataclass
class SearchFilters:
    access_levels: frozenset[str] = DEFAULT_ACCESS
    departments: frozenset[str] | None = None
    document_ids: frozenset[str] | None = None  # internal UUIDs or manifest doc_ids
    include_superseded: bool = False
    # Phase 8: (access levels, departments or None) pairs from the caller's role. When set,
    # a document must match at least one grant (in addition to the filters above).
    grants: tuple[tuple[frozenset[str], frozenset[str] | None], ...] | None = None


@dataclass
class SearchHit:
    rank: int
    score: float  # method-specific: cosine, BM25, RRF or cross-encoder logit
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
    content_tokens: int = 0


@dataclass
class SearchResult:
    query: str
    index_name: str
    embedding_model: str
    hits: list[SearchHit]
    timings_ms: dict[str, float] = field(default_factory=dict)
    method: str = "semantic"


class BaseRetriever:
    """Index resolution, SQL filter conditions and hit hydration shared by retrievers."""

    method = "base"
    needs_encoder = False

    def __init__(self, session_factory: sessionmaker[Session], indexing: IndexingService) -> None:
        self.session_factory = session_factory
        self.indexing = indexing

    def _resolve_index(self, s: Session, name: str | None) -> RetrievalIndex:
        idx = (
            s.scalar(select(RetrievalIndex).where(RetrievalIndex.name == name))
            if name
            else self.indexing.active_index(s)
        )
        if idx is None:
            raise IndexError_(f"Index '{name}' not found" if name else "No active index")
        if idx.status != "ready":
            raise IndexError_(f"Index '{idx.name}' is not ready")
        if self.needs_encoder:
            self.indexing.check_compatible(idx)
        return idx

    @staticmethod
    def _conditions(idx: RetrievalIndex, f: SearchFilters) -> list:
        conds = [
            DocumentChunk.index_id == idx.id,
            Document.status == IngestionStatus.COMPLETED.value,
            Document.access_level.in_(sorted(f.access_levels)),
        ]
        if not f.include_superseded:
            conds.append(Document.lifecycle_status == "active")
        if f.departments:
            conds.append(Document.department.in_(sorted(d.lower() for d in f.departments)))
        if f.grants is not None:
            conds.append(
                or_(
                    false(),
                    *(
                        and_(
                            Document.access_level.in_(sorted(levels)),
                            Document.department.in_(sorted(depts)) if depts else true(),
                        )
                        for levels, depts in f.grants
                    ),
                )
            )
        if f.document_ids:
            ids = sorted(f.document_ids)
            conds.append(Document.id.in_(ids) | Document.external_id.in_(ids))
        return conds

    @staticmethod
    def _hydrate(s: Session, rows) -> list[SearchHit]:
        doc_ids = {c.document_id for c, _, _ in rows}
        headings: dict[tuple[str, int], str | None] = {}
        if doc_ids:
            for sec in s.scalars(
                select(DocumentSection).where(DocumentSection.document_id.in_(doc_ids))
            ):
                headings[(sec.document_id, sec.ordinal)] = sec.section_heading
        hits = []
        for rank, (c, d, score) in enumerate(rows, start=1):
            names = [headings.get((d.id, o)) for o in c.section_ordinals]
            hits.append(
                SearchHit(
                    rank=rank,
                    score=round(score, 6),
                    chunk_id=c.id,
                    document_id=d.id,
                    external_id=d.external_id,
                    title=d.title,
                    department=d.department,
                    access_level=d.access_level,
                    heading_path=c.heading_path,
                    section_headings=[n for n in dict.fromkeys(names) if n],
                    page_start=c.page_start,
                    page_end=c.page_end,
                    content=c.content,
                    context=c.context,
                    content_tokens=c.content_tokens,
                )
            )
        return hits
