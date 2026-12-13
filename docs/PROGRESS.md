# Development Progress

| Phase | Status | Notes |
|---|---|---|
| 1 Foundation and ingestion | **Complete** (2026-12-13) | See PHASE1_REPORT.md |
| 2 Semantic retrieval | Next | Chunking, embeddings, pgvector, eval set v1 |
| 3 Hybrid retrieval and reranking | Not started | |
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

## Open items carried forward

- Push to GitHub so CI runs (the repository is local only so far).
- Phase 2 needs to download Hugging Face models (`all-MiniLM-L6-v2`, ~90 MB) on first run.
- Expand the corpus with longer documents before chunk-size experiments (PLANNING §8.2).
