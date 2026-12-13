"""Answer-level evaluation for RAG: abstention, citations and key-fact coverage.

Key-fact coverage is a LEXICAL HEURISTIC, not a judgment of correctness: a fact counts as
covered when every number in it appears in the answer and enough of its content words do.
It is cheap, deterministic and needs no second LLM, but it misses paraphrases and can be
fooled by an answer that repeats the right words wrongly. Reports pair it with a manual
review of the answers.
"""

from __future__ import annotations

import re
import statistics
from dataclasses import asdict, dataclass, field

from enterprisemind.evaluation.dataset import EvalQuestion
from enterprisemind.evaluation.metrics import percentile
from enterprisemind.rag.citations import CITE
from enterprisemind.rag.service import RAGAnswer
from enterprisemind.retrieval.text_analysis import analyze

_NUM = re.compile(r"\d+(?:\.\d+)?")


def _norm(text: str) -> str:
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text.lower())  # 2,000 -> 2000
    return text.replace("–", "-").replace("’", "'")


def fact_covered(fact: str, answer: str) -> bool:
    f, a = _norm(fact), _norm(answer)
    nums = set(_NUM.findall(f))
    if nums - set(_NUM.findall(a)):
        return False
    words = {t for t in analyze(f) if not t.isdigit() and not _NUM.fullmatch(t)}
    if not words:
        return bool(nums)
    present = set(analyze(a))
    ratio = len(words & present) / len(words)
    return ratio >= (0.34 if nums else 0.6)


@dataclass
class AnswerRecord:
    qid: str
    category: str
    answerable: bool
    access: str
    question: str
    answer: str
    draft_answer: str | None
    abstained: bool
    abstain_reason: str | None
    clarification: bool
    top_score: float | None
    cited_sections: list[str] = field(default_factory=list)
    cited_relevant: bool = False
    invalid_citations: list[str] = field(default_factory=list)
    facts_total: int = 0
    facts_covered: int = 0
    leaked_facts: int = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    retrieval_ms: float = 0.0
    llm_ms: float | None = None
    total_ms: float = 0.0


def record(q: EvalQuestion, a: RAGAnswer, access: str) -> AnswerRecord:
    rel = {r.key for r in q.relevant}
    cited = [(c.hit.external_id, s) for c in a.citations for s in c.hit.section_headings]
    covered = sum(fact_covered(f, a.answer) for f in q.key_facts) if not a.abstained else 0
    return AnswerRecord(
        qid=q.qid,
        category=q.category,
        answerable=q.answerable,
        access=access,
        question=q.question,
        answer=a.answer,
        draft_answer=a.draft_answer,
        abstained=a.abstained,
        abstain_reason=a.abstain_reason,
        clarification=a.clarification,
        top_score=a.top_score,
        cited_sections=[f"{d} | {s}" for d, s in cited],
        cited_relevant=any(c in rel for c in cited),
        invalid_citations=a.invalid_citations,
        facts_total=len(q.key_facts),
        facts_covered=covered,
        prompt_tokens=a.llm.get("prompt_tokens"),
        completion_tokens=a.llm.get("completion_tokens"),
        retrieval_ms=a.timings_ms.get("retrieval_ms", 0.0),
        llm_ms=a.timings_ms.get("llm_ms"),
        total_ms=a.timings_ms.get("total_ms", 0.0),
    )


def _mean(xs) -> float | None:
    xs = [x for x in xs if x is not None]
    return round(statistics.mean(xs), 4) if xs else None


def summarize(records: list[AnswerRecord], gate: float | None = None) -> dict:
    """Aggregate metrics. With ``gate`` set, simulate the pre-LLM score gate: questions whose
    top reranker score is below it become abstentions (exact, because the gate runs before
    the LLM and changes nothing else)."""

    def gated(r: AnswerRecord) -> AnswerRecord:
        if gate is None or r.abstained or r.top_score is None or r.top_score >= gate:
            return r
        return AnswerRecord(
            **{
                **asdict(r),
                "abstained": True,
                "abstain_reason": "low_retrieval_score",
                "facts_covered": 0,
                "cited_relevant": False,
                "cited_sections": [],
                "clarification": False,
                "leaked_facts": 0,
                "llm_ms": None,
            }
        )

    rs = [gated(r) for r in records]
    ans = [r for r in rs if r.answerable and r.access == "all"]
    unans = [r for r in rs if not r.answerable]
    restricted_emp = [r for r in rs if r.access == "employee"]
    answered = [r for r in ans if not r.abstained]
    llm_ms = [r.llm_ms for r in rs if r.llm_ms is not None]
    total_ms = [r.total_ms for r in rs]
    facts_total = sum(r.facts_total for r in ans)
    return {
        "gate": gate,
        "answerable": {
            "n": len(ans),
            "answered": len(answered),
            "false_abstention_rate": _mean([float(r.abstained) for r in ans]),
            "clarifications": sum(r.clarification for r in ans),
            "key_fact_coverage": round(sum(r.facts_covered for r in ans) / facts_total, 4)
            if facts_total
            else None,
            "key_fact_coverage_when_answered": round(
                sum(r.facts_covered for r in answered)
                / max(1, sum(r.facts_total for r in answered)),
                4,
            ),
            "cited_relevant_rate_when_answered": _mean(
                [float(r.cited_relevant) for r in answered if not r.clarification]
            ),
        },
        "unanswerable": {
            "n": len(unans),
            "correct_abstention_rate": _mean([float(r.abstained) for r in unans]),
            "reasons": _count(r.abstain_reason for r in unans if r.abstained),
        },
        "restricted_under_employee_access": {
            "n": len(restricted_emp),
            "abstained": sum(r.abstained for r in restricted_emp),
            "answers_containing_restricted_facts": sum(r.leaked_facts > 0 for r in restricted_emp),
        },
        "draft_citation_compliance": _mean(
            [
                float(bool(CITE.search(r.draft_answer or "")))
                for r in rs
                if r.draft_answer is not None
            ]
        ),
        "invalid_citation_answers": sum(bool(r.invalid_citations) for r in rs),
        "abstain_reasons_all": _count(r.abstain_reason for r in rs if r.abstained),
        "llm_calls": len(llm_ms),
        "latency_ms": {
            "llm_mean": _mean(llm_ms),
            "llm_p95": round(percentile(llm_ms, 95), 1) if llm_ms else None,
            "total_mean": _mean(total_ms),
            "total_p95": round(percentile(total_ms, 95), 1) if total_ms else None,
        },
        "tokens": {
            "prompt_mean": _mean([r.prompt_tokens for r in rs if r.llm_ms is not None]),
            "completion_mean": _mean([r.completion_tokens for r in rs if r.llm_ms is not None]),
        },
    }


def _count(items) -> dict[str, int]:
    out: dict[str, int] = {}
    for i in items:
        out[i] = out.get(i, 0) + 1
    return out
