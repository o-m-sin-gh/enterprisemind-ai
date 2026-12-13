"""Application container: one engine, session factory and ingestion service per app."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.config import Settings
from enterprisemind.db.session import make_engine, make_session_factory
from enterprisemind.embeddings.encoder import Encoder, SentenceTransformerEncoder
from enterprisemind.ingestion.pipeline import IngestionService
from enterprisemind.retrieval.indexing import IndexingService
from enterprisemind.retrieval.semantic import SemanticRetriever


@dataclass
class AppState:
    settings: Settings
    engine: Engine
    session_factory: sessionmaker[Session]
    ingestion: IngestionService
    indexing: IndexingService
    retriever: SemanticRetriever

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
