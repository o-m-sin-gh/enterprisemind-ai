"""Semantic (dense vector) retrieval with metadata and access filters.

Exact nearest-neighbour search: every candidate chunk in the index is scored. With a few
hundred chunks this takes milliseconds, and it gives the *true* top-k, which is the baseline
any approximate index (HNSW/IVFFlat) must later be compared against for recall loss.

Filters are applied INSIDE the query (WHERE clause), before ranking, so a restricted chunk
can never appear in the results, not even to be dropped afterwards. Phase 8 derives the
allowed access levels from the authenticated user instead of the request.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
from sqlalchemy import Float, and_, cast, literal, select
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


@dataclass
class SearchHit:
    rank: int
    score: float  # cosine similarity in [-1, 1]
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


class SemanticRetriever:
    def __init__(self, session_factory: sessionmaker[Session], indexing: IndexingService) -> None:
        self.session_factory = session_factory
        self.indexing = indexing
        self.encoder = indexing.encoder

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
        if f.document_ids:
            ids = sorted(f.document_ids)
            conds.append(Document.id.in_(ids) | Document.external_id.in_(ids))
        return conds

    def search(
        self,
        query: str,
        top_k: int = 5,
        index_name: str | None = None,
        filters: SearchFilters | None = None,
    ) -> SearchResult:
        filters = filters or SearchFilters()
        t0 = time.perf_counter()
        with self.session_factory() as s:
            idx = self._resolve_index(s, index_name)
            t = time.perf_counter()
            qvec = self.encoder.encode_query(query)
            embed_ms = (time.perf_counter() - t) * 1000
            t = time.perf_counter()
            conds = self._conditions(idx, filters)
            if s.bind.dialect.name == "postgresql":
                rows = self._search_pg(s, qvec, conds, top_k)
            else:
                rows = self._search_numpy(s, qvec, conds, top_k)
            search_ms = (time.perf_counter() - t) * 1000
            hits = self._hydrate(s, rows)
        total_ms = (time.perf_counter() - t0) * 1000
        return SearchResult(
            query,
            idx.name,
            idx.embedding_model,
            hits,
            {
                "embed_ms": round(embed_ms, 3),
                "search_ms": round(search_ms, 3),
                "total_ms": round(total_ms, 3),
            },
        )

    @staticmethod
    def _search_pg(s: Session, qvec: np.ndarray, conds: list, top_k: int):
        from pgvector.sqlalchemy import VECTOR

        q = cast(literal("[" + ",".join(f"{x:.8f}" for x in qvec) + "]"), VECTOR(len(qvec)))
        # <=> is pgvector's cosine DISTANCE (1 - cosine similarity); ascending = most similar.
        distance = DocumentChunk.embedding.op("<=>", return_type=Float)(q)
        stmt = (
            select(DocumentChunk, Document, distance.label("d"))
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(and_(*conds))
            .order_by(distance, DocumentChunk.id)
            .limit(top_k)
        )
        return [(c, d, 1.0 - float(dist)) for c, d, dist in s.execute(stmt).all()]

    @staticmethod
    def _search_numpy(s: Session, qvec: np.ndarray, conds: list, top_k: int):
        stmt = (
            select(DocumentChunk, Document)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(and_(*conds))
        )
        rows = s.execute(stmt).all()
        if not rows:
            return []
        matrix = np.stack([c.embedding for c, _ in rows])
        scores = matrix @ qvec  # vectors are normalised: dot product == cosine similarity
        order = sorted(range(len(rows)), key=lambda i: (-scores[i], rows[i][0].id))[:top_k]
        return [(rows[i][0], rows[i][1], float(scores[i])) for i in order]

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
