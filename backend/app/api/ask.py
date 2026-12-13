"""Grounded question answering (RAG) over the indexed documents."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from starlette.concurrency import run_in_threadpool

from app.api.search import _filters
from app.deps import get_state
from app.schemas.ask import AskIn, AskOut, CitationOut
from app.state import AppState
from enterprisemind.llm.base import LLMError, LLMNotConfigured
from enterprisemind.retrieval.indexing import IndexError_

router = APIRouter(prefix="/api/v1", tags=["rag"])


@router.post("/ask", response_model=AskOut)
async def ask(body: AskIn, state: AppState = Depends(get_state)) -> AskOut:
    try:
        rag = state.rag()
        a = await run_in_threadpool(rag.ask, body.question, _filters(body), body.top_k, body.index)
    except LLMNotConfigured as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "llm_unavailable", "message": str(exc)},
        ) from exc
    except IndexError_ as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail={"code": "index_unavailable", "message": str(exc)}
        ) from exc
    except LLMError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, detail={"code": "llm_error", "message": str(exc)}
        ) from exc
    return AskOut(
        question=a.question,
        answer=a.answer,
        abstained=a.abstained,
        abstain_reason=a.abstain_reason,
        clarification=a.clarification,
        citations=[
            CitationOut(
                id=c.sid,
                chunk_id=c.hit.chunk_id,
                document_id=c.hit.document_id,
                external_id=c.hit.external_id,
                title=c.hit.title,
                heading_path=c.hit.heading_path,
                page_start=c.hit.page_start,
                page_end=c.hit.page_end,
                snippet=c.hit.content[:300],
            )
            for c in a.citations
        ],
        retrieval_method=a.retrieval_method,
        top_score=a.top_score,
        context_tokens=a.context_tokens,
        llm=a.llm,
        timings_ms=a.timings_ms,
        prompt_version=a.prompt_version,
    )
