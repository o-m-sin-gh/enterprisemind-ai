# Phase 1 Report: Foundation and Document Ingestion

Date: 2026-12-13 · Status: **complete** (all 12 acceptance criteria met)

## 1. Features implemented

- **Upload validation:** extension allowlist (PDF/TXT/MD), size limit (default 20 MB,
  streamed so oversized uploads are cut off early), PDF magic-byte check, UTF-8 and NUL-byte
  checks, so a renamed binary is rejected.
- **Duplicate detection:** SHA-256 of the raw bytes, enforced by a database UNIQUE
  constraint (safe under concurrent uploads).
- **Parsing:** PDF via PyMuPDF (font sizes → heading levels, page numbers, PDF metadata),
  Markdown (ATX headings, front matter, fenced code kept intact), plain text (ALL-CAPS and
  underlined headings).
- **Cleaning:** NFKC Unicode normalisation, zero-width/soft-hyphen removal, whitespace
  normalisation, line unwrapping that keeps list items, repeated header/footer removal,
  rule-based sentence segmentation. No stop-word removal or stemming (see concepts below).
- **Structure:** sections with heading, heading path ("Leave Policy > Annual Leave > Carry
  Forward"), level and page number; a section never spans two pages.
- **Status lifecycle:** pending → processing → completed / failed, stored on the document
  and on an `ingestion_jobs` row with per-step timings. Stable failure codes:
  `corrupted_file`, `encrypted_pdf`, `no_text_extracted`, `internal_error: <Type>`.
- **API:** upload, list (filters + pagination), get (optionally with sections), status,
  delete; `/health`, `/ready` (DB, schema, pgvector version); request IDs; consistent
  error bodies; JSON logs with no document content.
- **Data:** 24-document synthetic corpus, manifest with stable `doc_id`s, deterministic PDF
  generation, bulk ingestion script that writes a measured report.
- **Infrastructure:** Alembic migration, Docker Compose (Postgres + pgvector, API with
  health checks), GitHub Actions workflow (lint, tests, integration tests, Docker build).

## 2. Files created

```
pyproject.toml, requirements.txt, requirements-dev.txt, alembic.ini, docker-compose.yml,
.env.example, .gitignore, .dockerignore, README.md
configs/ingestion.yaml
src/enterprisemind/{__init__,config,logging_setup}.py
src/enterprisemind/db/{base,models,session}.py
src/enterprisemind/ingestion/{errors,validation,parser,cleaner,structure,tokens,pipeline,corpus}.py
backend/app/{main,state,deps}.py, backend/app/api/{health,documents}.py,
backend/app/schemas/documents.py, backend/Dockerfile
migrations/{env.py,script.py.mako}, migrations/versions/0001_phase1_documents_sections_ingestion_jobs.py
scripts/{build_corpus,ingest_corpus}.py, scripts/db-init/01-test-db.sql
data/documents/manifest.yaml, data/documents/corpus/*.md|*.txt (19), data/documents/pdf_sources/*.md (5)
tests/{conftest,test_validation,test_cleaner,test_parser,test_pipeline,test_api,test_corpus,test_postgres_integration}.py
.github/workflows/ci.yml
docs/{PLANNING,PROGRESS,DECISIONS,INTERVIEW_PREP,PHASE1_REPORT}.md, reports/RESULTS.md,
reports/ingestion/ingestion_report.json
```

## 3. Commands (Windows PowerShell)

```powershell
.\.venv\Scripts\Activate.ps1
docker compose up -d db
alembic upgrade head
python scripts\build_corpus.py
python scripts\ingest_corpus.py
pytest
uvicorn app.main:app --app-dir backend --reload   # then open http://127.0.0.1:8000/docs
```

## 4. Expected behaviour

- `ingest_corpus.py` prints one line per document and ends with
  `24 ingested, 0 duplicate(s), 0 failed, 0 missing`. A second run reports 24 duplicates.
- `/ready` returns `{"status": "ready", "checks": {"database": "ok", "schema": "ok", "pgvector": "<version>"}}`.
- Uploading an `.exe` returns 415 `unsupported_type`; a broken PDF returns 201 with
  `"status": "failed"` and an error code visible at `/status`.

## 5. Actual execution results

Measured in a Linux cloud container (Python 3.13, PostgreSQL 16 + pgvector in Docker):

| Check | Result |
|---|---|
| Corpus ingestion | 24/24 completed, 0 failed, 202 sections, 7,828 regex tokens |
| Per-document ingestion time | mean 9.78 ms, median 8.14 ms, max 23.88 ms |
| Second run | 24 duplicates detected |
| Docker Compose | API and DB healthy; `/ready` showed pgvector 1.0.0; container ingestion of the corpus succeeded; data persisted across container recreation |
| Alembic | upgrade, downgrade, re-upgrade OK; `alembic check` reports no drift between models and migration |
| README Option B on a fresh database with `.env.example` defaults | migrations, ingestion and all 51 tests passed |

Not executed: the Windows-specific commands themselves (the build ran on Linux), and the
GitHub Actions workflow (the repository has not been pushed yet).

## 6. Tests performed

51 tests: 50 unit/API tests on SQLite + 1 integration test on PostgreSQL + pgvector, all
passing. Coverage of `enterprisemind` and `app` from the unit run: 94%.

| File | What it proves |
|---|---|
| test_validation.py | allowlist, size limit, magic bytes, encoding, NUL bytes, path-like names, checksum |
| test_cleaner.py | Unicode/whitespace normalisation, numbers preserved, hyphen handling, header/footer detection, sentence split, tokenizer |
| test_parser.py | Markdown heading paths and code blocks, TXT heading inference, BOM, PDF headings + page numbers + header/footer removal, page-boundary sections, corrupted and text-less PDFs |
| test_pipeline.py | end-to-end ingestion, duplicates, no rows on validation errors, failed-status recording, unexpected errors without details, delete cascade + file removal, prompt-injection text stored as inert data |
| test_api.py | health/ready, request-ID propagation, full CRUD flow, 200 duplicate, 413/415/422/404, failed parse visible via API |
| test_corpus.py | manifest validity and completeness, synthetic notice on every file, deterministic PDF build, full corpus ingests |
| test_postgres_integration.py | migrations on Postgres, pgvector extension, dedupe, DB-level CHECK constraint |

## 7. Evaluation metrics

None yet: retrieval does not exist in Phase 1. Ingestion statistics above are operational
measurements, not quality metrics.

## 8. Known limitations

- No authentication/authorisation yet (Phase 8); API bound to localhost.
- Token counts are a regex approximation, not model tokens.
- No OCR: scanned PDFs fail with `no_text_extracted` (by design, clearly reported).
- PDF heading detection depends on font size; PDFs that mark headings only with bold at
  body size will be read as paragraphs. Tables are extracted as plain text lines.
- Exact-byte deduplication only; the same text in a different file format is not detected.
- Synchronous ingestion; fine for small documents, revisit when embeddings add latency.
- Documents are short (157–577 regex tokens), so the corpus should grow before chunk-size
  experiments mean much.
- DOCX/HTML/CSV parsers are not implemented yet.

## 9. Remaining issues

- Push the repository to GitHub so CI runs.
- Phase 2 will download models from Hugging Face on first run.

## 10. Concepts learned (short version; details in INTERVIEW_PREP.md)

Untrusted-input handling, content sniffing, cryptographic hashing for deduplication,
Unicode normalisation forms, tokenization vs stemming vs lemmatisation vs normalisation,
sentence segmentation, document structure for citations, idempotent ingestion, database
constraints as the last line of defence, migrations, liveness vs readiness.

## 11. Interview questions for this phase

See INTERVIEW_PREP.md, Phase 1 section.

## 12. Acceptance criteria status

| # | Criterion | Status |
|---|---|---|
| AC-1 | Pinned deps, config, `.env.example`, no secrets | Met |
| AC-2 | Postgres + pgvector via Compose, Alembic schema | Met |
| AC-3 | 20–30 docs, ≥3 formats, validated manifest | Met (24 docs, 3 formats) |
| AC-4 | Validation and rejection rules | Met |
| AC-5 | Checksum dedupe with UNIQUE constraint | Met |
| AC-6 | Pages + headings preserved, headers/footers removed | Met |
| AC-7 | Cleaning, sentences, token counts | Met (token counts approximate, see D-010) |
| AC-8 | Status lifecycle, graceful failures | Met |
| AC-9 | Document endpoints, request IDs, error bodies | Met |
| AC-10 | Full corpus ingests, measured report | Met |
| AC-11 | Tests pass; CI defined | Met locally; CI not yet run on GitHub |
| AC-12 | Progress, decisions, interview prep docs | Met |

## 13. Next phase: Phase 2 (semantic retrieval)

1. Write the first 60 retrieval evaluation questions (45 dev, 15 held-out) before building
   retrieval, following PLANNING §9.
2. Token-aware chunking (fixed, recursive, structure-aware) using the embedding model's
   tokenizer; start at 400–600 tokens with 50–100 overlap and measure.
3. Sentence Transformer embeddings (`all-MiniLM-L6-v2`, 384-d, normalised) with batch
   encoding and model-version tracking.
4. Migration 0002: `document_chunks` with a `vector(384)` column, embedding model id.
5. Exact cosine search with access-level/department filters; `POST /api/v1/search/semantic`.
6. Evaluation script: Recall@5, Hit@5, MRR, nDCG@5, mean/p95 latency on the dev set.
