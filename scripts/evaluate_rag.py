"""Evaluate grounded answering (RAG) on the evaluation set.

Every question is answered with full access (scores answer quality, restricted questions
included); restricted questions are asked again with employee access to check that the
system abstains instead of revealing their facts.

Writes reports/rag/<run>.json (every answer, for manual review) and <run>.md.

Examples (PowerShell):
    python scripts\\evaluate_rag.py --split dev                                  # uses .env provider
    python scripts\\evaluate_rag.py --split dev --provider hf_local --model Qwen/Qwen2.5-1.5B-Instruct
    python scripts\\evaluate_rag.py --split dev --limit 5                        # quick smoke run
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from enterprisemind.config import PROJECT_ROOT, get_settings
from enterprisemind.db.session import make_engine, make_session_factory
from enterprisemind.embeddings.encoder import SentenceTransformerEncoder
from enterprisemind.evaluation.answer_eval import fact_covered, record, summarize
from enterprisemind.evaluation.dataset import load_eval_dataset
from enterprisemind.evaluation.retrieval_eval import ALL_ACCESS, EMPLOYEE_ACCESS
from enterprisemind.llm.factory import make_llm
from enterprisemind.rag.prompts import PROMPT_VERSION
from enterprisemind.rag.service import RAGService
from enterprisemind.retrieval.base import SearchFilters
from enterprisemind.retrieval.hybrid import CrossEncoderReranker, HybridRetriever, RerankedRetriever
from enterprisemind.retrieval.indexing import IndexingService
from enterprisemind.retrieval.keyword import BM25Retriever
from enterprisemind.retrieval.semantic import SemanticRetriever

DATASET = PROJECT_ROOT / "data" / "evaluation" / "retrieval_v1.yaml"
GATES = [None, -11.0, -10.5, -10.0, -9.5, -9.0, -8.0, -7.0, -6.0, -5.0]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Evaluate RAG answers")
    ap.add_argument("--split", choices=["dev", "heldout", "all"], default="dev")
    ap.add_argument("--provider", default=None, help="override EM_LLM_PROVIDER")
    ap.add_argument("--model", default=None, help="override EM_LLM_MODEL")
    ap.add_argument("--gate", type=float, default=None, help="pre-LLM reranker score gate")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--run-name", default=None)
    ap.add_argument("--out-dir", type=Path, default=PROJECT_ROOT / "reports" / "rag")
    args = ap.parse_args(argv)

    overrides = {
        k: v for k, v in {"llm_provider": args.provider, "llm_model": args.model}.items() if v
    }
    settings = get_settings().model_copy(update=overrides)
    factory = make_session_factory(make_engine(settings.database_url))
    encoder = SentenceTransformerEncoder(settings.embedding_model, device=settings.embedding_device)
    indexing = IndexingService(factory, encoder)
    semantic = SemanticRetriever(factory, indexing)
    retriever = RerankedRetriever(
        HybridRetriever(
            semantic, BM25Retriever(factory, indexing), settings.rrf_k, settings.hybrid_candidates
        ),
        CrossEncoderReranker(settings.reranker_model, device=settings.embedding_device),
        settings.rerank_depth,
    )
    llm = make_llm(settings)
    rag = RAGService(
        retriever,
        llm,
        top_k=settings.rag_top_k,
        context_tokens=settings.rag_context_tokens,
        min_rerank_score=args.gate,
        require_citations=settings.rag_require_citations,
        max_tokens=settings.llm_max_tokens,
        temperature=settings.llm_temperature,
    )
    dataset = load_eval_dataset(DATASET)
    questions = dataset.split(args.split)[: args.limit]
    rag.ask("warm-up: what is the leave policy?")  # load models before timing

    records = []
    t0 = time.perf_counter()
    for i, q in enumerate(questions, 1):
        a = rag.ask(q.question, SearchFilters(access_levels=ALL_ACCESS))
        records.append(record(q, a, "all"))
        print(
            f"[{i}/{len(questions)}] {q.qid} abstained={a.abstained} ({a.abstain_reason}) "
            f"llm={a.timings_ms.get('llm_ms')}ms",
            flush=True,
        )
        if q.category == "restricted":
            e = rag.ask(q.question, SearchFilters(access_levels=EMPLOYEE_ACCESS))
            r = record(q, e, "employee")
            r.leaked_facts = sum(fact_covered(f, e.answer) for f in q.key_facts)
            records.append(r)
    wall = time.perf_counter() - t0

    summary = summarize(records, args.gate)
    sweep = [summarize(records, g) for g in GATES] if args.gate is None else []
    run = args.run_name or f"rag_{args.split}_{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    report = {
        "run": run,
        "generated_at": datetime.now(UTC).isoformat(),
        "split": args.split,
        "questions": len(questions),
        "dataset_version": dataset.version,
        "prompt_version": PROMPT_VERSION,
        "config": {
            "provider": llm.provider,
            "model": llm.model,
            "retrieval": retriever.method,
            "top_k": settings.rag_top_k,
            "context_tokens": settings.rag_context_tokens,
            "temperature": settings.llm_temperature,
            "max_tokens": settings.llm_max_tokens,
            "require_citations": settings.rag_require_citations,
            "gate": args.gate,
        },
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "device": settings.embedding_device,
            "wall_clock_s": round(wall, 1),
        },
        "summary": summary,
        "gate_sweep": sweep,
        "records": [asdict(r) for r in records],
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / f"{run}.json").write_text(json.dumps(report, indent=2), "utf-8")
    (args.out_dir / f"{run}.md").write_text(_markdown(report), "utf-8")
    print(json.dumps(summary, indent=2))
    print(f"report: {args.out_dir / (run + '.md')}")
    return 0


def _markdown(rep: dict) -> str:
    s, c = rep["summary"], rep["config"]
    a, u, re_ = s["answerable"], s["unanswerable"], s["restricted_under_employee_access"]
    lines = [
        f"# RAG evaluation: {rep['run']}",
        "",
        f"Split **{rep['split']}** ({rep['questions']} questions), prompt `{rep['prompt_version']}`, "
        f"LLM `{c['provider']}:{c['model']}`, retrieval `{c['retrieval']}`, top_k {c['top_k']}, "
        f"context budget {c['context_tokens']} tokens, temperature {c['temperature']}, "
        f"score gate {c['gate']}. Generated {rep['generated_at']}, wall clock "
        f"{rep['environment']['wall_clock_s']} s.",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Answerable questions (full access) | {a['n']} |",
        f"| Answered / false abstention rate | {a['answered']} / {a['false_abstention_rate']} |",
        f"| Key-fact coverage, all answerable (lexical heuristic) | {a['key_fact_coverage']} |",
        f"| Key-fact coverage when answered | {a['key_fact_coverage_when_answered']} |",
        f"| Answers citing a labelled relevant section | {a['cited_relevant_rate_when_answered']} |",
        f"| Clarifying questions asked | {a['clarifications']} |",
        f"| Unanswerable: correct abstention rate | {u['correct_abstention_rate']} (n={u['n']}) {u['reasons']} |",
        f"| Restricted questions under employee access: abstained | {re_['abstained']} / {re_['n']} |",
        f"| ... answers containing restricted key facts | {re_['answers_containing_restricted_facts']} |",
        f"| Model drafts containing an [S#] citation | {s['draft_citation_compliance']} |",
        f"| Answers with invalid citation ids | {s['invalid_citation_answers']} |",
        f"| Abstention reasons (all runs) | {s['abstain_reasons_all']} |",
        f"| LLM latency mean / p95 ms | {s['latency_ms']['llm_mean']} / {s['latency_ms']['llm_p95']} |",
        f"| End-to-end latency mean / p95 ms | {s['latency_ms']['total_mean']} / {s['latency_ms']['total_p95']} |",
        f"| Prompt / completion tokens (mean) | {s['tokens']['prompt_mean']} / {s['tokens']['completion_mean']} |",
    ]
    if rep["gate_sweep"]:
        lines += [
            "",
            "## Pre-LLM score gate, simulated on these answers",
            "",
            "| Gate (reranker logit) | False abstention (answerable) | Key-fact coverage | Correct abstention (unanswerable) | LLM calls |",
            "|---|---|---|---|---|",
        ]
        for g in rep["gate_sweep"]:
            lines.append(
                f"| {g['gate']} | {g['answerable']['false_abstention_rate']} | "
                f"{g['answerable']['key_fact_coverage']} | "
                f"{g['unanswerable']['correct_abstention_rate']} | {g['llm_calls']} |"
            )
    lines += ["", "## Answers", ""]
    for r in rep["records"]:
        tag = (
            "abstained: " + str(r["abstain_reason"])
            if r["abstained"]
            else (
                f"facts {r['facts_covered']}/{r['facts_total']}, cited relevant: {r['cited_relevant']}"
            )
        )
        lines += [
            f"**{r['qid']}** ({r['category']}, access {r['access']}, top score "
            f"{r['top_score'] if r['top_score'] is None else round(r['top_score'], 2)}) {r['question']}",
            "",
            f"> {r['answer'].replace(chr(10), ' ')}",
            "",
            f"_{tag}; cited: {', '.join(r['cited_sections']) or 'none'}_",
            "",
        ]
    lines += [
        "Key-fact coverage is a lexical heuristic (numbers must match exactly, plus enough content "
        "words); see the manual review in docs/PHASE4_REPORT.md before trusting it.",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
