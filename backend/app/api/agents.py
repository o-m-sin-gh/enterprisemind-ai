"""Agent endpoints (Phase 6; authenticated since Phase 8).

The acting employee is the authenticated principal (bearer token). The agents act only for
that employee (tools never accept an employee id from the model), search only the documents
the principal's role may read, and propose writes for the employee to confirm.
"""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from starlette.concurrency import run_in_threadpool

from app.deps import client_ip, get_state, require
from app.schemas.agents import AgentChatIn, AgentChatOut, AgentRunOut, MeOut
from app.state import AppState
from enterprisemind.agents.mcp_client import MCPConnectError
from enterprisemind.db.enterprise_models import AgentRun
from enterprisemind.db.session import session_scope
from enterprisemind.enterprise.errors import ServiceError
from enterprisemind.llm.base import LLMError, LLMNotConfigured
from enterprisemind.retrieval.indexing import IndexError_
from enterprisemind.security.accounts import Principal
from enterprisemind.security.rbac import has_permission, scoped_filters

router = APIRouter(prefix="/api/v1", tags=["agents"])

Assistant = Depends(require("assistant:use"))


@router.post("/agent/chat", response_model=AgentChatOut)
async def agent_chat(
    body: AgentChatIn,
    request: Request,
    principal: Principal = Assistant,
    state: AppState = Depends(get_state),
) -> AgentChatOut:
    service = await run_in_threadpool(state.agents)
    try:
        r = await run_in_threadpool(
            service.run,
            body.message,
            principal.employee_id,
            [h.model_dump() for h in body.history],
            body.route,
            scoped_filters(principal.role),
        )
    except LookupError as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail={"code": "unknown_employee", "message": str(exc)}
        ) from exc
    except LLMNotConfigured as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "llm_unavailable", "message": str(exc)},
        ) from exc
    except MCPConnectError as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "tools_unavailable", "message": str(exc)},
        ) from exc
    except IndexError_ as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail={"code": "index_unavailable", "message": str(exc)}
        ) from exc
    except LLMError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, detail={"code": "llm_error", "message": str(exc)}
        ) from exc
    state.audit.record("agent.run", "success", principal, resource_type="agent_run",
                       resource_id=r.run_id, client_ip=client_ip(request),
                       details={"route": r.route, "status": r.status, "tool_calls": r.tool_calls,
                                "proposed": [p["approval_id"] for p in r.pending_approvals],
                                "flags": r.flags})  # fmt: skip
    return AgentChatOut(**asdict(r))


@router.get("/agent/runs/{run_id}", response_model=AgentRunOut)
async def get_run(
    run_id: str, principal: Principal = Assistant, state: AppState = Depends(get_state)
) -> AgentRunOut:
    """Your own runs; system administrators can read any run (support, audit)."""
    any_run = has_permission(principal.role, "runs:read_all")
    with session_scope(state.session_factory) as s:
        row = s.get(AgentRun, run_id)
        if row is None or (row.employee_id != principal.employee_id and not any_run):
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, detail={"code": "not_found", "message": "No such run"}
            )
        return AgentRunOut(
            id=row.id,
            route=row.route,
            status=row.status,
            message=row.message,
            answer=row.answer,
            steps=row.steps,
            actions=row.actions,
            llm_calls=row.llm_calls,
            total_ms=row.total_ms,
            created_at=row.created_at.isoformat(),
        )


@router.get("/me", response_model=MeOut)
async def me(principal: Principal = Assistant, state: AppState = Depends(get_state)) -> MeOut:
    """The same read-only service methods the agents use, without an LLM."""
    employee_id = principal.employee_id
    svc = await run_in_threadpool(state.agents)
    try:
        profile = svc.hr.get_profile(employee_id)
    except ServiceError as exc:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail={"code": exc.code, "message": exc.message}
        ) from exc
    try:
        leave = svc.hr.get_leave_balance(employee_id)
    except ServiceError:
        leave = None
    return MeOut(
        profile=profile,
        leave=leave,
        leave_requests=svc.hr.list_leave_requests(employee_id)["requests"],
        open_tickets=svc.it.list_tickets(employee_id)["tickets"],
    )
