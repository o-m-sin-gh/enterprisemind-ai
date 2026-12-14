"""FastAPI application factory.

Run locally (PowerShell):  uvicorn app.main:app --app-dir backend --reload
OpenAPI docs:              http://127.0.0.1:8000/docs
"""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.api import agents, approvals, ask, audit, auth, documents, health, ops, reports, search
from app.state import AppState
from enterprisemind import __version__
from enterprisemind.config import Settings, get_settings
from enterprisemind.logging_setup import configure_logging, request_id_var
from enterprisemind.observability.tracing import annotate, start_trace

logger = logging.getLogger("enterprisemind.api")


def create_app(settings: Settings | None = None, state: AppState | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_json)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.container = state or AppState.build(settings)
        app.state.container.check_security_config()  # no JWT secret: refuse to start
        yield
        app.state.container.engine.dispose()

    app = FastAPI(
        title="EnterpriseMind AI",
        version=__version__,
        description=(
            "Intelligent Enterprise Knowledge and Agentic Automation Platform "
            "(authenticated with bearer tokens: POST /api/v1/auth/login)."
        ),
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        # Accept a well-formed caller id for tracing across services, otherwise mint one.
        incoming = request.headers.get("x-request-id", "")
        rid = (
            incoming
            if 8 <= len(incoming) <= 64 and incoming.replace("-", "").isalnum()
            else uuid.uuid4().hex
        )
        token = request_id_var.set(rid)
        start = time.perf_counter()
        container = getattr(request.app.state, "container", None)
        traced = (
            container is not None
            and container.settings.tracing_enabled
            and request.url.path.startswith("/api/v1/")
            and not request.url.path.startswith("/api/v1/ops/")  # don't trace the viewer
        )
        status_code = 500
        try:
            with start_trace(rid) as trace:
                try:
                    response = await call_next(request)
                    status_code = response.status_code
                finally:
                    if traced:
                        route = request.scope.get("route")
                        principal = getattr(request.state, "principal", None)
                        await run_in_threadpool(
                            container.traces.save,
                            trace,
                            method=request.method,
                            # the route template keeps ids out of the endpoint name
                            endpoint=getattr(route, "path", None) or "unmatched",
                            status_code=status_code,
                            total_ms=(time.perf_counter() - start) * 1000,
                            employee_id=getattr(principal, "employee_id", None),
                            role=getattr(principal, "role", None),
                        )
        finally:
            request_id_var.reset(token)
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = rid
        logger.info(
            "request",
            extra={
                "fields": {
                    "request_id": rid,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "latency_ms": elapsed,
                }
            },
        )
        return response

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        detail = (
            exc.detail
            if isinstance(exc.detail, dict)
            else {"code": "http_error", "message": str(exc.detail)}
        )
        annotate(error_code=detail.get("code"))
        return JSONResponse(
            {**detail, "request_id": request_id_var.get()}, status_code=exc.status_code
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        errors = [{"loc": e.get("loc"), "msg": e.get("msg")} for e in exc.errors()]
        annotate(error_code="invalid_request")
        return JSONResponse(
            {
                "code": "invalid_request",
                "message": "Request validation failed.",
                "errors": errors,
                "request_id": request_id_var.get(),
            },
            status_code=422,
        )

    app.include_router(health.router)
    app.include_router(documents.router)
    app.include_router(search.router)
    app.include_router(ask.router)
    app.include_router(agents.router)
    app.include_router(auth.router)
    app.include_router(approvals.router)
    app.include_router(audit.router)
    app.include_router(ops.router)
    app.include_router(reports.router)
    return app


app = create_app()
