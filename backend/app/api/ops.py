"""Operational metrics and request traces (Phase 10). System administrators only.

Traces hold timings, token counts and identifiers, never message, answer or document text.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from starlette.concurrency import run_in_threadpool

from app.deps import get_state, require
from app.state import AppState
from enterprisemind.security.accounts import Principal

router = APIRouter(prefix="/api/v1/ops", tags=["ops"])
Operator = Depends(require("ops:read"))


@router.get("/metrics")
async def ops_metrics(
    hours: float = Query(24, gt=0, le=24 * 30, description="window, ending now"),
    principal: Principal = Operator,
    state: AppState = Depends(get_state),
) -> dict:
    """Latency percentiles per endpoint and per stage, LLM calls and tokens per model, error
    rates and outcomes (RAG abstentions, agent statuses) over the window."""
    since = datetime.now(UTC) - timedelta(hours=hours)
    return await run_in_threadpool(state.traces.metrics, since)


@router.get("/traces")
async def ops_traces(
    limit: int = Query(50, ge=1, le=500),
    hours: float | None = Query(None, gt=0, le=24 * 30),
    endpoint: str | None = Query(None, max_length=128, description="route template"),
    errors: bool = Query(False, description="only 5xx"),
    principal: Principal = Operator,
    state: AppState = Depends(get_state),
) -> list[dict]:
    since = datetime.now(UTC) - timedelta(hours=hours) if hours else None
    return await run_in_threadpool(
        lambda: state.traces.list(limit=limit, since=since, endpoint=endpoint, only_errors=errors)
    )


@router.get("/traces/{trace_id}")
async def ops_trace(
    trace_id: str = Path(..., min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$"),
    principal: Principal = Operator,
    state: AppState = Depends(get_state),
) -> dict:
    t = await run_in_threadpool(state.traces.get, trace_id)
    if t is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail={"code": "not_found", "message": "No such trace."}
        )
    return t
