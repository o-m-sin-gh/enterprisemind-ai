from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.deps import get_state
from app.state import AppState

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict[str, str]:
    """Liveness: the process is up. Does not touch dependencies."""
    return {"status": "ok"}


@router.get("/ready")
def ready(state: AppState = Depends(get_state)) -> JSONResponse:
    """Readiness: the database answers and the schema exists. Reports pgvector presence
    (installed by the initial migration on PostgreSQL; used from Phase 2 onwards)."""
    checks: dict[str, object] = {"database": "unknown"}
    ok = True
    try:
        with state.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            checks["database"] = "ok"
            checks["dialect"] = conn.dialect.name
            conn.execute(text("SELECT 1 FROM documents LIMIT 1"))
            checks["schema"] = "ok"
            if conn.dialect.name == "postgresql":
                version = conn.execute(
                    text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
                ).scalar()
                checks["pgvector"] = version or "missing"
    except Exception as exc:  # noqa: BLE001
        ok = False
        checks.setdefault("error", type(exc).__name__)
        if checks["database"] == "ok":
            checks["schema"] = "missing (run: alembic upgrade head)"
        else:
            checks["database"] = "unavailable"
    return JSONResponse(
        {"status": "ready" if ok else "not_ready", "checks": checks}, status_code=200 if ok else 503
    )
