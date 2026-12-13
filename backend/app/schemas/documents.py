from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class SectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ordinal: int
    page_number: int | None
    section_heading: str | None
    heading_path: str | None
    heading_level: int | None
    text: str
    char_count: int
    token_count: int
    sentence_count: int


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    external_id: str | None
    title: str
    source_filename: str
    file_type: str
    size_bytes: int
    checksum_sha256: str
    department: str
    access_level: str
    version: str
    doc_created_on: date | None
    doc_updated_on: date | None
    status: str
    lifecycle_status: str
    error: str | None
    page_count: int | None
    section_count: int
    char_count: int
    token_count: int
    extra_metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class DocumentDetailOut(DocumentOut):
    sections: list[SectionOut] | None = None


class DocumentListOut(BaseModel):
    items: list[DocumentOut]
    total: int
    limit: int
    offset: int


class UploadOut(BaseModel):
    document_id: str
    status: str
    duplicate: bool
    error: str | None = None
    indexed_chunks: int | None = None
    index_error: str | None = None
    section_count: int
    token_count: int
    timings_ms: dict[str, float]


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: str
    error: str | None
    step_timings_ms: dict[str, float]
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class StatusOut(BaseModel):
    document_id: str
    status: str
    error: str | None
    latest_job: JobOut | None


class ReindexOut(BaseModel):
    document_id: str
    index: str
    chunks: int


class ErrorOut(BaseModel):
    code: str
    message: str
    request_id: str | None = None
