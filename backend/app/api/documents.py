"""Document management endpoints (Phase 1; RBAC since Phase 8).

Reading (list, detail, status) returns only documents the caller's role may read; others
answer 404 exactly like missing ones. Upload, delete and reindex need ``documents:manage``
(system administrators).
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.deps import client_ip, get_session, get_state, require
from app.schemas.documents import (
    DocumentDetailOut,
    DocumentListOut,
    DocumentOut,
    JobOut,
    ReindexOut,
    SectionOut,
    StatusOut,
    UploadOut,
)
from app.state import AppState
from enterprisemind.db.models import AccessLevel, Document, IngestionJob, IngestionStatus
from enterprisemind.ingestion.errors import ValidationError
from enterprisemind.ingestion.pipeline import DocumentMetadataIn
from enterprisemind.retrieval.indexing import IndexError_
from enterprisemind.security.accounts import Principal
from enterprisemind.security.rbac import DOCUMENT_GRANTS, can_read_document

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])
Reader = Depends(require("documents:read"))
Manager = Depends(require("documents:manage"))


def _readable(role: str):
    """SQL condition: the document matches one of the role's grants."""
    from sqlalchemy import and_, false, or_, true

    return or_(false(), *(
        and_(Document.access_level.in_(sorted(levels)),
             Document.department.in_(sorted(depts)) if depts else true())
        for levels, depts in DOCUMENT_GRANTS.get(role, ())
    ))  # fmt: skip


_VALIDATION_STATUS = {
    "file_too_large": status.HTTP_413_CONTENT_TOO_LARGE,
    "unsupported_type": status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
    "content_type_mismatch": status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
    "unsupported_encoding": status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
}


