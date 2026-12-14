"""Search endpoints: semantic (Phase 2), keyword and hybrid + rerank (Phase 3)."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.deps import get_session, get_state, require
from app.schemas.search import (
    HybridSearchIn,
    IndexOut,
    KeywordSearchIn,
    SearchHitOut,
    SearchIn,
    SearchOut,
)
from app.state import AppState
from enterprisemind.db.models import RetrievalIndex
from enterprisemind.observability.tracing import traced_search
from enterprisemind.retrieval.indexing import IndexError_
from enterprisemind.retrieval.semantic import SearchFilters
from enterprisemind.security.accounts import Principal
from enterprisemind.security.rbac import ALL_LEVELS, scoped_filters

router = APIRouter(prefix="/api/v1/search", tags=["search"])
Reader = Depends(require("documents:read"))


def _filters(body: SearchIn, principal: Principal) -> SearchFilters:
    """The request's filters, narrowed to the caller's role (never widened)."""
    f = body.filters
    requested = SearchFilters(
        access_levels=frozenset(a.value for a in f.access_levels)
        if f.access_levels is not None
        else ALL_LEVELS,
        departments=frozenset(f.departments) if f.departments else None,
        document_ids=frozenset(f.document_ids) if f.document_ids else None,
        include_superseded=f.include_superseded,
    )
    return scoped_filters(principal.role, requested)


async def _run(retriever, body: SearchIn, principal: Principal) -> SearchOut:
    try:
        result = await run_in_threadpool(
            traced_search, retriever, body.query, body.top_k, body.index, _filters(body, principal)
        )
    except IndexError_ as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail={"code": "index_unavailable", "message": str(exc)}
        ) from exc
    return SearchOut(
        query=result.query,
        method=result.method,
        index=result.index_name,
        embedding_model=result.embedding_model,
        hits=[SearchHitOut(**asdict(h)) for h in result.hits],
        timings_ms=result.timings_ms,
    )


@router.post("", response_model=SearchOut)
async def search(
    body: SearchIn, principal: Principal = Reader, state: AppState = Depends(get_state)
) -> SearchOut:
    """Search with the configured default pipeline (hybrid + rerank unless overridden)."""
    return await _run(state.default_retriever(), body, principal)


@router.post("/semantic", response_model=SearchOut)
async def semantic_search(
    body: SearchIn, principal: Principal = Reader, state: AppState = Depends(get_state)
) -> SearchOut:
    return await _run(state.retriever, body, principal)


@router.post("/keyword", response_model=SearchOut)
async def keyword_search(
    body: KeywordSearchIn, principal: Principal = Reader, state: AppState = Depends(get_state)
) -> SearchOut:
    return await _run(state.keyword(body.method), body, principal)


@router.post("/hybrid", response_model=SearchOut)
async def hybrid_search(
    body: HybridSearchIn, principal: Principal = Reader, state: AppState = Depends(get_state)
) -> SearchOut:
    """Semantic + keyword candidates fused with Reciprocal Rank Fusion, optionally reranked
    by a cross-encoder. Access filters are applied in SQL by both retrievers."""
    retriever = state.hybrid(body.keyword_method, rerank=body.rerank, candidates=body.candidates)
    return await _run(retriever, body, principal)


@router.get("/indexes", response_model=list[IndexOut])
def list_indexes(
    principal: Principal = Reader, session: Session = Depends(get_session)
) -> list[IndexOut]:
    rows = session.scalars(select(RetrievalIndex).order_by(RetrievalIndex.created_at)).all()
    return [IndexOut.model_validate(r) for r in rows]
