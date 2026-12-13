"""Search endpoints. Phase 2: semantic. Keyword and hybrid arrive in Phase 3."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.deps import get_session, get_state
from app.schemas.search import IndexOut, SearchHitOut, SearchIn, SearchOut
from app.state import AppState
from enterprisemind.db.models import RetrievalIndex
from enterprisemind.retrieval.indexing import IndexError_
from enterprisemind.retrieval.semantic import SearchFilters

router = APIRouter(prefix="/api/v1/search", tags=["search"])


@router.post("/semantic", response_model=SearchOut)
async def semantic_search(body: SearchIn, state: AppState = Depends(get_state)) -> SearchOut:
    f = body.filters
    filters = SearchFilters(
        access_levels=frozenset(a.value for a in f.access_levels),
        departments=frozenset(f.departments) if f.departments else None,
        document_ids=frozenset(f.document_ids) if f.document_ids else None,
        include_superseded=f.include_superseded,
    )
    try:
        result = await run_in_threadpool(
            state.retriever.search, body.query, body.top_k, body.index, filters
        )
    except IndexError_ as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail={"code": "index_unavailable", "message": str(exc)}
        ) from exc
    return SearchOut(
        query=result.query,
        index=result.index_name,
        embedding_model=result.embedding_model,
        hits=[SearchHitOut(**asdict(h)) for h in result.hits],
        timings_ms=result.timings_ms,
    )


@router.get("/indexes", response_model=list[IndexOut])
def list_indexes(session: Session = Depends(get_session)) -> list[IndexOut]:
    rows = session.scalars(select(RetrievalIndex).order_by(RetrievalIndex.created_at)).all()
    return [IndexOut.model_validate(r) for r in rows]
