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

import numpy as np
from sqlalchemy import Float, and_, cast, literal, select
from sqlalchemy.orm import Session

from enterprisemind.db.models import Document, DocumentChunk
from enterprisemind.retrieval.base import (  # noqa: F401  (re-exported for callers)
    DEFAULT_ACCESS,
    BaseRetriever,
    SearchFilters,
    SearchHit,
    SearchResult,
)


class SemanticRetriever(BaseRetriever):
    method = "semantic"
    needs_encoder = True

    def __init__(self, session_factory, indexing) -> None:
        super().__init__(session_factory, indexing)
        self.encoder = indexing.encoder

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
