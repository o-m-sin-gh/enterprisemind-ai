"""Ingestion pipeline orchestration.

Steps (each timed and recorded on the IngestionJob):
  validate -> checksum -> duplicate check -> create records (pending) -> store file
  -> parse (processing) -> clean -> structure -> count tokens/sentences -> persist (completed)

Failure semantics
- Validation problems raise ``ValidationError`` and create *no* records (HTTP 4xx).
- Parse/extraction problems are recorded: document + job are marked ``failed`` with a stable
  error code, so the knowledge-base UI can show which files need attention.
- Unexpected exceptions are also recorded as ``failed`` with only the exception type (no
  stack traces or document content leak into the database or API).
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.config import Settings, load_yaml_config
from enterprisemind.db.models import (
    AccessLevel,
    Document,
    DocumentSection,
    IngestionJob,
    IngestionStatus,
)
from enterprisemind.ingestion.cleaner import split_sentences
from enterprisemind.ingestion.errors import IngestionError
from enterprisemind.ingestion.parser import ParserOptions, parse_document
from enterprisemind.ingestion.structure import build_sections
from enterprisemind.ingestion.tokens import TokenCounter, get_token_counter
from enterprisemind.ingestion.validation import sha256_hex, validate_upload

logger = logging.getLogger(__name__)


@dataclass
class DocumentMetadataIn:
    title: str | None = None
    department: str = "general"
    access_level: AccessLevel = AccessLevel.INTERNAL
    version: str = "1.0"
    created_on: date | None = None
    updated_on: date | None = None
    external_id: str | None = None
    lifecycle_status: str = "active"  # "active" | "superseded"
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class IngestResult:
    document_id: str
    status: str
    duplicate: bool = False
    error: str | None = None
    section_count: int = 0
    token_count: int = 0
    timings_ms: dict[str, float] = field(default_factory=dict)


class _Timer:
    def __init__(self) -> None:
        self.timings: dict[str, float] = {}

    def step(self, name: str):
        timer = self

        class _Ctx:
            def __enter__(self_inner):
                self_inner.t0 = time.perf_counter()

            def __exit__(self_inner, *exc):
                timer.timings[name] = round((time.perf_counter() - self_inner.t0) * 1000, 3)
                return False

        return _Ctx()


class IngestionService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        settings: Settings,
        token_counter: TokenCounter | None = None,
        config: dict[str, Any] | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.settings = settings
        self.config = (
            config if config is not None else load_yaml_config(settings.ingestion_config_path)
        )
        self.parser_options = ParserOptions.from_config(self.config)
        self.token_counter = token_counter or get_token_counter(
            self.config.get("tokenizer", {}).get("kind", "regex")
        )
        self.storage_dir = Path(settings.storage_dir)

    # ------------------------------------------------------------------ public API
    def ingest_bytes(
        self, data: bytes, filename: str, meta: DocumentMetadataIn | None = None
    ) -> IngestResult:
        meta = meta or DocumentMetadataIn()
        timer = _Timer()
        with timer.step("validate"):
            ext = validate_upload(
                filename,
                data,
                allowed_extensions=self.settings.allowed_extensions,
                max_bytes=self.settings.max_upload_bytes,
            )
        with timer.step("checksum"):
            checksum = sha256_hex(data)

        with self.session_factory() as session:
            existing = session.scalar(select(Document).where(Document.checksum_sha256 == checksum))
            if existing is not None:
                logger.info("duplicate upload", extra={"fields": {"document_id": existing.id}})
                return IngestResult(existing.id, existing.status, duplicate=True)

            doc = Document(
                external_id=meta.external_id,
                title=(meta.title or Path(filename.replace("\\", "/")).stem)[:300],
                source_filename=Path(filename.replace("\\", "/")).name[:255],
                file_type=ext.lstrip("."),
                size_bytes=len(data),
                checksum_sha256=checksum,
                department=meta.department.strip().lower() or "general",
                access_level=AccessLevel(meta.access_level).value,
                version=meta.version,
                doc_created_on=meta.created_on,
                doc_updated_on=meta.updated_on,
                status=IngestionStatus.PENDING.value,
                lifecycle_status=meta.lifecycle_status,
                extra_metadata=dict(meta.extra),
            )
            job = IngestionJob(document=doc, status=IngestionStatus.PENDING.value)
            session.add_all([doc, job])
            try:
                session.commit()
            except IntegrityError:
                # A concurrent upload of the same bytes won the UNIQUE(checksum) race.
                session.rollback()
                winner = session.scalar(
                    select(Document).where(Document.checksum_sha256 == checksum)
                )
                if winner is None:
                    raise
                return IngestResult(winner.id, winner.status, duplicate=True)

            return self._process(session, doc, job, data, ext, meta, timer)

    def delete_document(self, document_id: str) -> bool:
        with self.session_factory() as session:
            doc = session.get(Document, document_id)
            if doc is None:
                return False
            stored = doc.stored_path
            session.delete(doc)
            session.commit()
        if stored:
            Path(stored).unlink(missing_ok=True)
        return True

    # ------------------------------------------------------------------ internals
    def _store_file(self, doc_id: str, ext: str, data: bytes) -> Path:
        # Server-generated name only: the user's filename can never cause path traversal.
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        path = self.storage_dir / f"{doc_id}{ext}"
        path.write_bytes(data)
        return path

    def _process(
        self,
        session: Session,
        doc: Document,
        job: IngestionJob,
        data: bytes,
        ext: str,
        meta: DocumentMetadataIn,
        timer: _Timer,
    ) -> IngestResult:
        doc.status = job.status = IngestionStatus.PROCESSING.value
        job.started_at = datetime.now(UTC)
        session.commit()
        try:
            with timer.step("store_file"):
                doc.stored_path = str(self._store_file(doc.id, ext, data))
            with timer.step("parse_and_clean"):
                parsed = parse_document(data, ext, self.parser_options)
            with timer.step("structure"):
                sections = build_sections(parsed.blocks)
            if not sections:
                raise IngestionError(
                    "No text could be extracted from this document.", code="no_text_extracted"
                )

            with timer.step("annotate"):
                rows: list[DocumentSection] = []
                for i, sec in enumerate(sections):
                    rows.append(
                        DocumentSection(
                            ordinal=i,
                            page_number=sec.page_number,
                            section_heading=sec.heading[:300] if sec.heading else None,
                            heading_path=sec.heading_path[:1000] if sec.heading_path else None,
                            heading_level=sec.level,
                            text=sec.text,
                            char_count=len(sec.text),
                            token_count=self.token_counter.count(sec.text),
                            sentence_count=len(split_sentences(sec.text)),
                        )
                    )
            with timer.step("persist"):
                doc.sections = rows
                doc.section_count = len(rows)
                doc.char_count = sum(r.char_count for r in rows)
                doc.token_count = sum(r.token_count for r in rows)
                doc.page_count = parsed.page_count
                if not meta.title:
                    doc.title = (
                        parsed.metadata.get("pdf_title")
                        or next((b.text for b in parsed.blocks if b.kind == "heading"), None)
                        or doc.title
                    )[:300]
                doc.extra_metadata = {
                    **doc.extra_metadata,
                    "parser": parsed.metadata,
                    "removed_header_footer_lines": parsed.removed_edge_lines,
                    "tokenizer": self.token_counter.name,
                    "ingestion_config_version": self.config.get("version"),
                }
                doc.status = job.status = IngestionStatus.COMPLETED.value
                doc.error = job.error = None
                job.finished_at = datetime.now(UTC)
                job.step_timings_ms = dict(timer.timings)
                session.commit()
            logger.info(
                "document ingested",
                extra={
                    "fields": {
                        "document_id": doc.id,
                        "sections": doc.section_count,
                        "timings_ms": timer.timings,
                    }
                },
            )
            return IngestResult(
                doc.id,
                doc.status,
                section_count=doc.section_count,
                token_count=doc.token_count,
                timings_ms=dict(timer.timings),
            )
        except IngestionError as exc:
            return self._fail(session, doc, job, f"{exc.code}: {exc}", timer)
        except Exception as exc:  # noqa: BLE001 - recorded, never swallowed silently
            logger.exception(
                "unexpected ingestion failure", extra={"fields": {"document_id": doc.id}}
            )
            return self._fail(session, doc, job, f"internal_error: {type(exc).__name__}", timer)

    def _fail(
        self, session: Session, doc: Document, job: IngestionJob, error: str, timer: _Timer
    ) -> IngestResult:
        session.rollback()
        doc = session.get(Document, doc.id)
        job = session.get(IngestionJob, job.id)
        assert doc is not None and job is not None
        doc.status = job.status = IngestionStatus.FAILED.value
        doc.error = job.error = error
        job.finished_at = datetime.now(UTC)
        job.step_timings_ms = dict(timer.timings)
        session.commit()
        logger.warning(
            "ingestion failed", extra={"fields": {"document_id": doc.id, "error": error}}
        )
        return IngestResult(doc.id, doc.status, error=error, timings_ms=dict(timer.timings))