async def _read_limited(upload: UploadFile, max_bytes: int) -> bytes:
    """Read at most max_bytes + 1 so an oversized upload is rejected without buffering it all."""
    chunks: list[bytes] = []
    size = 0
    while chunk := await upload.read(1024 * 1024):
        size += len(chunk)
        if size > max_bytes:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE,
                detail={"code": "file_too_large", "message": f"File exceeds {max_bytes} bytes."},
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post(
    "/upload",
    response_model=UploadOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"description": "Duplicate: identical content already ingested"},
        413: {},
        415: {},
        422: {},
    },
)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    title: str | None = Form(None, max_length=300),
    department: str = Form("general", min_length=1, max_length=64),
    access_level: AccessLevel = Form(AccessLevel.INTERNAL),
    version: str = Form("1.0", max_length=32),
    created_on: date | None = Form(None),
    updated_on: date | None = Form(None),
    lifecycle_status: Literal["active", "superseded"] = Form("active"),
    principal: Principal = Manager,
    state: AppState = Depends(get_state),
):
    data = await _read_limited(file, state.settings.max_upload_bytes)
    meta = DocumentMetadataIn(
        title=title,
        department=department,
        access_level=access_level,
        version=version,
        created_on=created_on,
        updated_on=updated_on,
        lifecycle_status=lifecycle_status,
    )
    try:
        # Parsing is CPU-bound: run it in the threadpool so the event loop stays responsive.
        result = await run_in_threadpool(
            state.ingestion.ingest_bytes, data, file.filename or "", meta
        )
    except ValidationError as exc:
        raise HTTPException(
            _VALIDATION_STATUS.get(exc.code, status.HTTP_422_UNPROCESSABLE_CONTENT),
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
    body = UploadOut(
        document_id=result.document_id,
        status=result.status,
        duplicate=result.duplicate,
        error=result.error,
        section_count=result.section_count,
        token_count=result.token_count,
        timings_ms=result.timings_ms,
    )
    state.audit.record("document.upload", "success" if result.status == "completed" else "failure",
                       principal, resource_type="document", resource_id=result.document_id,
                       client_ip=client_ip(request),
                       details={"access_level": access_level.value, "department": department,
                                "duplicate": result.duplicate})  # fmt: skip
    if result.duplicate:
        return JSONResponse(body.model_dump(), status_code=status.HTTP_200_OK)
    if result.status == "completed" and state.settings.auto_index_on_upload:
        # Index into the active retrieval index (no-op if none exists yet). An indexing
        # failure does not undo a successful ingestion; it is reported and can be retried
        # with POST /documents/{id}/reindex.
        try:
            body.indexed_chunks = await run_in_threadpool(
                state.indexing.index_document, result.document_id
            )
        except IndexError_ as exc:
            body.index_error = str(exc)
    return body


@router.get("", response_model=DocumentListOut)
def list_documents(
    department: str | None = None,
    access_level: AccessLevel | None = None,
    status_filter: IngestionStatus | None = Query(None, alias="status"),
    q: str | None = Query(None, max_length=200, description="Case-insensitive title filter"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    principal: Principal = Reader,
    session: Session = Depends(get_session),
) -> DocumentListOut:
    stmt = select(Document).where(_readable(principal.role))
    if department:
        stmt = stmt.where(Document.department == department.lower())
    if access_level:
        stmt = stmt.where(Document.access_level == access_level.value)
    if status_filter:
        stmt = stmt.where(Document.status == status_filter.value)
    if q:
        stmt = stmt.where(func.lower(Document.title).contains(q.lower()))
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        stmt.order_by(Document.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return DocumentListOut(
        items=[DocumentOut.model_validate(r) for r in rows], total=total, limit=limit, offset=offset
    )


def _get_or_404(session: Session, document_id: str, principal: Principal) -> Document:
    doc = session.get(Document, document_id)
    if doc is None or not can_read_document(principal.role, doc.access_level, doc.department):
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found", "message": "Document not found."},
        )
    return doc


@router.get("/{document_id}", response_model=DocumentDetailOut)
def get_document(
    document_id: str,
    include_sections: bool = False,
    principal: Principal = Reader,
    session: Session = Depends(get_session),
) -> DocumentDetailOut:
    doc = _get_or_404(session, document_id, principal)
    out = DocumentDetailOut.model_validate(doc, from_attributes=True)
    out.sections = (
        [SectionOut.model_validate(s) for s in doc.sections] if include_sections else None
    )
    return out


@router.get("/{document_id}/status", response_model=StatusOut)
def get_status(
    document_id: str, principal: Principal = Reader, session: Session = Depends(get_session)
) -> StatusOut:
    doc = _get_or_404(session, document_id, principal)
    job = session.scalars(
        select(IngestionJob)
        .where(IngestionJob.document_id == doc.id)
        .order_by(IngestionJob.created_at.desc())
        .limit(1)
    ).first()
    return StatusOut(
        document_id=doc.id,
        status=doc.status,
        error=doc.error,
        latest_job=JobOut.model_validate(job) if job else None,
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: str,
    request: Request,
    principal: Principal = Manager,
    state: AppState = Depends(get_state),
) -> None:
    if not state.ingestion.delete_document(document_id):
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found", "message": "Document not found."},
        )
    state.audit.record("document.delete", "success", principal, resource_type="document",
                       resource_id=document_id, client_ip=client_ip(request))  # fmt: skip


@router.post("/{document_id}/reindex", response_model=ReindexOut)
async def reindex_document(
    document_id: str,
    index: str | None = Query(None, description="Index name; defaults to the active index"),
    principal: Principal = Manager,
    state: AppState = Depends(get_state),
    session: Session = Depends(get_session),
) -> ReindexOut:
    """Re-chunk and re-embed one document (e.g. after a parser fix). Idempotent: the
    document's old chunks in that index are replaced in the same transaction."""
    _get_or_404(session, document_id, principal)
    idx = index or getattr(state.indexing.active_index(session), "name", None)
    if idx is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "index_unavailable", "message": "No active index"},
        )
    try:
        n = await run_in_threadpool(state.indexing.index_document, document_id, idx)
    except IndexError_ as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail={"code": "index_unavailable", "message": str(exc)}
        ) from exc
    return ReindexOut(document_id=document_id, index=idx, chunks=n)
