# Technical Decision Log

Format: context → decision → consequences. Newest last.

## D-001 PostgreSQL + pgvector from day one (2026-12-13)

- **Context:** The brief allows SQLite for an initial prototype, but there was no existing
  prototype to preserve.
- **Decision:** Target PostgreSQL 16 + pgvector immediately, schema managed by Alembic.
  The SQLAlchemy models use portable types (UUID strings, JSON) so unit tests run on SQLite.
- **Consequences:** No later migration from SQLite. A separate integration test runs on real
  Postgres. Postgres-only features (tsvector, vector columns) arrive in Phase 2/3 migrations.

## D-002 Library/API separation (2026-12-13)

- **Decision:** `src/enterprisemind` holds all logic and never imports FastAPI; `backend/app`
  is a thin HTTP layer. Services take a session factory and settings via constructor.
- **Consequences:** Scripts, tests, the MCP server and agents can reuse the same services
  without HTTP. Easy to unit test.

## D-003 Structure-preserving sections before chunking (2026-12-13)

- **Context:** Citations need page numbers and section headings.
- **Decision:** Phase 1 stores one `document_sections` row per (heading, page). A section
  never spans two pages. Phase 2 chunks sections into token windows and inherits the metadata.
- **Consequences:** Some sections are split at page boundaries (e.g. handbook section 10).
  The Phase 2 chunker may merge across a page break and keep a page range.

## D-004 Validation before persistence, failures recorded after (2026-12-13)

- **Decision:** Type/size/encoding problems raise `ValidationError` and create no rows
  (HTTP 413/415/422). Problems found during parsing (corrupted, encrypted, no extractable
  text) are stored as `failed` with a stable error code such as `corrupted_file`.
  Unexpected exceptions store only `internal_error: <ExceptionType>`.
- **Consequences:** The knowledge base can show which files need attention without leaking
  internals. Rejected junk never pollutes the database.

## D-005 Duplicate detection with SHA-256 + UNIQUE constraint (2026-12-13)

- **Decision:** Checksum the raw bytes; check before insert; `UNIQUE(checksum_sha256)`
  handles concurrent uploads (the loser gets `IntegrityError` and returns the winner).
- **Consequences:** Exact duplicates only. Near-duplicates (same text, different PDF bytes)
  are not detected yet; a text-level hash or MinHash could be added later.

## D-006 Content sniffing and server-generated storage names (2026-12-13)

- **Decision:** Extension allowlist plus magic-byte check (`%PDF-`), NUL-byte and UTF-8
  checks for text. Files are stored as `<uuid><ext>`; the user's filename is only metadata.
- **Consequences:** Renamed binaries are rejected; path traversal through filenames is not
  possible. PyMuPDF is used for text extraction only (no JavaScript/forms execution).

## D-007 Header/footer removal by repeated edge lines (2026-12-13)

- **Decision:** A line is a running header/footer if, after replacing digits with `#`, it
  appears in the first/last 2 lines of at least 60% of pages (min 2 pages).
- **Consequences:** Removes "Page 3 of 9" style footers and running titles while leaving
  body text that happens to repeat. Single-page PDFs keep their header (can't be detected).

## D-008 PDF heading detection by font size, computed after removing edges (2026-12-13)

- **Decision:** Body size = font size carrying the most characters; sizes ≥ 1.15 × body
  become heading levels (largest = level 1). The body size is computed *after* excluding
  header/footer lines.
- **Why the second part:** A test with a short PDF showed the small header/footer text
  outweighing the body, which turned every body line into a "heading". Excluding edge lines
  fixed it.

## D-009 Keep the hyphen when re-joining line-end hyphenation (2026-12-13)

- **Context:** The first version joined `reim-\nbursement` → `reimbursement`, but this
  also turned the real compound `high-\ncost` into `highcost` in the travel policy PDF.
- **Decision:** Re-join the line but keep the hyphen. Soft hyphens (U+00AD) are removed.
- **Consequences:** Real compounds stay correct; layout-split words keep a stray hyphen,
  which hurts exact keyword matching on those few words less than corrupting compounds.

## D-010 Regex token counter in Phase 1 (2026-12-13)

- **Decision:** Count tokens with a deterministic regex (words + punctuation) behind a
  `TokenCounter` protocol. Phase 2 swaps in the embedding model's own tokenizer.
- **Consequences:** Phase 1 token counts are approximate statistics, labelled
  `tokens_total_regex_approx` in reports, and must not be compared with model token counts.

## D-011 Synchronous ingestion (2026-12-13)

- **Decision:** Ingest inside the request (in FastAPI's threadpool) rather than a job queue.
  Measured mean per-document time is ~11 ms on the 24-document corpus.
- **Consequences:** Simple and deterministic. When embeddings are added (Phase 2), long
  documents may take seconds; move to FastAPI background tasks or a worker (e.g. RQ/Celery
  with Redis) once measured latency justifies it. The status endpoint is already in place.

## D-012 Generated, deterministic PDFs (2026-12-13)

- **Decision:** PDF documents are rendered from Markdown sources by `scripts/build_corpus.py`
  with fixed metadata and `no_new_id=True`; generated PDFs are git-ignored.
- **Consequences:** Reviewable sources in git, realistic PDF artefacts for the parser, and
  identical checksums across runs (verified by `test_pdf_build_is_deterministic`).

## D-013 No authentication in Phase 1, ports bound to localhost (2026-12-13)

- **Decision:** Follow the roadmap (auth/RBAC in Phase 8) but bind Docker ports to
  `127.0.0.1` and document the limitation. Access level is still captured on every document.
- **Consequences:** The Phase 1 API must not be exposed on a network.
