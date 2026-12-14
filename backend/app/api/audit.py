"""Audit log, read-only (Phase 8). System administrators only."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from starlette.concurrency import run_in_threadpool

from app.deps import get_state, require
from app.schemas.security import AuditEventOut
from app.state import AppState
from enterprisemind.security.accounts import Principal

router = APIRouter(prefix="/api/v1", tags=["audit"])
Auditor = Depends(require("audit:read"))


@router.get("/audit", response_model=list[AuditEventOut])
async def audit_events(
    actor_id: str | None = Query(None, pattern=r"^EMP-\d{3}$"),
    action: str | None = Query(None, max_length=48, description="prefix, e.g. auth."),
    outcome: str | None = Query(None, pattern="^(success|failure|denied)$"),
    since: datetime | None = None,
    limit: int = Query(100, ge=1, le=500),
    principal: Principal = Auditor,
    state: AppState = Depends(get_state),
) -> list[AuditEventOut]:
    rows = await run_in_threadpool(
        lambda: state.audit.query(actor_id=actor_id, action=action, outcome=outcome,
                                  since=since, limit=limit)
    )  # fmt: skip
    return [AuditEventOut(**r) for r in rows]
