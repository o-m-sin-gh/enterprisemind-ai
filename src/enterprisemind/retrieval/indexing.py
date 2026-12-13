"""Build and maintain retrieval indexes (chunk -> embed -> store).

Controlled re-indexing: a new embedding model or chunking config always gets a NEW index
(name), built while the old one keeps serving, then switched with ``activate``. Vectors of
different models never share an index, so they are never compared with each other.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.db.models import (
    Document,
    DocumentChunk,
    DocumentSection,
    IngestionStatus,
    RetrievalIndex,
)
from enterprisemind.embeddings.encoder import Encoder
from enterprisemind.ingestion.chunker import ChunkingConfig, SectionInput, chunk_document

logger = logging.getLogger(__name__)


class IndexError_(Exception):
    """Index missing, not ready, or incompatible with the configured encoder."""


@dataclass
class BuildStats:
    index_name: str
    documents: int
    chunks: int
    truncated_chunks: int
    chunk_seconds: float
    embed_seconds: float
    total_seconds: float


class IndexingService:
    def __init__(
        self, session_factory: sessionmaker[Session], encoder: Encoder, batch_size: int = 32
    ) -> None:
        self.session_factory = session_factory
        self.encoder = encoder
        self.batch_size = batch_size

    # ------------------------------------------------------------------ index lifecycle
    def create_index(self, name: str, config: ChunkingConfig) -> RetrievalIndex:
        with self.session_factory() as s:
            if s.scalar(select(RetrievalIndex).where(RetrievalIndex.name == name)):
                raise IndexError_(f"Index '{name}' already exists")
            idx = RetrievalIndex(
                name=name,
                embedding_model=self.encoder.model_id,
                dimension=self.encoder.dimension,
                tokenizer=self.encoder.span_tokenizer().name,
                chunk_strategy=config.strategy,
                chunk_size=config.chunk_size,
                chunk_overlap=config.chunk_overlap,
                prepend_context=config.prepend_context,
                status="building",
                is_active=False,
            )
            s.add(idx)
            s.commit()
            return idx

    def activate(self, name: str) -> None:
        with self.session_factory() as s:
            idx = self._get(s, name)
            if idx.status != "ready":
                raise IndexError_(f"Index '{name}' is not ready (status={idx.status})")
            s.execute(update(RetrievalIndex).values(is_active=False))
            s.flush()
            idx.is_active = True
            s.commit()

    def active_index(self, session: Session) -> RetrievalIndex | None:
        return session.scalar(select(RetrievalIndex).where(RetrievalIndex.is_active.is_(True)))

    def check_compatible(self, idx: RetrievalIndex) -> None:
        if idx.embedding_model != self.encoder.model_id or idx.dimension != self.encoder.dimension:
            raise IndexError_(
                f"Index '{idx.name}' was built with {idx.embedding_model} ({idx.dimension}-d) "
                f"but the configured encoder is {self.encoder.model_id} "
                f"({self.encoder.dimension}-d). Build a new index and activate it."
            )

    @staticmethod
    def _get(session: Session, name: str) -> RetrievalIndex:
        idx = session.scalar(select(RetrievalIndex).where(RetrievalIndex.name == name))
        if idx is None:
            raise IndexError_(f"Index '{name}' not found")
        return idx

    @staticmethod
    def config_of(idx: RetrievalIndex) -> ChunkingConfig:
        return ChunkingConfig(
            idx.chunk_strategy, idx.chunk_size, idx.chunk_overlap, idx.prepend_context
        )

    # ------------------------------------------------------------------ indexing
    def _chunk(self, session: Session, idx: RetrievalIndex, doc: Document):
        rows = session.scalars(
            select(DocumentSection)
            .where(DocumentSection.document_id == doc.id)
            .order_by(DocumentSection.ordinal)
        ).all()
        sections = [
            SectionInput(r.ordinal, r.text, r.section_heading, r.heading_path, r.page_number)
            for r in rows
        ]
        return chunk_document(
            doc.title, sections, self.config_of(idx), self.encoder.span_tokenizer()
        )

    def _store(self, session: Session, idx: RetrievalIndex, doc: Document, chunks) -> int:
        session.execute(
            delete(DocumentChunk).where(
                DocumentChunk.index_id == idx.id, DocumentChunk.document_id == doc.id
            )
        )
        if not chunks:
            return 0
        vectors = self.encoder.encode([c.embed_text for c in chunks], self.batch_size)
        truncated = 0
        for c, vec in zip(chunks, vectors, strict=True):
            is_trunc = c.embed_tokens > self.encoder.max_tokens
            truncated += is_trunc
            session.add(
                DocumentChunk(
                    index_id=idx.id,
                    document_id=doc.id,
                    chunk_index=c.index,
                    content=c.text,
                    context=c.context[:1000],
                    section_ordinals=c.section_ordinals,
                    heading_path=(c.heading_path or None) and c.heading_path[:1000],
                    page_start=c.page_start,
                    page_end=c.page_end,
                    content_tokens=c.content_tokens,
                    embed_tokens=c.embed_tokens,
                    truncated=bool(is_trunc),
                    embedding=vec,
                )
            )
        return truncated

    def index_document(self, document_id: str, index_name: str | None = None) -> int:
        """(Re)index one completed document into the given or active index. Returns chunks."""
        with self.session_factory() as s:
            idx = self._get(s, index_name) if index_name else self.active_index(s)
            if idx is None:
                return 0
            self.check_compatible(idx)
            doc = s.get(Document, document_id)
            if doc is None or doc.status != IngestionStatus.COMPLETED.value:
                raise IndexError_("Only successfully ingested documents can be indexed")
            chunks = self._chunk(s, idx, doc)
            self._store(s, idx, doc, chunks)
            s.flush()
            self._refresh_counts(s, idx)
            s.commit()
            return len(chunks)

    def _refresh_counts(self, s: Session, idx: RetrievalIndex) -> None:
        rows = s.execute(
            select(DocumentChunk.document_id, DocumentChunk.truncated).where(
                DocumentChunk.index_id == idx.id
            )
        ).all()
        idx.chunk_count = len(rows)
        idx.document_count = len({r[0] for r in rows})
        idx.truncated_chunk_count = sum(1 for r in rows if r[1])

    def build(self, name: str, config: ChunkingConfig, activate: bool = False) -> BuildStats:
        """Create an index and fill it with every completed document."""
        self.create_index(name, config)
        t0 = time.perf_counter()
        chunk_s = embed_s = 0.0
        try:
            with self.session_factory() as s:
                idx = self._get(s, name)
                docs = s.scalars(
                    select(Document)
                    .where(Document.status == IngestionStatus.COMPLETED.value)
                    .order_by(Document.created_at)
                ).all()
                for doc in docs:
                    t = time.perf_counter()
                    chunks = self._chunk(s, idx, doc)
                    chunk_s += time.perf_counter() - t
                    t = time.perf_counter()
                    self._store(s, idx, doc, chunks)
                    embed_s += time.perf_counter() - t
                s.flush()
                self._refresh_counts(s, idx)
                idx.status = "ready"
                idx.build_seconds = round(time.perf_counter() - t0, 3)
                s.commit()
                stats = BuildStats(
                    name,
                    idx.document_count,
                    idx.chunk_count,
                    idx.truncated_chunk_count,
                    round(chunk_s, 3),
                    round(embed_s, 3),
                    idx.build_seconds,
                )
        except Exception as exc:
            with self.session_factory() as s:
                idx = self._get(s, name)
                idx.status, idx.error = "failed", type(exc).__name__
                s.commit()
            raise
        if activate:
            self.activate(name)
        logger.info("index built", extra={"fields": stats.__dict__})
        return stats
