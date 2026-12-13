"""phase2 retrieval indexes, document chunks with pgvector embeddings, lifecycle status

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-13
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _vector_type():
    if op.get_bind().dialect.name == "postgresql":
        from pgvector.sqlalchemy import VECTOR

        return VECTOR()  # dimension enforced per retrieval index (see models.EmbeddingVector)
    return sa.JSON()


def upgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        batch.add_column(
            sa.Column("lifecycle_status", sa.String(length=20), server_default="active",
                      nullable=False)
        )
        batch.create_index("ix_documents_lifecycle_status", ["lifecycle_status"])

    op.create_table(
        "retrieval_indexes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("embedding_model", sa.String(length=200), nullable=False),
        sa.Column("dimension", sa.Integer(), nullable=False),
        sa.Column("tokenizer", sa.String(length=200), nullable=False),
        sa.Column("chunk_strategy", sa.String(length=20), nullable=False),
        sa.Column("chunk_size", sa.Integer(), nullable=False),
        sa.Column("chunk_overlap", sa.Integer(), nullable=False),
        sa.Column("prepend_context", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("document_count", sa.Integer(), nullable=False),
        sa.Column("chunk_count", sa.Integer(), nullable=False),
        sa.Column("truncated_chunk_count", sa.Integer(), nullable=False),
        sa.Column("build_seconds", sa.Float(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('building', 'ready', 'failed')",
                           name="ck_retrieval_indexes_status"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_retrieval_indexes_is_active", "retrieval_indexes", ["is_active"])
    # At most one active index, enforced by the database.
    op.create_index(
        "uq_one_active_index", "retrieval_indexes", ["is_active"], unique=True,
        postgresql_where=sa.text("is_active"), sqlite_where=sa.text("is_active"),
    )

    op.create_table(
        "document_chunks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("index_id", sa.String(length=36), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("context", sa.String(length=1000), nullable=False),
        sa.Column("section_ordinals", sa.JSON(), nullable=False),
        sa.Column("heading_path", sa.String(length=1000), nullable=True),
        sa.Column("page_start", sa.Integer(), nullable=True),
        sa.Column("page_end", sa.Integer(), nullable=True),
        sa.Column("content_tokens", sa.Integer(), nullable=False),
        sa.Column("embed_tokens", sa.Integer(), nullable=False),
        sa.Column("truncated", sa.Boolean(), nullable=False),
        sa.Column("embedding", _vector_type(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["index_id"], ["retrieval_indexes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("index_id", "document_id", "chunk_index", name="uq_chunk_position"),
    )
    op.create_index("ix_chunks_index_document", "document_chunks", ["index_id", "document_id"])


def downgrade() -> None:
    op.drop_index("ix_chunks_index_document", table_name="document_chunks")
    op.drop_table("document_chunks")
    op.drop_index("uq_one_active_index", table_name="retrieval_indexes")
    op.drop_index("ix_retrieval_indexes_is_active", table_name="retrieval_indexes")
    op.drop_table("retrieval_indexes")
    with op.batch_alter_table("documents") as batch:
        batch.drop_index("ix_documents_lifecycle_status")
        batch.drop_column("lifecycle_status")
