"""FastAPI dependency-injection providers, including authentication and RBAC (Phase 8).

* ``get_principal``: a valid ``Authorization: Bearer <token>`` is required; the account is
  re-read on every request (revocation, deactivation and role changes apply at once).
* ``require(permission)``: 403 for authenticated callers without the permission; every
  denial is written to the audit log.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.state import AppState
from enterprisemind.security.accounts import AuthError, Principal
from enterprisemind.security.rbac import has_permission

bearer = HTTPBearer(auto_error=False, description="Access token from POST /api/v1/auth/login")


def get_state(request: Request) -> AppState:
    return request.app.state.container


def get_session(request: Request) -> Iterator[Session]:
    session = get_state(request).session_factory()
    try:
        yield session
    finally:
        session.close()


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _unauthorized(message: str) -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        detail={"code": "unauthorized", "message": message},
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_principal(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    state: AppState = Depends(get_state),
) -> Principal:
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials:
        raise _unauthorized("Log in first: POST /api/v1/auth/login.")
    try:
        principal = state.accounts.principal(creds.credentials)
    except AuthError as exc:
        state.audit.record("auth.token", "failure", None, client_ip=client_ip(request),
                           details={"path": request.url.path})  # fmt: skip
        raise _unauthorized(str(exc)) from exc
    request.state.principal = principal
    return principal


def deny(state: AppState, request: Request, principal: Principal, reason: str,
         **details) -> HTTPException:  # fmt: skip
    state.audit.record("access.denied", "denied", principal, client_ip=client_ip(request),
                       details={"path": request.url.path, "method": request.method,
                                "reason": reason, **details})  # fmt: skip
    return HTTPException(
        status.HTTP_403_FORBIDDEN,
        detail={"code": "forbidden", "message": "Your role does not allow this action."},
    )


def require(permission: str) -> Callable[..., Principal]:
    def check(
        request: Request,
        principal: Principal = Depends(get_principal),
        state: AppState = Depends(get_state),
    ) -> Principal:
        if not has_permission(principal.role, permission):
            raise deny(state, request, principal, f"missing permission {permission}")
        return principal

    return check
