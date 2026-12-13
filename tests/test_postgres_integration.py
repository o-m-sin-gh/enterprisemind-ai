"""Integration tests against real PostgreSQL + pgvector (skipped unless TEST_DATABASE_URL is set).

PowerShell:
    docker compose up -d db
    $env:TEST_DATABASE_URL = "postgresql+psycopg://enterprisemind:change-me-locally@localhost:5432/enterprisemind_test"
    pytest -m integration
"""

import os
import subprocess
import sys

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from enterprisemind.config import PROJECT_ROOT, Settings
from enterprisemind.db.models import AccessLevel
from enterprisemind.db.session import make_engine, make_session_factory
from enterprisemind.embeddings.encoder import HashingEncoder
from enterprisemind.ingestion.chunker import ChunkingConfig
from enterprisemind.ingestion.pipeline import DocumentMetadataIn, IngestionService
from enterprisemind.retrieval.indexing import IndexingService
from enterprisemind.retrieval.semantic import SearchFilters, SemanticRetriever

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set"),
]


def _alembic(*args: str) -> None:
    env = {**os.environ, "EM_DATABASE_URL": URL}
    subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=PROJECT_ROOT,
        env=env,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def pg(tmp_path):
    _alembic("downgrade", "base")
    _alembic("upgrade", "head")
    engine = make_engine(URL)
    yield (
        engine,
        make_session_factory(engine),
        Settings(database_url=URL, storage_dir=tmp_path, log_json=False),
    )
    engine.dispose()
    _alembic("downgrade", "base")


def test_migrations_ingestion_and_constraints(pg):
    engine, factory, settings = pg
    with engine.connect() as conn:
        assert (
            conn.execute(text("SELECT extname FROM pg_extension WHERE extname='vector'")).scalar()
            == "vector"
        )
    service = IngestionService(factory, settings)
    assert service.ingest_bytes(b"# Policy\n\n## A\n\nText.\n", "p.md").status == "completed"
    assert service.ingest_bytes(b"# Policy\n\n## A\n\nText.\n", "copy.md").duplicate
    with engine.connect() as conn, pytest.raises(IntegrityError):
        conn.execute(text("UPDATE documents SET status='bogus'"))


def test_pgvector_search_matches_exact_numpy_ranking(pg):
    """The SQL path (<=> cosine distance) must return the same ranking and scores as a
    brute-force numpy computation over the same vectors."""
    engine, factory, settings = pg
    service = IngestionService(factory, settings)
    for i, topic in enumerate(
        [
            "annual leave days",
            "vpn error codes",
            "travel hotel limits",
            "password reset lockout",
            "expense receipts deadline",
        ]
    ):
        body = f"# Doc {i}\n\n## {topic}\n\nThis section covers {topic} in detail.\n".encode()
        service.ingest_bytes(body, f"d{i}.md", DocumentMetadataIn(external_id=f"DOC-T-00{i}"))
    secret = b"# Pay\n\n## Bands\n\nannual leave days and salary bands.\n"
    service.ingest_bytes(secret, "pay.md", DocumentMetadataIn(access_level=AccessLevel.RESTRICTED))

    indexing = IndexingService(factory, HashingEncoder())
    indexing.build("pg", ChunkingConfig("structure", 64, 8), activate=True)
    retriever = SemanticRetriever(factory, indexing)
    all_access = SearchFilters(access_levels=frozenset(a.value for a in AccessLevel))

    pg_res = retriever.search("annual leave days", 5, filters=all_access)
    with factory() as s:
        conds = retriever._conditions(indexing.active_index(s), all_access)
        np_rows = retriever._search_numpy(
            s, indexing.encoder.encode_query("annual leave days"), conds, 5
        )
    assert [h.chunk_id for h in pg_res.hits] == [c.id for c, _, _ in np_rows]
    for h, (_, _, score) in zip(pg_res.hits, np_rows, strict=True):
        assert h.score == pytest.approx(score, abs=1e-5)

    employee = retriever.search("annual leave days salary bands", 10)
    assert all(h.access_level in {"public", "internal"} for h in employee.hits)

    with engine.connect() as conn, pytest.raises(IntegrityError):
        conn.execute(
            text(
                "INSERT INTO retrieval_indexes (id, name, embedding_model, dimension, "
                "tokenizer, chunk_strategy, chunk_size, chunk_overlap, prepend_context, "
                "status, is_active, document_count, chunk_count, truncated_chunk_count, "
                "created_at, updated_at) VALUES ('x', 'second', 'm', 64, 't', 'fixed', "
                "64, 0, true, 'ready', true, 0, 0, 0, now(), now())"
            )
        )
