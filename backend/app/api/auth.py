"""Login, logout and "who am I" (Phase 8). Replaces the Phase 6 demo header."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from starlette.concurrency import run_in_threadpool

from app.deps import client_ip, get_principal, get_state
from app.schemas.security import LoginIn, TokenOut, WhoAmIOut
from app.state import AppState
from enterprisemind.security.accounts import AuthError, Principal
from enterprisemind.security.rbac import PERMISSIONS

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn, request: Request, state: AppState = Depends(get_state)) -> TokenOut:
    """One generic error for unknown user, wrong password, inactive or locked account.
    After ``EM_LOGIN_MAX_FAILURES`` failures the account is locked for a while."""
    try:
        r = await run_in_threadpool(
            state.accounts.login, body.username, body.password, client_ip(request)
        )
    except AuthError as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail={"code": "invalid_credentials", "message": str(exc)},
        ) from exc
    p = r.principal
    return TokenOut(access_token=r.token, expires_at=r.expires_at.isoformat(),
                    employee_id=p.employee_id, name=p.name, role=p.role)  # fmt: skip


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    principal: Principal = Depends(get_principal), state: AppState = Depends(get_state)
) -> None:
    """Revokes all of this account's tokens."""
    await run_in_threadpool(state.accounts.logout, principal)


@router.get("/me", response_model=WhoAmIOut)
async def whoami(principal: Principal = Depends(get_principal)) -> WhoAmIOut:
    return WhoAmIOut(employee_id=principal.employee_id, name=principal.name,
                     department=principal.department, role=principal.role,
                     permissions=sorted(PERMISSIONS.get(principal.role, ())))  # fmt: skip
