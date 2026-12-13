from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from enterprisemind.config import PROJECT_ROOT, Settings
from enterprisemind.db.base import Base
from enterprisemind.db.session import make_engine, make_session_factory
from enterprisemind.ingestion.pipeline import IngestionService


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_dir=tmp_path / "storage",
        max_upload_mb=1,
        log_json=False,
        log_level="WARNING",
        ingestion_config_path=PROJECT_ROOT / "configs" / "ingestion.yaml",
    )


@pytest.fixture
def session_factory(settings: Settings):
    engine = make_engine(settings.database_url)
    Base.metadata.create_all(engine)
    yield make_session_factory(engine)
    engine.dispose()


@pytest.fixture
def service(session_factory, settings: Settings) -> IngestionService:
    return IngestionService(session_factory, settings)


@pytest.fixture
def client(settings: Settings, session_factory):
    from app.main import create_app
    from app.state import AppState

    engine = session_factory.kw["bind"]
    state = AppState(settings, engine, session_factory, IngestionService(session_factory, settings))
    with TestClient(create_app(settings, state=state)) as c:
        yield c


def make_pdf(
    pages: list[list[tuple[str, float]]], *, header: str | None = None, footer: bool = False
) -> bytes:
    """Build a small PDF: each page is a list of (text, font_size) lines."""
    doc = pymupdf.open()
    total = len(pages)
    for i, lines in enumerate(pages, start=1):
        page = doc.new_page()
        if header:
            page.insert_text((50, 40), header, fontsize=8)
        y = 90.0
        for text, size in lines:
            if text == "":
                y += 14  # paragraph gap
                continue
            page.insert_text((50, y), text, fontsize=size)
            y += size * 1.3
        if footer:
            page.insert_text((50, 800), f"Page {i} of {total}", fontsize=8)
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture
def pdf_factory():
    return make_pdf
