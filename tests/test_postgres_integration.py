"""Integration test against real PostgreSQL + pgvector (skipped unless TEST_DATABASE_URL is set).

PowerShell:
    docker compose up -d db
    $env:TEST_DATABASE_URL = "postgresql+psycopg://enterprisemind:enterprisemind@localhost:5432/enterprisemind_test"
    pytest -m integration
"""

import os
import subprocess
import sys

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from enterprisemind.config import PROJECT_ROOT, Settings
from enterprisemind.db.session import make_engine, make_session_factory
from enterprisemind.ingestion.pipeline import IngestionService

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


def test_migrations_and_ingestion_on_postgres(tmp_path):
    _alembic("downgrade", "base")
    _alembic("upgrade", "head")
    engine = make_engine(URL)
    with engine.connect() as conn:
        assert (
            conn.execute(text("SELECT extname FROM pg_extension WHERE extname='vector'")).scalar()
            == "vector"
        )
    settings = Settings(database_url=URL, storage_dir=tmp_path, log_json=False)
    service = IngestionService(make_session_factory(engine), settings)
    res = service.ingest_bytes(b"# Policy\n\n## A\n\nText.\n", "p.md")
    assert res.status == "completed"
    assert service.ingest_bytes(b"# Policy\n\n## A\n\nText.\n", "copy.md").duplicate
    # The database (not just application code) rejects invalid statuses.
    with engine.connect() as conn, pytest.raises(IntegrityError):
        conn.execute(text("UPDATE documents SET status='bogus'"))
    engine.dispose()
    _alembic("downgrade", "base")
