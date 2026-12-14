"""Grounded question answering (RAG) over the indexed documents."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, status
from starlette.concurrency import run_in_threadpool

from app.api.search import _filters
from app.deps import get_state, require
from app.schemas.ask import AskIn, AskOut, CitationOut, IntentIn, IntentOut
from app.state import AppState
from enterprisemind.intent.router import DECLINE_REPLY, ESCALATION_NOTE, SMALLTALK_REPLY
from enterprisemind.llm.base import LLMError, LLMNotConfigured
from enterprisemind.observability.tracing import annotate
from enterprisemind.rag.prompts import PROMPT_VERSION
from enterprisemind.retrieval.indexing import IndexError_
from enterprisemind.security.accounts import Principal

router = APIRouter(prefix="/api/v1", tags=["rag"])
Assistant = Depends(require("assistant:use"))


ACTION_NOTE = (
    "Requests like this will be handled by the {who} agent (planned); for now here is what "
    "the documents say about the procedure."
)


@router.post("/intent", response_model=IntentOut)
async def classify_intent(
    body: IntentIn, principal: Principal = Assistant, state: AppState = Depends(get_state)
) -> IntentOut:
    router_ = await run_in_threadpool(state.get_intent)
    if router_ is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "intent_unavailable", "message": "No trained intent model found"},
        )
    return IntentOut(**asdict(await run_in_threadpool(router_.classify, body.text)))


def _short_reply(body: AskIn, answer: str, abstained: bool, reason, intent) -> AskOut:
    return AskOut(
        question=body.question,
        answer=answer,
        abstained=abstained,
        abstain_reason=reason,
        clarification=False,
        citations=[],
        retrieval_method="none",
        top_score=None,
        context_tokens=0,
        llm={},
        timings_ms={"intent_ms": intent.latency_ms},
        prompt_version=PROMPT_VERSION,
        intent=intent,
    )


@router.post("/ask", response_model=AskOut)
async def ask(
    body: AskIn, principal: Principal = Assistant, state: AppState = Depends(get_state)
) -> AskOut:
    """Answers only from documents the caller's role may read (filtered in SQL)."""
    intent, notice = None, None
    router_ = await run_in_threadpool(state.get_intent) if state.settings.intent_routing else None
    if router_ is not None:
        intent = IntentOut(**asdict(await run_in_threadpool(router_.classify, body.question)))
        # Only cheap, harmless routes short-circuit; everything else still goes through RAG.
        annotate(intent=intent.label, intent_confidence=intent.confidence)
        if intent.route == "smalltalk":
            annotate(route="smalltalk", outcome="short_reply")
            return _short_reply(body, SMALLTALK_REPLY, False, None, intent)
        if intent.route == "decline":
            annotate(route="decline", outcome="short_reply")
            return _short_reply(body, DECLINE_REPLY, True, "out_of_scope", intent)
        if intent.escalation_flag:
            notice = ESCALATION_NOTE
        elif intent.route in ("hr_agent", "it_agent"):
            notice = ACTION_NOTE.format(who="HR" if intent.route == "hr_agent" else "IT")
    try:
        rag = state.rag()
        a = await run_in_threadpool(
            rag.ask, body.question, _filters(body, principal), body.top_k, body.index
        )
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
    annotate(route="rag", outcome="abstained" if a.abstained else "answered",
             abstain_reason=a.abstain_reason, citations=len(a.citations))  # fmt: skip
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
        intent=intent,
        notice=notice,
    )
