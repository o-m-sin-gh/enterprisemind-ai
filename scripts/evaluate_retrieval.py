"""Evaluate semantic retrieval indexes on the retrieval evaluation set.

Writes reports/retrieval/<run>.json (full per-question detail) and <run>.md (summary).

Examples (PowerShell):
    python scripts\\evaluate_retrieval.py --split dev                 # every ready index
    python scripts\\evaluate_retrieval.py --split heldout --indexes structure-200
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
from enterprisemind.retrieval.indexing import IndexingService
from enterprisemind.retrieval.semantic import SemanticRetriever

DATASET = PROJECT_ROOT / "data" / "evaluation" / "retrieval_v1.yaml"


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
    args = ap.parse_args(argv)

    settings = get_settings()
    factory = make_session_factory(make_engine(settings.database_url))
    encoder = SentenceTransformerEncoder(settings.embedding_model, device=settings.embedding_device)
    retriever = SemanticRetriever(factory, IndexingService(factory, encoder))
    dataset = load_eval_dataset(args.dataset)
    questions = dataset.split(args.split)

    with factory() as s:
        q = select(RetrievalIndex).where(RetrievalIndex.status == "ready")
        rows = s.scalars(q.order_by(RetrievalIndex.created_at)).all()
    wanted = args.indexes.split(",") if args.indexes else [r.name for r in rows]
    meta = {r.name: r for r in rows}

    encoder.encode(["warm-up"])  # load the model before timing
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
        idx = meta[name]
        r["index"] = {
            "name": name,
            "strategy": idx.chunk_strategy,
            "chunk_size": idx.chunk_size,
            "overlap": idx.chunk_overlap,
            "context": idx.prepend_context,
            "chunks": idx.chunk_count,
            "truncated_chunks": idx.truncated_chunk_count,
            "model": idx.embedding_model,
            "dimension": idx.dimension,
        }
        results[name] = r
        o = r["overall"]
        print(
            f"{name:28} hit@5={o[f'hit@{args.k}']:.3f} recall@5={o[f'recall@{args.k}']:.3f} "
            f"mrr@10={o['mrr@10']:.3f} ndcg@5={o[f'ndcg@{args.k}']:.3f} "
            f"ctx={r['context_tokens_top_k_mean']} p95={r['latency_ms']['p95']}ms leaks={len(r['access_leaks_with_employee_filter'])}"
        )

    run = args.run_name or f"semantic_{args.split}_{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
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
        },
        "results": results,
    }
    (args.out_dir / f"{run}.json").write_text(json.dumps(report, indent=2, default=str), "utf-8")
    (args.out_dir / f"{run}.md").write_text(_markdown(report, args.k), "utf-8")
    print(f"report: {args.out_dir / (run + '.md')}")
    return 0


def _markdown(report: dict, k: int) -> str:
    lines = [
        f"# Retrieval evaluation: {report['run']}",
        "",
        f"Split: **{report['split']}** ({report['questions']} questions), dataset "
        f"v{report['dataset_version']}, corpus v{report['corpus_version']}, "
        f"generated {report['generated_at']}.",
        "",
        f"| Index | Chunks | Trunc. | Hit@{k} | Recall@{k} | Precision@{k} | MRR@10 | "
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
            f"Top-1 cosine score: answerable mean {t['answerable_mean']} (min "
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
