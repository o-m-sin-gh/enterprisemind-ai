"""FastAPI dependency-injection providers."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.orm import Session

from app.state import AppState


def get_state(request: Request) -> AppState:
    return request.app.state.container


def get_session(request: Request) -> Iterator[Session]:
    session = get_state(request).session_factory()
    try:
        yield session
    finally:
        session.close()
