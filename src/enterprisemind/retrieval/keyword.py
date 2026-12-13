"""Keyword (sparse) retrieval over the chunks of a retrieval index.

Two implementations, compared in the Phase 3 evaluation:

* BM25Retriever: Okapi BM25 over an in-memory inverted index built from the chunks of the
  index (context line + content, the same text the embedding saw). Works on any database.
* PgFullTextRetriever: PostgreSQL full-text search (to_tsvector / ts_rank_cd) using a GIN
  expression index (migration 0003). Lives in the same database as the vectors.

Access control: permitted chunk ids are selected in SQL with the same WHERE conditions as
semantic search, and only those are scored, so a restricted chunk is never returned.
Corpus statistics (IDF, average length) are computed over the whole index, as search
engines do; this is documented as a minor statistical side channel, not a content leak.
"""

from __future__ import annotations

import math
import threading
import time
from collections import Counter, defaultdict
from dataclasses import dataclass

from sqlalchemy import Float, and_, cast, func, literal, literal_column, select, text
from sqlalchemy.dialects.postgresql import TSQUERY, TSVECTOR
from sqlalchemy.orm import Session

from enterprisemind.db.models import Document, DocumentChunk, RetrievalIndex
from enterprisemind.retrieval.base import BaseRetriever, SearchFilters, SearchResult
from enterprisemind.retrieval.indexing import IndexError_
from enterprisemind.retrieval.text_analysis import analyze


@dataclass
class _BM25Model:
    signature: tuple
    chunk_ids: list[str]
    lengths: list[int]
    avgdl: float
    postings: dict[str, list[tuple[int, int]]]  # term -> [(doc position, term frequency)]
    idf: dict[str, float]


class BM25Retriever(BaseRetriever):
    """Okapi BM25. score(q, d) = sum over query terms t of
    idf(t) * tf(t, d) * (k1 + 1) / (tf(t, d) + k1 * (1 - b + b * |d| / avgdl)),
    with idf(t) = ln(1 + (N - df + 0.5) / (df + 0.5)) (never negative)."""

    method = "bm25"

    def __init__(self, session_factory, indexing, k1: float = 1.5, b: float = 0.75) -> None:
        super().__init__(session_factory, indexing)
        self.k1 = k1
        self.b = b
        self._models: dict[str, _BM25Model] = {}
        self._lock = threading.Lock()

    # -- index management -------------------------------------------------------------
    @staticmethod
    def _signature(s: Session, idx: RetrievalIndex) -> tuple:
        # Re-indexing a document deletes and re-inserts its chunks, which changes the count
        # and/or the latest created_at, so the cached model is rebuilt automatically.
        n, latest = s.execute(
            select(func.count(DocumentChunk.id), func.max(DocumentChunk.created_at)).where(
                DocumentChunk.index_id == idx.id
            )
        ).one()
        return (n, str(latest))

    def _model(self, s: Session, idx: RetrievalIndex) -> _BM25Model:
        sig = self._signature(s, idx)
        with self._lock:
            m = self._models.get(idx.id)
            if m is not None and m.signature == sig:
                return m
            rows = s.execute(
                select(DocumentChunk.id, DocumentChunk.context, DocumentChunk.content)
                .where(DocumentChunk.index_id == idx.id)
                .order_by(DocumentChunk.id)
            ).all()
            chunk_ids, lengths = [], []
            postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
            for pos, (cid, ctx, content) in enumerate(rows):
                terms = analyze(f"{ctx}\n{content}")
                chunk_ids.append(cid)
                lengths.append(len(terms))
                for term, tf in Counter(terms).items():
                    postings[term].append((pos, tf))
            n = len(chunk_ids)
            idf = {
                t: math.log(1 + (n - len(p) + 0.5) / (len(p) + 0.5)) for t, p in postings.items()
            }
            m = _BM25Model(
                sig, chunk_ids, lengths, (sum(lengths) / n) if n else 0.0, dict(postings), idf
            )
            self._models[idx.id] = m
            return m

    # -- search -------------------------------------------------------------------------
    def score_all(self, model: _BM25Model, query: str) -> dict[int, float]:
        scores: dict[int, float] = defaultdict(float)
        for term in set(analyze(query)):
            idf = model.idf.get(term)
            if idf is None:
                continue
            for pos, tf in model.postings[term]:
                norm = self.k1 * (1 - self.b + self.b * model.lengths[pos] / model.avgdl)
                scores[pos] += idf * tf * (self.k1 + 1) / (tf + norm)
        return scores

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
            model = self._model(s, idx)
            t = time.perf_counter()
            allowed = set(
                s.scalars(
                    select(DocumentChunk.id)
                    .join(Document, Document.id == DocumentChunk.document_id)
                    .where(and_(*self._conditions(idx, filters)))
                )
            )
            scores = self.score_all(model, query)
            ranked = sorted(
                ((sc, model.chunk_ids[p]) for p, sc in scores.items() if sc > 0),
                key=lambda x: (-x[0], x[1]),
            )
            top = [(cid, sc) for sc, cid in ranked if cid in allowed][:top_k]
            search_ms = (time.perf_counter() - t) * 1000
            rows = _load_rows(s, top)
            hits = self._hydrate(s, rows)
        return SearchResult(
            query,
            idx.name,
            idx.embedding_model,
            hits,
            {
                "search_ms": round(search_ms, 3),
                "total_ms": round((time.perf_counter() - t0) * 1000, 3),
            },
            method=self.method,
        )


