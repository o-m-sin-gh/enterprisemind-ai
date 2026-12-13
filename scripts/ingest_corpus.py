"""Bulk-ingest the synthetic corpus described in data/documents/manifest.yaml.

Writes reports/ingestion/ingestion_report.json with *measured* statistics (documents,
sections, tokens, per-step timings, failures). Re-running is safe: documents whose bytes are
already stored are reported as duplicates and skipped.

Usage (PowerShell):
    python scripts/build_corpus.py      # render the PDFs first
    python scripts/ingest_corpus.py
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from enterprisemind import __version__
from enterprisemind.config import PROJECT_ROOT, get_settings
from enterprisemind.db.session import make_engine, make_session_factory
from enterprisemind.ingestion.corpus import load_manifest
from enterprisemind.ingestion.pipeline import DocumentMetadataIn, IngestionService

DOCS = PROJECT_ROOT / "data" / "documents"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Ingest the synthetic corpus")
    ap.add_argument("--manifest", type=Path, default=DOCS / "manifest.yaml")
    ap.add_argument("--corpus-dir", type=Path, default=DOCS / "corpus")
    ap.add_argument(
        "--report",
        type=Path,
        default=PROJECT_ROOT / "reports" / "ingestion" / "ingestion_report.json",
    )
    args = ap.parse_args(argv)

    settings = get_settings()
    manifest = load_manifest(args.manifest)
    engine = make_engine(settings.database_url)
    service = IngestionService(make_session_factory(engine), settings)

    rows, failures, missing = [], [], []
    t0 = time.perf_counter()
    for entry in manifest.documents:
        path = args.corpus_dir / entry.filename
        if not path.exists():
            missing.append(entry.filename)
            continue
        meta = DocumentMetadataIn(
            title=entry.title,
            department=entry.department,
            access_level=entry.access_level,
            version=entry.version,
            created_on=entry.created_on,
            updated_on=entry.updated_on,
            external_id=entry.doc_id,
            lifecycle_status="superseded" if entry.status == "superseded" else "active",
            extra={
                "manifest_status": entry.status,
                "supersedes": entry.supersedes,
                "tags": entry.tags,
                "corpus_version": manifest.corpus_version,
            },
        )
        res = service.ingest_bytes(path.read_bytes(), entry.filename, meta)
        total_ms = round(sum(res.timings_ms.values()), 3) if res.timings_ms else None
        rows.append(
            {
                "doc_id": entry.doc_id,
                "file": entry.filename,
                "status": res.status,
                "duplicate": res.duplicate,
                "sections": res.section_count,
                "tokens": res.token_count,
                "total_ms": total_ms,
                "error": res.error,
            }
        )
        flag = "dup " if res.duplicate else ""
        print(
            f"{entry.doc_id:12} {entry.filename:38} {flag}{res.status:10} "
            f"sections={res.section_count:3} tokens={res.token_count:5}"
        )
        if res.status == "failed":
            failures.append(entry.doc_id)
    wall = round(time.perf_counter() - t0, 3)

    fresh = [r for r in rows if not r["duplicate"] and r["status"] == "completed"]
    times = [r["total_ms"] for r in fresh if r["total_ms"] is not None]
    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "app_version": __version__,
        "corpus_version": manifest.corpus_version,
        "database_dialect": engine.dialect.name,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor() or platform.machine(),
        },
        "manifest_documents": len(manifest.documents),
        "missing_files": missing,
        "ingested_this_run": len(fresh),
        "duplicates_skipped": sum(r["duplicate"] for r in rows),
        "failed": failures,
        "sections_total": sum(r["sections"] for r in fresh),
        "tokens_total_regex_approx": sum(r["tokens"] for r in fresh),
        "per_document_ms": {
            "mean": round(statistics.mean(times), 2) if times else None,
            "median": round(statistics.median(times), 2) if times else None,
            "max": round(max(times), 2) if times else None,
        },
        "wall_clock_s": wall,
        "documents": rows,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(
        f"\n{len(fresh)} ingested, {report['duplicates_skipped']} duplicate(s), "
        f"{len(failures)} failed, {len(missing)} missing. Report: {args.report}"
    )
    return 1 if failures or missing else 0


if __name__ == "__main__":
    sys.exit(main())
