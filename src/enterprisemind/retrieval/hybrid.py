"""Hybrid retrieval with Reciprocal Rank Fusion, and cross-encoder reranking.

Why RRF: BM25 scores (unbounded, query-dependent) and cosine similarities (roughly 0-1)
are not on comparable scales, so adding them needs fragile normalisation. RRF uses only
ranks: rrf(d) = sum over retrievers of 1 / (k + rank_r(d)), with k = 60 by convention
(Cormack et al., 2009). A chunk ranked well by BOTH methods rises to the top; a chunk
found by only one still survives.

Why rerank: a bi-encoder embeds query and chunk separately; a cross-encoder reads them
together (full attention across both), which is far more accurate but costs one
transformer pass per (query, chunk) pair. So it only re-scores a short candidate list.
"""

from __future__ import annotations

import time
from dataclasses import replace
from typing import Protocol

from enterprisemind.observability.tracing import span
from enterprisemind.retrieval.base import SearchFilters, SearchHit, SearchResult


class Retriever(Protocol):
    method: str

    def search(
        self,
        query: str,
        top_k: int = 5,
        index_name: str | None = None,
        filters: SearchFilters | None = None,
    ) -> SearchResult: ...


def rrf_fuse(rankings: list[list[SearchHit]], k: int = 60) -> list[tuple[SearchHit, float]]:
    """Fuse ranked hit lists by chunk id. Ties break on chunk id for determinism."""
    scores: dict[str, float] = {}
    first: dict[str, SearchHit] = {}
    for hits in rankings:
        for rank, h in enumerate(hits, start=1):
            scores[h.chunk_id] = scores.get(h.chunk_id, 0.0) + 1.0 / (k + rank)
            first.setdefault(h.chunk_id, h)
    order = sorted(scores, key=lambda cid: (-scores[cid], cid))
    return [(first[cid], scores[cid]) for cid in order]


class HybridRetriever:
    def __init__(
        self,
        semantic: Retriever,
        keyword: Retriever,
        rrf_k: int = 60,
        candidates: int = 30,
    ) -> None:
        self.semantic = semantic
        self.keyword = keyword
        self.rrf_k = rrf_k
        self.candidates = candidates
        self.method = f"hybrid({semantic.method}+{keyword.method})"

    def search(
        self,
        query: str,
        top_k: int = 5,
        index_name: str | None = None,
        filters: SearchFilters | None = None,
    ) -> SearchResult:
        t0 = time.perf_counter()
        n = max(self.candidates, top_k)
        # Both retrievers apply the same access filters in SQL before ranking.
        sem = self.semantic.search(query, n, index_name, filters)
        kw = self.keyword.search(query, n, index_name, filters)
        t = time.perf_counter()
        fused = rrf_fuse([sem.hits, kw.hits], self.rrf_k)[:top_k]
        hits = [replace(h, rank=i, score=round(sc, 6)) for i, (h, sc) in enumerate(fused, 1)]
        timings = {
            "semantic_ms": sem.timings_ms["total_ms"],
            "keyword_ms": kw.timings_ms["total_ms"],
            "fusion_ms": round((time.perf_counter() - t) * 1000, 3),
            "total_ms": round((time.perf_counter() - t0) * 1000, 3),
        }
        return SearchResult(
            query,
            sem.index_name,
            sem.embedding_model,
            hits,
            timings,
            method=self.method,
        )


class Reranker(Protocol):
    model_id: str

    def score(self, query: str, passages: list[str]) -> list[float]: ...


class CrossEncoderReranker:
    """sentence-transformers CrossEncoder, loaded lazily on first use."""

    def __init__(
        self,
        model_id: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
        device: str = "cpu",
        batch_size: int = 32,
    ) -> None:
        self.model_id = model_id
        self.device = device
        self.batch_size = batch_size
        self._model = None

    def _load(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_id, device=self.device)
        return self._model

    def score(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        model = self._load()
        out = model.predict(
            [(query, p) for p in passages], batch_size=self.batch_size, show_progress_bar=False
        )
        return [float(x) for x in out]


class RerankedRetriever:
    """Retrieve `depth` candidates with any retriever, re-score them with a cross-encoder,
    return the best `top_k`. Reranking never adds chunks, so access filtering is preserved."""

    def __init__(self, base: Retriever, reranker: Reranker, depth: int = 20) -> None:
        self.base = base
        self.reranker = reranker
        self.depth = depth
        self.method = f"{base.method}+rerank"

    def search(
        self,
        query: str,
        top_k: int = 5,
        index_name: str | None = None,
        filters: SearchFilters | None = None,
    ) -> SearchResult:
        t0 = time.perf_counter()
        res = self.base.search(query, max(self.depth, top_k), index_name, filters)
        t = time.perf_counter()
        # The reranker sees the same text as the embedding: "Title > heading" + content.
        with span("rerank", candidates=len(res.hits), depth=self.depth):
            scores = self.reranker.score(query, [f"{h.context}\n{h.content}" for h in res.hits])
        order = sorted(
            range(len(res.hits)), key=lambda i: (-scores[i], res.hits[i].rank, res.hits[i].chunk_id)
        )[:top_k]
        hits = [
            replace(res.hits[i], rank=r, score=round(scores[i], 6)) for r, i in enumerate(order, 1)
        ]
        timings = {
            **{f"retrieve_{k}": v for k, v in res.timings_ms.items()},
            "rerank_ms": round((time.perf_counter() - t) * 1000, 3),
            "total_ms": round((time.perf_counter() - t0) * 1000, 3),
        }
        return SearchResult(
            query, res.index_name, res.embedding_model, hits, timings, method=self.method
        )
