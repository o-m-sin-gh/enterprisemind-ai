from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from enterprisemind.config import PROJECT_ROOT, Settings
from enterprisemind.db.base import Base
from enterprisemind.db.session import make_engine, make_session_factory
from enterprisemind.embeddings.encoder import HashingEncoder
from enterprisemind.ingestion.pipeline import IngestionService
from enterprisemind.retrieval.indexing import IndexingService
from enterprisemind.retrieval.semantic import SemanticRetriever


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_dir=tmp_path / "storage",
        max_upload_mb=1,
        log_json=False,
        log_level="WARNING",
        ingestion_config_path=PROJECT_ROOT / "configs" / "ingestion.yaml",
        intent_model_dir=tmp_path / "no-intent-model",
        llm_provider="none",
        jwt_secret="test-only-secret-0123456789-abcdefghijklmnop",
    )


def trusted_app(settings, state, role: str = "sys_admin"):
    """The app with authentication replaced by a fixed principal. For tests of features
    other than auth; tests/test_security.py exercises the real login and token checks."""
    from app.deps import get_principal
    from app.main import create_app

    from enterprisemind.security.accounts import Principal

    app = create_app(settings, state=state)
    principal = Principal("EMP-900", role, "Test User", "it")
    app.dependency_overrides[get_principal] = lambda: principal
    return app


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
def encoder() -> HashingEncoder:
    return HashingEncoder()


@pytest.fixture
def indexing(session_factory, encoder) -> IndexingService:
    return IndexingService(session_factory, encoder)


@pytest.fixture
def retriever(session_factory, indexing) -> SemanticRetriever:
    return SemanticRetriever(session_factory, indexing)


class OverlapReranker:
    """Deterministic stand-in for the cross-encoder: counts shared lowercase words."""

    model_id = "test/overlap"

    def score(self, query, passages):
        q = set(query.lower().split())
        return [float(len(q & set(p.lower().split()))) for p in passages]


@pytest.fixture
def reranker() -> OverlapReranker:
    return OverlapReranker()


@pytest.fixture
def client(settings: Settings, session_factory, indexing, retriever):
    from app.state import AppState

    engine = session_factory.kw["bind"]
    state = AppState(
        settings,
        engine,
        session_factory,
        IngestionService(session_factory, settings),
        indexing,
        retriever,
        reranker=OverlapReranker(),
    )
    with TestClient(trusted_app(settings, state)) as c:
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


@pytest.fixture(scope="session")
def built_corpus(tmp_path_factory) -> Path:
    """Render the PDFs into a temp dir and combine them with the committed MD/TXT files."""
    out = tmp_path_factory.mktemp("corpus")
    subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "build_corpus.py"), "--out-dir", str(out)],
        check=True,
        capture_output=True,
    )
    for f in ((PROJECT_ROOT / "data" / "documents") / "corpus").iterdir():
        if f.suffix in {".md", ".txt"}:
            (out / f.name).write_bytes(f.read_bytes())
    return out
