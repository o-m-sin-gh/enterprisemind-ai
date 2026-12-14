"""Headline metrics from the committed evaluation reports (dashboard, Phase 9)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.deps import get_state, require
from app.state import AppState
from enterprisemind.evaluation.summary import build_summary
from enterprisemind.security.accounts import Principal

router = APIRouter(prefix="/api/v1", tags=["reports"])
Reader = Depends(require("assistant:use"))


@router.get("/reports/summary")
def reports_summary(principal: Principal = Reader, state: AppState = Depends(get_state)) -> dict:
    """Read-only: numbers come from files under ``EM_REPORTS_DIR`` written by the evaluation
    scripts. Each block names its source file; missing files are listed, not invented."""
    return build_summary(state.settings.reports_dir)
