"""Phase 1 persistence model: documents, their structural sections, and ingestion jobs.

Design notes
- IDs are UUID strings so the same schema runs on PostgreSQL (target) and SQLite (tests).
- ``checksum`` (SHA-256 of raw bytes) is UNIQUE: the database itself enforces duplicate
  detection, so two concurrent uploads of the same file cannot both succeed.
- ``document_sections`` stores structure-preserving text units (one row per section per
  page). Phase 2 builds token-aware chunks + embeddings from these rows.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any

import numpy as np
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from enterprisemind.db.base import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(UTC)


class IngestionStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class AccessLevel(StrEnum):
    """Ordered from least to most restricted. Enforcement arrives with RBAC (Phase 8),
    but the label is captured at ingestion so no document is ever stored unlabelled."""

    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"


_STATUS_VALUES = ", ".join(f"'{s.value}'" for s in IngestionStatus)
_ACCESS_VALUES = ", ".join(f"'{a.value}'" for a in AccessLevel)


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(f"status IN ({_STATUS_VALUES})", name="ck_documents_status"),
        CheckConstraint(f"access_level IN ({_ACCESS_VALUES})", name="ck_documents_access_level"),
        Index("ix_documents_department_access", "department", "access_level"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    external_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    source_filename: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    file_type: Mapped[str] = mapped_column(String(10))
    size_bytes: Mapped[int] = mapped_column(Integer)
    checksum_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    department: Mapped[str] = mapped_column(String(64), index=True)
    access_level: Mapped[str] = mapped_column(String(20), default=AccessLevel.INTERNAL.value)
    version: Mapped[str] = mapped_column(String(32), default="1.0")
    doc_created_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    doc_updated_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default=IngestionStatus.PENDING.value, index=True
    )
    # "active" or "superseded": superseded versions stay searchable for audit but are
    # excluded from retrieval by default so outdated policies are not served as current.
    lifecycle_status: Mapped[str] = mapped_column(
        String(20), default="active", server_default="active", index=True
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section_count: Mapped[int] = mapped_column(Integer, default=0)
    char_count: Mapped[int] = mapped_column(Integer, default=0)
    token_count: Mapped[int] = mapped_column(Integer, default=0)
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    sections: Mapped[list[DocumentSection]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="DocumentSection.ordinal",
    )
    jobs: Mapped[list[IngestionJob]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="IngestionJob.created_at"
    )


class DocumentSection(Base):
    __tablename__ = "document_sections"
    __table_args__ = (Index("ix_sections_document_ordinal", "document_id", "ordinal", unique=True),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE")
    )
    ordinal: Mapped[int] = mapped_column(Integer)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section_heading: Mapped[str | None] = mapped_column(String(300), nullable=True)
    heading_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    heading_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text)
    char_count: Mapped[int] = mapped_column(Integer)
    token_count: Mapped[int] = mapped_column(Integer)
    sentence_count: Mapped[int] = mapped_column(Integer)

    document: Mapped[Document] = relationship(back_populates="sections")


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"
    __table_args__ = (
        CheckConstraint(f"status IN ({_STATUS_VALUES})", name="ck_ingestion_jobs_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default=IngestionStatus.PENDING.value)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Per-step timings in milliseconds, e.g. {"parse": 12.3, "clean": 1.1, ...}
    step_timings_ms: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    document: Mapped[Document] = relationship(back_populates="jobs")


class EmbeddingVector(TypeDecorator):
    """pgvector ``vector`` on PostgreSQL; a JSON array elsewhere (SQLite unit tests).

    The column is declared without a fixed dimension so several retrieval indexes (e.g.
    different chunking configs or a new embedding model) can coexist during a controlled
    re-index. Each chunk belongs to exactly one ``retrieval_indexes`` row whose model and
    dimension are fixed, and every query filters by index, so vectors from different
    models are never compared.
    """

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            from pgvector.sqlalchemy import VECTOR

            return dialect.type_descriptor(VECTOR())
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return [float(x) for x in value]

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return np.asarray(value, dtype=np.float32)


class RetrievalIndex(Base):
    """One embedding space: (embedding model, chunking config). Exactly one may be active."""

    __tablename__ = "retrieval_indexes"
    __table_args__ = (
        CheckConstraint(
            "status IN ('building', 'ready', 'failed')", name="ck_retrieval_indexes_status"
        ),
        # At most one active index, enforced by the database (partial unique index).
        Index(
            "uq_one_active_index",
            "is_active",
            unique=True,
            postgresql_where=text("is_active"),
            sqlite_where=text("is_active"),
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    embedding_model: Mapped[str] = mapped_column(String(200))
    dimension: Mapped[int] = mapped_column(Integer)
    tokenizer: Mapped[str] = mapped_column(String(200))
    chunk_strategy: Mapped[str] = mapped_column(String(20))
    chunk_size: Mapped[int] = mapped_column(Integer)
    chunk_overlap: Mapped[int] = mapped_column(Integer)
    prepend_context: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(20), default="building")
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    document_count: Mapped[int] = mapped_column(Integer, default=0)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    truncated_chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    build_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("index_id", "document_id", "chunk_index", name="uq_chunk_position"),
        Index("ix_chunks_index_document", "index_id", "document_id"),
        # Full-text GIN index (migration 0003); created on PostgreSQL only.
        Index(
            "ix_chunks_fts",
            text(
                "to_tsvector('english', "
                "coalesce(document_chunks.context, '') || ' ' || document_chunks.content)"
            ),
            postgresql_using="gin",
        ).ddl_if(dialect="postgresql"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    index_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("retrieval_indexes.id", ondelete="CASCADE")
    )
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="CASCADE")
    )
    chunk_index: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    context: Mapped[str] = mapped_column(String(1000), default="")
    section_ordinals: Mapped[list[int]] = mapped_column(JSON, default=list)
    heading_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    page_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content_tokens: Mapped[int] = mapped_column(Integer)
    embed_tokens: Mapped[int] = mapped_column(Integer)
    truncated: Mapped[bool] = mapped_column(Boolean, default=False)
    embedding: Mapped[np.ndarray] = mapped_column(EmbeddingVector)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


# Phase 6, 8 and 10 tables live in their own modules; importing them registers them on
# Base.metadata (employees/leave/tickets/agent runs; accounts/audit log/approvals; traces).
from enterprisemind.db import enterprise_models, ops_models, security_models  # noqa: E402, F401
