"""phase3 GIN full-text index on document chunks (PostgreSQL only)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-13

The expression must match enterprisemind.retrieval.keyword.FTS_DOCUMENT exactly, otherwise
PostgreSQL cannot use the index. SQLite (tests) uses the in-memory BM25 retriever instead.
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

EXPR = (
    "to_tsvector('english', "
    "coalesce(document_chunks.context, '') || ' ' || document_chunks.content)"
)


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"CREATE INDEX IF NOT EXISTS ix_chunks_fts ON document_chunks USING gin ({EXPR})")


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP INDEX IF EXISTS ix_chunks_fts")
