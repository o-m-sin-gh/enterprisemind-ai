"""Evaluate retrieval on the retrieval evaluation set.

Two modes:
* compare indexes (Phase 2): semantic search over every ready index (or --indexes);
* compare methods (Phase 3): --methods over one index (the active one, or --indexes NAME).

Writes reports/retrieval/<run>.json (full per-question detail) and <run>.md (summary).

Examples (PowerShell):
    python scripts\\evaluate_retrieval.py --split dev                 # every ready index
    python scripts\\evaluate_retrieval.py --split dev --methods semantic,bm25,hybrid,hybrid_rerank
    python scripts\\evaluate_retrieval.py --split dev --methods hybrid --rrf-k 10 --candidates 50
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select

from enterprisemind.config import PROJECT_ROOT, get_settings
from enterprisemind.db.models import RetrievalIndex
from enterprisemind.db.session import make_engine, make_session_factory
from enterprisemind.embeddings.encoder import SentenceTransformerEncoder
from enterprisemind.evaluation.dataset import load_eval_dataset
from enterprisemind.evaluation.retrieval_eval import evaluate
from enterprisemind.retrieval.hybrid import CrossEncoderReranker, HybridRetriever, RerankedRetriever
from enterprisemind.retrieval.indexing import IndexingService
from enterprisemind.retrieval.keyword import BM25Retriever, PgFullTextRetriever
from enterprisemind.retrieval.semantic import SemanticRetriever

DATASET = PROJECT_ROOT / "data" / "evaluation" / "retrieval_v1.yaml"
METHODS = (
    "semantic",
    "bm25",
    "fts",
    "hybrid",
    "hybrid_fts",
    "semantic_rerank",
    "bm25_rerank",
    "hybrid_rerank",
    "hybrid_fts_rerank",
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Evaluate retrieval indexes")
    ap.add_argument("--split", choices=["dev", "heldout", "all"], default="dev")
    ap.add_argument(
        "--indexes", default=None, help="comma-separated index names (default: all ready)"
    )
    ap.add_argument("--dataset", type=Path, default=DATASET)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--out-dir", type=Path, default=PROJECT_ROOT / "reports" / "retrieval")
    ap.add_argument("--run-name", default=None)
    ap.add_argument("--methods", default=None, help=f"comma-separated, from: {', '.join(METHODS)}")
    ap.add_argument("--rrf-k", type=int, default=None)
    ap.add_argument("--candidates", type=int, default=None, help="per retriever, before fusion")
    ap.add_argument("--rerank-depth", type=int, default=None)
    args = ap.parse_args(argv)

    settings = get_settings()
    factory = make_session_factory(make_engine(settings.database_url))
    encoder = SentenceTransformerEncoder(settings.embedding_model, device=settings.embedding_device)
    indexing = IndexingService(factory, encoder)
    retriever = SemanticRetriever(factory, indexing)
    dataset = load_eval_dataset(args.dataset)
    questions = dataset.split(args.split)

    with factory() as s:
        q = select(RetrievalIndex).where(RetrievalIndex.status == "ready")
        rows = s.scalars(q.order_by(RetrievalIndex.created_at)).all()
    wanted = args.indexes.split(",") if args.indexes else [r.name for r in rows]
    meta = {r.name: r for r in rows}

    encoder.encode(["warm-up"])  # load the model before timing
    if args.methods:
        return _compare_methods(args, settings, factory, indexing, retriever, dataset, questions)
    results = {}
    for name in wanted:
        if name not in meta:
            print(f"skipping unknown/not-ready index {name}", file=sys.stderr)
            continue
        retriever.search("warm-up query", 5, name)  # warm the DB connection
        encoder.clear_cache()  # every index pays the same query-embedding cost

        def search(text, depth, filters, _name=name):
            return retriever.search(text, depth, _name, filters)

        r = evaluate(questions, search, k=args.k)
        r["index"] = _index_meta(meta[name])
        results[name] = r
        o = r["overall"]
        print(
            f"{name:28} hit@5={o[f'hit@{args.k}']:.3f} recall@5={o[f'recall@{args.k}']:.3f} "
            f"mrr@10={o['mrr@10']:.3f} ndcg@5={o[f'ndcg@{args.k}']:.3f} "
            f"ctx={r['context_tokens_top_k_mean']} p95={r['latency_ms']['p95']}ms leaks={len(r['access_leaks_with_employee_filter'])}"
        )

    run = args.run_name or f"semantic_{args.split}_{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    _write(args, settings, dataset, questions, run, results)
    return 0


def _index_meta(idx: RetrievalIndex) -> dict:
    return {
        "name": idx.name,
        "strategy": idx.chunk_strategy,
        "chunk_size": idx.chunk_size,
        "overlap": idx.chunk_overlap,
        "context": idx.prepend_context,
        "chunks": idx.chunk_count,
        "truncated_chunks": idx.truncated_chunk_count,
        "model": idx.embedding_model,
        "dimension": idx.dimension,
    }


def _compare_methods(args, settings, factory, indexing, semantic, dataset, questions) -> int:
    with factory() as s:
        idx = (
            s.scalar(select(RetrievalIndex).where(RetrievalIndex.name == args.indexes))
            if args.indexes
            else indexing.active_index(s)
        )
    if idx is None:
        print("no such index / no active index", file=sys.stderr)
        return 2
    rrf_k = args.rrf_k or settings.rrf_k
    cand = args.candidates or settings.hybrid_candidates
    depth = args.rerank_depth or settings.rerank_depth
    bm25 = BM25Retriever(factory, indexing)
    fts = PgFullTextRetriever(factory, indexing)
    reranker = CrossEncoderReranker(settings.reranker_model, device=settings.embedding_device)
    reranker.score("warm-up", ["load the model before timing"])
    base = {
        "semantic": semantic,
        "bm25": bm25,
        "fts": fts,
        "hybrid": HybridRetriever(semantic, bm25, rrf_k=rrf_k, candidates=cand),
        "hybrid_fts": HybridRetriever(semantic, fts, rrf_k=rrf_k, candidates=cand),
    }
    results = {}
    for m in args.methods.split(","):
        if m not in METHODS:
            print(f"unknown method {m}", file=sys.stderr)
            return 2
        r_ = base[m.removesuffix("_rerank")]
        if m.endswith("_rerank"):
            r_ = RerankedRetriever(r_, reranker, depth)
        label = m
        if m.startswith("hybrid"):
            label += f"[k={rrf_k},cand={cand}]"
        if m.endswith("_rerank"):
            label += f"[depth={depth}]"
        r_.search("warm-up query", 5, idx.name)  # warm caches (BM25 model, DB connection)
        semantic.encoder.clear_cache()

        def search(text, d, filters, _r=r_):
            return _r.search(text, d, idx.name, filters)

        r = evaluate(questions, search, k=args.k)
        r["index"] = _index_meta(idx)
        r["method"] = {"name": m, "rrf_k": rrf_k, "candidates": cand, "rerank_depth": depth}
        results[label] = r
        o = r["overall"]
        print(
            f"{label:44} hit@5={o[f'hit@{args.k}']:.3f} recall@5={o[f'recall@{args.k}']:.3f} "
            f"mrr@10={o['mrr@10']:.3f} ndcg@5={o[f'ndcg@{args.k}']:.3f} "
            f"p95={r['latency_ms']['p95']}ms leaks={len(r['access_leaks_with_employee_filter'])}"
        )
    run = args.run_name or f"methods_{args.split}_{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    _write(args, settings, dataset, questions, run, results)
    return 0


def _write(args, settings, dataset, questions, run, results) -> None:
    args.out_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "run": run,
        "generated_at": datetime.now(UTC).isoformat(),
        "split": args.split,
        "dataset_version": dataset.version,
        "corpus_version": dataset.corpus_version,
        "questions": len(questions),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "database": make_engine(settings.database_url).dialect.name,
            "device": settings.embedding_device,
            "embedding_model": settings.embedding_model,
            "reranker_model": settings.reranker_model,
        },
        "results": results,
    }
    (args.out_dir / f"{run}.json").write_text(json.dumps(report, indent=2, default=str), "utf-8")
    (args.out_dir / f"{run}.md").write_text(_markdown(report, args.k), "utf-8")
    print(f"report: {args.out_dir / (run + '.md')}")


def _markdown(report: dict, k: int) -> str:
    lines = [
        f"# Retrieval evaluation: {report['run']}",
        "",
        f"Split: **{report['split']}** ({report['questions']} questions), dataset "
        f"v{report['dataset_version']}, corpus v{report['corpus_version']}, "
        f"generated {report['generated_at']}.",
        "",
        f"| Run | Chunks | Trunc. | Hit@{k} | Recall@{k} | Precision@{k} | MRR@10 | "
        f"nDCG@{k} | Recall@1 | Ctx tokens@{k} | Mean ms | p95 ms | Leaks |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, r in report["results"].items():
        o, i, lat = r["overall"], r["index"], r["latency_ms"]
        lines.append(
            f"| {name} | {i['chunks']} | {i['truncated_chunks']} | {o[f'hit@{k}']:.3f} | "
            f"{o[f'recall@{k}']:.3f} | {o[f'precision@{k}']:.3f} | {o['mrr@10']:.3f} | "
            f"{o[f'ndcg@{k}']:.3f} | {o['recall@1']:.3f} | {r['context_tokens_top_k_mean']} | "
            f"{lat['mean']} | {lat['p95']} | "
            f"{len(r['access_leaks_with_employee_filter'])} |"
        )
    for name, r in report["results"].items():
        lines += [
            "",
            f"## {name}: by category",
            "",
            f"| Category | n | Hit@{k} | Recall@{k} | MRR@10 | nDCG@{k} |",
            "|---|---|---|---|---|---|",
        ]
        for cat, m in r["by_category"].items():
            lines.append(
                f"| {cat} | {m['n']} | {m[f'hit@{k}']:.3f} | {m[f'recall@{k}']:.3f} | "
                f"{m['mrr@10']:.3f} | {m[f'ndcg@{k}']:.3f} |"
            )
        t = r["top1_score"]
        lines += [
            "",
            f"Top-1 score (method-specific scale): answerable mean {t['answerable_mean']} (min "
            f"{t['answerable_min']}), unanswerable mean {t['unanswerable_mean']} (max "
            f"{t['unanswerable_max']}).",
        ]
    lines += [
        "",
        "Metrics are averaged over answerable questions with full access; leaks count "
        "questions where a confidential/restricted chunk was returned under employee access. "
        "Ctx tokens = mean model tokens in the top-k chunks (what an LLM prompt would carry). "
        "Labels are per section, so a chunk spanning many sections counts as relevant if it "
        "contains the labelled section: large chunks score well on recall but carry far more "
        "irrelevant text, which precision and context tokens expose.",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
