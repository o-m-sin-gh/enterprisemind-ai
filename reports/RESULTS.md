# Verified Results

Only numbers produced by scripts in this repository appear here, with the command that
produced them. Rows for later phases stay "not measured" until they are.

Last updated: 2026-12-13 (Phase 1)

## Measurement environment

Cloud Linux container (x86_64, 4 vCPU, 16 GB RAM), Python 3.13.18, PostgreSQL 16 +
pgvector in Docker. Timings on your Windows laptop will differ.

## Corpus and ingestion (Phase 1)

| Metric | Value | Source |
|---|---|---|
| Documents in manifest | 24 (14 MD, 5 TXT, 5 PDF) | `data/documents/manifest.yaml` |
| Documents ingested successfully | 24 / 24 (0 failed) | `python scripts/ingest_corpus.py` |
| Structural sections extracted | 202 | `reports/ingestion/ingestion_report.json` |
| Tokens (regex approximation, not model tokens) | 7,828 total; 157–577 per document | same |
| Ingestion time per document (validate → persist) | mean 9.78 ms, median 8.14 ms, max 23.88 ms | same |
| Re-run of the same corpus | 24 duplicates detected, 0 re-ingested | same script, second run |
| Corpus version | 0.1.0 | manifest |

## Tests

| Suite | Result | Command |
|---|---|---|
| Unit + API (SQLite) | 50 passed, 1 skipped (integration) | `pytest` |
| Including PostgreSQL + pgvector integration | 51 passed | `pytest` with `TEST_DATABASE_URL` set |
| Line coverage (`enterprisemind` + `app`, unit run) | 94% | `pytest --cov=enterprisemind --cov=app` |
| Lint / format | clean | `ruff check .`, `ruff format --check .` |
| Docker Compose stack | `/health` ok, `/ready` reports database ok, schema ok, pgvector 1.0.0 | `docker compose up -d --build` |

CI (`.github/workflows/ci.yml`) is defined but has not run yet, because the repository has
not been pushed to GitHub.

## Not measured yet (later phases)

Indexed chunks · embedding model and dimensions · retrieval evaluation queries ·
keyword / semantic / hybrid Recall@5 · reranked MRR · retrieval latency · answer
faithfulness · citation accuracy · intent dataset size, accuracy and macro-F1 · functional
agents · MCP tools · agent task completion · unauthorized-access test results ·
end-to-end response latency.
