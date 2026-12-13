# Verified Results

Only numbers produced by scripts in this repository appear here, with the command that
produced them. Rows for later phases stay "not measured" until they are.

Last updated: 2026-12-13 (Phase 2)

## Measurement environment

Cloud Linux container (x86_64, 4 vCPU, 16 GB RAM, CPU inference only), Python 3.13.18,
PostgreSQL 16 + pgvector in Docker. Timings on your Windows laptop will differ.

## Corpus and ingestion (Phase 1)

| Metric | Value | Source |
|---|---|---|
| Documents in manifest | 24 (14 MD, 5 TXT, 5 PDF) | `data/documents/manifest.yaml` |
| Documents ingested successfully | 24 / 24 (0 failed) | `python scripts/ingest_corpus.py` |
| Structural sections extracted | 204 (202 before the Phase 2 bold-heading fix) | `reports/ingestion/ingestion_report.json` |
| Tokens (regex approximation) | 7,808 total | same |
| Tokens (all-MiniLM-L6-v2 WordPiece) | 8,410 total section text | measured in Phase 2 |
| Ingestion time per document (validate → persist) | mean 13.65 ms, median 10.89 ms, max 33.57 ms (latest run) | same |
| Re-run of the same corpus | 24 duplicates detected, 0 re-ingested | same script, second run |
| Corpus version | 0.1.0 | manifest |

## Semantic retrieval (Phase 2)

| Metric | Value | Source |
|---|---|---|
| Embedding model / dimension | sentence-transformers/all-MiniLM-L6-v2, 384-d, normalised, max 254 content tokens | `configs/retrieval.yaml` |
| Active index | structure-aware, 200 tokens incl. context, 40 overlap: 204 chunks, 0 truncated | `scripts/build_index.py` |
| Index build time (24 docs, CPU) | 2.4 s | same |
| Evaluation questions | 60 (45 dev, 15 held-out); 40 / 13 answerable scored | `data/evaluation/retrieval_v1.yaml` |
| Dev: Hit@5 / Recall@5 / MRR@10 / nDCG@5 | 0.975 / 0.852 / 0.859 / 0.805 | `reports/retrieval/semantic_dev_chunking_comparison.md` |
| Held-out (run once): Hit@5 / Recall@5 / MRR@10 / nDCG@5 | 1.000 / 0.923 / 0.910 / 0.890 (13 questions) | `reports/retrieval/semantic_heldout_structure-200-40.md` |
| Retrieval latency (query embedding + search), dev | mean 23.3 ms, p95 31.4 ms | same as dev |
| Context-line ablation (dev MRR@10) | 0.859 with vs 0.735 without | dev report |
| Access leaks under employee filter | 0 of 60 questions, all 6 indexes | dev + held-out reports |

## Tests

| Suite | Result | Command |
|---|---|---|
| Unit + API (SQLite, hashing encoder) | 93 passed, 6 skipped | `pytest` |
| Including PostgreSQL + pgvector integration and real-model tests | 99 passed | `pytest` with `TEST_DATABASE_URL` and `EM_RUN_MODEL_TESTS=1` |
| Lint / format | clean | `ruff check .`, `ruff format --check .` |
| Docker Compose stack (Phase 1) | `/health` ok, `/ready` reports database ok, schema ok, pgvector 1.0.0 | `docker compose up -d --build` |
| Docker Compose stack (Phase 2) | API image built with `PRELOAD_MODEL=false`; container healthy; `/ready` ok; `POST /api/v1/search/semantic` returned ranked hits (warm query 54.6 ms total; first query 11.3 s incl. model load). The default `PRELOAD_MODEL=true` build failed in the sandbox while downloading model weights (network); not verified elsewhere | `docker compose build --build-arg PRELOAD_MODEL=false api` then `docker compose up -d` |

CI (`.github/workflows/ci.yml`) is defined but has not run yet, because the repository has
not been pushed to GitHub.

## Not measured yet (later phases)

Keyword and hybrid Recall@5 · reranked MRR · answer
faithfulness · citation accuracy · intent dataset size, accuracy and macro-F1 · functional
agents · MCP tools · agent task completion · unauthorized-access test results ·
end-to-end response latency.
