"""Application container: one engine, session factory and ingestion service per app."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.config import Settings
from enterprisemind.db.session import make_engine, make_session_factory
from enterprisemind.ingestion.pipeline import IngestionService


@dataclass
class AppState:
    settings: Settings
    engine: Engine
    session_factory: sessionmaker[Session]
    ingestion: IngestionService

    @classmethod
    def build(cls, settings: Settings) -> AppState:
        engine = make_engine(settings.database_url)
        factory = make_session_factory(engine)
        return cls(settings, engine, factory, IngestionService(factory, settings))
