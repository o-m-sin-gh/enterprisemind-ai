"""Application container: one engine, session factory and ingestion service per app."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.config import Settings
from enterprisemind.db.session import make_engine, make_session_factory
from enterprisemind.embeddings.encoder import Encoder, SentenceTransformerEncoder
from enterprisemind.ingestion.pipeline import IngestionService
from enterprisemind.retrieval.hybrid import (
    CrossEncoderReranker,
    HybridRetriever,
    RerankedRetriever,
    Reranker,
)
from enterprisemind.retrieval.indexing import IndexingService
from enterprisemind.retrieval.keyword import BM25Retriever, PgFullTextRetriever
from enterprisemind.retrieval.semantic import SemanticRetriever


@dataclass
class AppState:
    settings: Settings
    engine: Engine
    session_factory: sessionmaker[Session]
    ingestion: IngestionService
    indexing: IndexingService
    retriever: SemanticRetriever
    bm25: BM25Retriever | None = None
    fts: PgFullTextRetriever | None = None
    reranker: Reranker | None = None

    def __post_init__(self) -> None:
        if self.bm25 is None:
            self.bm25 = BM25Retriever(self.session_factory, self.indexing)
        if self.fts is None:
            self.fts = PgFullTextRetriever(self.session_factory, self.indexing)
        if self.reranker is None:
            # Lazy: the cross-encoder downloads/loads only on the first reranked query.
            self.reranker = CrossEncoderReranker(
                self.settings.reranker_model, device=self.settings.embedding_device
            )

    def keyword(self, method: str | None = None):
        return self.fts if (method or self.settings.keyword_method) == "fts" else self.bm25

    def hybrid(
        self,
        keyword_method: str | None = None,
        rerank: bool = False,
        candidates: int | None = None,
    ):
        r = HybridRetriever(
            self.retriever,
            self.keyword(keyword_method),
            rrf_k=self.settings.rrf_k,
            candidates=candidates or self.settings.hybrid_candidates,
        )
        return RerankedRetriever(r, self.reranker, self.settings.rerank_depth) if rerank else r

    def default_retriever(self):
        """The configured retrieval pipeline (EM_RETRIEVAL_PIPELINE)."""
        p = self.settings.retrieval_pipeline
        if p.startswith("hybrid"):
            return self.hybrid(rerank=p.endswith("_rerank"))
        if p == "semantic_rerank":
            return RerankedRetriever(self.retriever, self.reranker, self.settings.rerank_depth)
        return self.retriever

    @classmethod
    def build(cls, settings: Settings, encoder: Encoder | None = None) -> AppState:
        engine = make_engine(settings.database_url)
        factory = make_session_factory(engine)
        # The model loads lazily on first use, so the API starts fast and /health works
        # even before the model has been downloaded.
        encoder = encoder or SentenceTransformerEncoder(
            settings.embedding_model, device=settings.embedding_device
        )
        indexing = IndexingService(factory, encoder)
        return cls(
            settings,
            engine,
            factory,
            IngestionService(factory, settings),
            indexing,
            SemanticRetriever(factory, indexing),
        )
