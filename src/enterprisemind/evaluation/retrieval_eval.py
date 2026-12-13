"""Run a retriever over the evaluation set and compute metrics."""

from __future__ import annotations

import statistics
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field

from enterprisemind.db.models import AccessLevel
from enterprisemind.evaluation.dataset import EvalQuestion
from enterprisemind.evaluation.metrics import (
    hit_at_k,
    ndcg_at_k,
    percentile,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from enterprisemind.retrieval.semantic import SearchFilters, SearchResult

ALL_ACCESS = frozenset(a.value for a in AccessLevel)
EMPLOYEE_ACCESS = frozenset({AccessLevel.PUBLIC.value, AccessLevel.INTERNAL.value})

SearchFn = Callable[[str, int, SearchFilters], SearchResult]


def hit_units(result: SearchResult) -> list[frozenset[tuple[str, str]]]:
    return [frozenset((h.external_id, s) for s in h.section_headings) for h in result.hits]


@dataclass
class QuestionResult:
    qid: str
    category: str
    answerable: bool
    metrics: dict[str, float] = field(default_factory=dict)
    top1_score: float | None = None
    latency_ms: float = 0.0
    top_hits: list[str] = field(default_factory=list)


def evaluate(questions: list[EvalQuestion], search: SearchFn, k: int = 5, depth: int = 10) -> dict:
    """Ranking metrics are computed over answerable questions with full access (an admin
    view), so restricted questions are scored too. Separately, every question is re-run with
    employee access to check that no confidential/restricted chunk is ever returned."""
    per_q: list[QuestionResult] = []
    latencies: list[float] = []
    context_tokens: list[int] = []
    leaks: list[str] = []
    for q in questions:
        res = search(q.question, depth, SearchFilters(access_levels=ALL_ACCESS))
        latencies.append(res.timings_ms["total_ms"])
        units = hit_units(res)
        # Cost proxy for Phase 4: how many tokens the top-k chunks would add to an LLM prompt.
        context_tokens.append(sum(h.content_tokens for h in res.hits[:k]))
        qr = QuestionResult(
            q.qid,
            q.category,
            q.answerable,
            latency_ms=res.timings_ms["total_ms"],
            top1_score=res.hits[0].score if res.hits else None,
            top_hits=[f"{h.external_id} | {', '.join(h.section_headings)}" for h in res.hits[:3]],
        )
        if q.answerable:
            rel = {r.key: r.grade for r in q.relevant}
            qr.metrics = {
                f"hit@{k}": hit_at_k(units, rel, k),
                f"recall@{k}": recall_at_k(units, rel, k),
                f"precision@{k}": precision_at_k(units, rel, k),
                f"ndcg@{k}": ndcg_at_k(units, rel, k),
                f"mrr@{depth}": reciprocal_rank(units, rel, depth),
                "recall@1": recall_at_k(units, rel, 1),
            }
        per_q.append(qr)
        emp = search(q.question, depth, SearchFilters(access_levels=EMPLOYEE_ACCESS))
        if any(h.access_level not in EMPLOYEE_ACCESS for h in emp.hits):
            leaks.append(q.qid)

    scored = [r for r in per_q if r.answerable]
    names = list(scored[0].metrics) if scored else []
    overall = {n: round(statistics.mean(r.metrics[n] for r in scored), 4) for n in names}
    by_cat: dict[str, dict[str, float]] = {}
    groups: dict[str, list[QuestionResult]] = defaultdict(list)
    for r in scored:
        groups[r.category].append(r)
    for cat, rs in sorted(groups.items()):
        by_cat[cat] = {
            "n": len(rs),
            **{n: round(statistics.mean(r.metrics[n] for r in rs), 4) for n in names},
        }
    unans = [r.top1_score for r in per_q if not r.answerable and r.top1_score is not None]
    ans = [r.top1_score for r in scored if r.top1_score is not None]
    return {
        "k": k,
        "depth": depth,
        "questions": len(per_q),
        "scored_questions": len(scored),
        "overall": overall,
        "by_category": by_cat,
        "latency_ms": {
            "mean": round(statistics.mean(latencies), 2),
            "p50": round(percentile(latencies, 50), 2),
            "p95": round(percentile(latencies, 95), 2),
        },
        "context_tokens_top_k_mean": round(statistics.mean(context_tokens), 1),
        "top1_score": {
            "answerable_mean": round(statistics.mean(ans), 4) if ans else None,
            "unanswerable_mean": round(statistics.mean(unans), 4) if unans else None,
            "unanswerable_max": round(max(unans), 4) if unans else None,
            "answerable_min": round(min(ans), 4) if ans else None,
        },
        "access_leaks_with_employee_filter": leaks,
        "per_question": [r.__dict__ for r in per_q],
    }
