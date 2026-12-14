"""RAG service: retrieve → (abstain early?) → build context → generate → validate citations.

Guarantees, independent of how well the model behaves:
* only chunks the caller may see are ever placed in the prompt (retrieval applies the
  access filters in SQL);
* every citation returned points at a chunk that was actually in the prompt;
* with ``require_citations`` an answer that cites nothing is replaced by an abstention.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from enterprisemind.llm.base import LLMClient
from enterprisemind.observability.tracing import traced_search
from enterprisemind.rag.citations import check, strip_invalid
from enterprisemind.rag.context import build_context
from enterprisemind.rag.prompts import ABSTAIN_TEXT, PROMPT_VERSION, build_messages
from enterprisemind.retrieval.base import SearchFilters, SearchHit
from enterprisemind.retrieval.hybrid import Retriever


@dataclass
class Citation:
    sid: str
    hit: SearchHit


@dataclass
class RAGAnswer:
    question: str
    answer: str
    abstained: bool
    # no_results | low_retrieval_score | model_declined | no_valid_citations
    abstain_reason: str | None
    clarification: bool
    citations: list[Citation]
    invalid_citations: list[str]
    draft_answer: str | None  # raw model output (kept for evaluation/debugging)
    retrieval_method: str
    top_score: float | None
    sources_in_prompt: list[SearchHit]
    context_tokens: int
    llm: dict = field(default_factory=dict)
    timings_ms: dict = field(default_factory=dict)
    prompt_version: str = PROMPT_VERSION


class RAGService:
    def __init__(
        self,
        retriever: Retriever,
        llm: LLMClient,
        *,
        top_k: int = 5,
        context_tokens: int = 1500,
        min_rerank_score: float | None = None,
        require_citations: bool = True,
        max_tokens: int = 600,
        temperature: float = 0.0,
    ) -> None:
        self.retriever = retriever
        self.llm = llm
        self.top_k = top_k
        self.context_tokens = context_tokens
        self.min_rerank_score = min_rerank_score
        self.require_citations = require_citations
        self.max_tokens = max_tokens
        self.temperature = temperature

    def ask(
        self,
        question: str,
        filters: SearchFilters | None = None,
        top_k: int | None = None,
        index_name: str | None = None,
    ) -> RAGAnswer:
        t0 = time.perf_counter()
        res = traced_search(self.retriever, question, top_k or self.top_k, index_name, filters)
        retrieval_ms = res.timings_ms.get("total_ms", 0.0)
        top = res.hits[0].score if res.hits else None
        base = {
            "question": question,
            "retrieval_method": res.method,
            "top_score": top,
            "invalid_citations": [],
            "draft_answer": None,
            "clarification": False,
        }

        def abstain(reason: str, ctx_hits=(), ctx_tokens=0, **extra) -> RAGAnswer:
            return RAGAnswer(
                answer=ABSTAIN_TEXT,
                abstained=True,
                abstain_reason=reason,
                citations=[],
                sources_in_prompt=list(ctx_hits),
                context_tokens=ctx_tokens,
                timings_ms={
                    "retrieval_ms": retrieval_ms,
                    "total_ms": round((time.perf_counter() - t0) * 1000, 1),
                    **extra.pop("timings", {}),
                },
                **{**base, **extra},
            )

        if not res.hits:
            return abstain("no_results")
        # Score gate: only meaningful for cross-encoder scores (the gate's threshold was
        # chosen on dev for the reranker's logit scale).
        if (
            self.min_rerank_score is not None
            and res.method.endswith("rerank")
            and top < self.min_rerank_score
        ):
            return abstain("low_retrieval_score")

        ctx = build_context(res.hits, self.context_tokens)
        resp = self.llm.generate(
            build_messages(question, ctx), max_tokens=self.max_tokens, temperature=self.temperature
        )
        llm_info = {
            "provider": resp.provider,
            "model": resp.model,
            "prompt_tokens": resp.prompt_tokens,
            "completion_tokens": resp.completion_tokens,
            "finish_reason": resp.finish_reason,
        }
        hits_in_prompt = [s.hit for s in ctx.sources]
        timings = {"llm_ms": resp.latency_ms}
        chk = check(resp.text, set(ctx.by_id()))
        if chk.abstained:
            return abstain(
                "model_declined",
                hits_in_prompt,
                ctx.tokens,
                llm=llm_info,
                draft_answer=resp.text,
                timings=timings,
            )
        if self.require_citations and not chk.cited and not chk.clarification:
            return abstain(
                "no_valid_citations",
                hits_in_prompt,
                ctx.tokens,
                llm=llm_info,
                draft_answer=resp.text,
                invalid_citations=chk.invalid,
                timings=timings,
            )
        by_id = ctx.by_id()
        return RAGAnswer(
            answer=strip_invalid(resp.text, chk.invalid),
            abstained=False,
            abstain_reason=None,
            citations=[Citation(sid, by_id[sid].hit) for sid in chk.cited],
            sources_in_prompt=hits_in_prompt,
            context_tokens=ctx.tokens,
            llm=llm_info,
            timings_ms={
                "retrieval_ms": retrieval_ms,
                **timings,
                "total_ms": round((time.perf_counter() - t0) * 1000, 1),
            },
            **{
                **base,
                "draft_answer": resp.text,
                "clarification": chk.clarification,
                "invalid_citations": chk.invalid,
            },
        )
