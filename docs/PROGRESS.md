# Development Progress

| Phase | Status | Notes |
|---|---|---|
| 1 Foundation and ingestion | **Complete** (2026-12-13) | See PHASE1_REPORT.md |
| 2 Semantic retrieval | **Complete** (2026-12-13) | See PHASE2_REPORT.md |
| 3 Hybrid retrieval and reranking | Next | FTS/BM25, RRF, cross-encoder (model already cached) |
| 4 RAG | Not started | |
| 5 Custom NLP models | Not started | |
| 6 Agentic AI | Not started | |
| 7 MCP and enterprise tools | Not started | |
| 8 Security and approvals | Not started | |
| 9 Frontend | Not started | |
| 10 Evaluation and LLMOps | Not started | |
| 11 Deployment and documentation | Not started | Docker + CI skeleton exists from Phase 1 |

## Log

### 2026-12-13: Phase 1

- Created the repository skeleton, pinned dependencies, configuration (`configs/ingestion.yaml`,
  `.env.example`), Docker Compose (PostgreSQL 16 + pgvector, API), CI workflow.
- Authored 24 synthetic documents for the fictional Orbitra Solutions with a validated manifest;
  PDFs are generated deterministically from Markdown sources.
- Implemented ingestion: validation, SHA-256 dedupe, PDF/MD/TXT parsing, cleaning,
  header/footer removal, heading-aware sections with page numbers, token/sentence counts,
  status lifecycle and per-step timings.
- Implemented FastAPI document endpoints, request IDs, structured logging, `/health`, `/ready`.
- Alembic migration 0001 (verified upgrade/downgrade and `alembic check` on PostgreSQL).
- 51 tests passing (50 unit/API + 1 PostgreSQL integration); full corpus ingests with 0 failures.
- Bugs found by tests and fixed: PDF body font size skewed by header/footer text on short
  PDFs (D-008); hyphen joining corrupted real compounds such as "high-cost" (D-009);
  project root detection broke inside the Docker image (fixed with `EM_PROJECT_ROOT`).

### 2026-12-13: Phase 2

- Wrote retrieval evaluation set v1 (60 questions, 45 dev / 15 held-out) before building retrieval.
- Implemented token-aware chunking (fixed, recursive, structure-aware), MiniLM embeddings,
  migration 0002 (retrieval indexes + pgvector chunks + lifecycle status), exact semantic
  search with SQL-level filters, search/reindex/index-list endpoints, auto-indexing on upload.
- Compared 6 chunking configs on dev; chose structure-200-40; ran held-out once.
- 99 tests passing (incl. pgvector-vs-numpy ranking equality and real-model tests).
- Fixed: bold PDF subheadings not detected (D-014); evaluation latency was unfair because
  later indexes reused cached query embeddings (cache now cleared per index).

## Open items carried forward

- Push to GitHub so CI runs (the repository is local only so far).
- Expand the corpus with longer documents before chunk-size experiments (PLANNING §8.2).