# The FTS expression must match migration 0003's GIN index exactly for the index to be used.
FTS_DOCUMENT = (
    "to_tsvector('english', "
    "coalesce(document_chunks.context, '') || ' ' || document_chunks.content)"
)


class PgFullTextRetriever(BaseRetriever):
    """PostgreSQL full-text search. The question's lexemes are OR-ed (plainto_tsquery ANDs
    them, which almost never matches a natural-language question), then ranked with
    ts_rank_cd (cover density: rewards query terms that occur close together)."""

    method = "fts"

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
            if s.bind.dialect.name != "postgresql":
                raise IndexError_("Full-text search requires PostgreSQL")
            idx = self._resolve_index(s, index_name)
            t = time.perf_counter()
            # e.g. "annual leave days?" -> 'annual' | 'leav' | 'day'. Empty when the
            # question contains only stop words: no keyword evidence, no results.
            tsq_text = s.scalar(
                text("SELECT replace(plainto_tsquery('english', :q)::text, '&', '|')"),
                {"q": query},
            )
            rows = []
            if tsq_text:
                doc = literal_column(FTS_DOCUMENT, type_=TSVECTOR)
                q = cast(literal(tsq_text), TSQUERY)
                rank = func.ts_rank_cd(doc, q, type_=Float)
                stmt = (
                    select(DocumentChunk, Document, rank.label("r"))
                    .join(Document, Document.id == DocumentChunk.document_id)
                    .where(and_(*self._conditions(idx, filters)), doc.op("@@")(q))
                    .order_by(rank.desc(), DocumentChunk.id)
                    .limit(top_k)
                )
                rows = [(c, d, float(r)) for c, d, r in s.execute(stmt).all()]
            search_ms = (time.perf_counter() - t) * 1000
            hits = self._hydrate(s, rows)
        return SearchResult(
            query,
            idx.name,
            idx.embedding_model,
            hits,
            {
                "search_ms": round(search_ms, 3),
                "total_ms": round((time.perf_counter() - t0) * 1000, 3),
            },
            method=self.method,
        )


def _load_rows(s: Session, ranked: list[tuple[str, float]]):
    if not ranked:
        return []
    ids = [cid for cid, _ in ranked]
    found = {
        c.id: (c, d)
        for c, d in s.execute(
            select(DocumentChunk, Document)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(DocumentChunk.id.in_(ids))
        ).all()
    }
    return [(*found[cid], score) for cid, score in ranked if cid in found]
