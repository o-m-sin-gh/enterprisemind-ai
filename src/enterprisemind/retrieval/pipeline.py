"""Build the configured retrieval pipeline outside the API (MCP server, scripts)."""

from __future__ import annotations

from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.config import Settings
from enterprisemind.embeddings.encoder import Encoder, SentenceTransformerEncoder
from enterprisemind.observability.tracing import traced_search
from enterprisemind.retrieval.hybrid import CrossEncoderReranker, HybridRetriever, RerankedRetriever
from enterprisemind.retrieval.indexing import IndexingService
from enterprisemind.retrieval.keyword import BM25Retriever, PgFullTextRetriever
from enterprisemind.retrieval.semantic import SemanticRetriever


def build_retriever(
    settings: Settings, session_factory: sessionmaker[Session], encoder: Encoder | None = None
):
    encoder = encoder or SentenceTransformerEncoder(
        settings.embedding_model, device=settings.embedding_device
    )
    indexing = IndexingService(session_factory, encoder)
    semantic = SemanticRetriever(session_factory, indexing)
    p = settings.retrieval_pipeline
    reranker = CrossEncoderReranker(settings.reranker_model, device=settings.embedding_device)
    if p.startswith("hybrid"):
        keyword = (
            PgFullTextRetriever(session_factory, indexing)
            if settings.keyword_method == "fts"
            else BM25Retriever(session_factory, indexing)
        )
        r = HybridRetriever(semantic, keyword, rrf_k=settings.rrf_k,
                            candidates=settings.hybrid_candidates)  # fmt: skip
        return RerankedRetriever(r, reranker, settings.rerank_depth) if p.endswith("_rerank") else r
    if p == "semantic_rerank":
        return RerankedRetriever(semantic, reranker, settings.rerank_depth)
    return semantic


def snippets(retriever, query: str, top_k: int = 3, filters=None) -> list[dict]:
    """Short passages for the agents' search_policies tool. ``filters`` is the caller's
    document scope (Phase 8); None means the default public + internal documents."""
    hits = traced_search(retriever, query, top_k, None, filters).hits
    return [
        {
            "source": f"{h.external_id or h.title}: {h.heading_path or ''}".strip(": "),
            "text": h.content[:500],
        }
        for h in hits
    ]
