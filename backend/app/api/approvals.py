"""Human approval endpoints (Phase 8).

* ``/approvals``: the employee confirms or rejects changes the assistant proposed for them.
* ``/leave-requests/review``: managers decide their direct reports' leave; HR managers
  anyone's (never their own).
* ``/it/access-requests``: IT admins decide access tickets (never their own).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from starlette.concurrency import run_in_threadpool

from app.deps import deny, get_principal, get_state, require
from app.schemas.security import ApprovalOut, DecisionIn
from app.state import AppState
from enterprisemind.agents.approvals import ApprovalError
from enterprisemind.agents.tools import run_tool
from enterprisemind.enterprise.errors import ServiceError
from enterprisemind.security.accounts import Principal
from enterprisemind.security.rbac import has_permission

router = APIRouter(prefix="/api/v1", tags=["approvals"])
ITAdmin = Depends(require("tickets:approve_access"))

_CODES = {"not_found": 404, "not_pending": 409, "expired": 410, "integrity": 409}


@router.get("/approvals", response_model=list[ApprovalOut])
async def list_approvals(
    status_: str | None = Query(None, alias="status", pattern="^(pending|executed|failed|"
                                "rejected|expired)$"),
    principal: Principal = Depends(get_principal),
    state: AppState = Depends(get_state),
) -> list[ApprovalOut]:  # fmt: skip
    rows = await run_in_threadpool(state.approvals.list, principal.employee_id, status_)
    return [ApprovalOut(**r) for r in rows]


async def _decide(approval_id: str, approve: bool, principal: Principal, state: AppState):
    def executor(tool: str, args: dict):
        # The real tool, validated again; identity from the token, never from the request.
        return run_tool("all", tool, args, state.tool_context(principal.employee_id))

    try:
        row = await run_in_threadpool(
            state.approvals.decide, approval_id, principal.employee_id, approve, executor
        )
    except ApprovalError as exc:
        raise HTTPException(
            _CODES.get(exc.code, 400), detail={"code": exc.code, "message": exc.message}
        ) from exc
    return ApprovalOut(**row)


@router.post("/approvals/{approval_id}/approve", response_model=ApprovalOut)
async def approve(
    approval_id: str,
    principal: Principal = Depends(get_principal),
    state: AppState = Depends(get_state),
) -> ApprovalOut:
    """Executes exactly the stored request. If a business rule now fails (for example the
    balance changed), the approval ends as ``failed`` with the reason and nothing changes."""
    return await _decide(approval_id, True, principal, state)


@router.post("/approvals/{approval_id}/reject", response_model=ApprovalOut)
async def reject(
    approval_id: str,
    principal: Principal = Depends(get_principal),
    state: AppState = Depends(get_state),
) -> ApprovalOut:
    return await _decide(approval_id, False, principal, state)


# ----------------------------------------------------------------------- leave reviews
@router.get("/leave-requests/review")
async def leave_to_review(
    status_: str | None = Query("pending", alias="status",
                                pattern="^(pending|approved|rejected|cancelled)$"),
    principal: Principal = Depends(get_principal),
    state: AppState = Depends(get_state),
) -> dict:  # fmt: skip
    """Direct reports' requests (managers) or all requests (HR managers)."""
    svc = await run_in_threadpool(state.agents)
    review_all = has_permission(principal.role, "leave:review_all")
    return await run_in_threadpool(svc.hr.team_requests, principal.employee_id, review_all, status_)


@router.post("/leave-requests/{request_id}/decision")
async def decide_leave(
    request_id: str,
    body: DecisionIn,
    request: Request,
    principal: Principal = Depends(get_principal),
    state: AppState = Depends(get_state),
) -> dict:
    svc = await run_in_threadpool(state.agents)
    review_all = has_permission(principal.role, "leave:review_all")
    try:
        out = await run_in_threadpool(
            svc.hr.decide_leave, principal.employee_id, request_id, body.approve, review_all
        )
    except ServiceError as exc:
        if exc.code == "not_found":
            state.audit.record("leave.decision", "denied", principal, resource_type="leave",
                               resource_id=request_id)  # fmt: skip
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, detail={"code": exc.code, "message": exc.message}
            ) from exc
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail={"code": exc.code, "message": exc.message}
        ) from exc
    state.audit.record("leave.decision", "success", principal, resource_type="leave",
                       resource_id=request_id,
                       details={"decision": out["status"],
                                "employee_id": out["employee_id"]})  # fmt: skip
    return out


# ------------------------------------------------------------------ IT access approvals
@router.get("/it/access-requests")
async def access_requests(
    principal: Principal = ITAdmin,
    state: AppState = Depends(get_state),
) -> dict:
    svc = await run_in_threadpool(state.agents)
    return await run_in_threadpool(svc.it.access_queue, principal.employee_id)


@router.post("/it/access-requests/{ticket_id}/decision")
async def decide_access(
    ticket_id: str,
    body: DecisionIn,
    request: Request,
    principal: Principal = ITAdmin,
    state: AppState = Depends(get_state),
) -> dict:
    svc = await run_in_threadpool(state.agents)
    try:
        out = await run_in_threadpool(
            svc.it.decide_access, principal.employee_id, ticket_id, body.approve
        )
    except ServiceError as exc:
        if exc.code == "not_found":
            raise deny(state, request, principal, "access request not reviewable",
                       ticket_id=ticket_id) from exc  # fmt: skip
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail={"code": exc.code, "message": exc.message}
        ) from exc
    state.audit.record("ticket.access_decision", "success", principal, resource_type="ticket",
                       resource_id=out["ticket_id"], details={"status": out["status"]})  # fmt: skip
    return out
