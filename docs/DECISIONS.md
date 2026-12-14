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

## D-014 Bold body-size PDF lines can be headings (Phase 2)

- **Context:** While labelling evaluation questions, "5.2 Health Insurance" in the handbook PDF
  turned out to be merged into the body: subheadings were bold but only 4% larger than body
  text, below the 1.15× size threshold.
- **Decision:** A short, all-bold line at ≥ body size that does not end with sentence
  punctuation becomes the lowest heading level.
- **Consequences:** The handbook gains four subsections (204 sections in total, up from 202).
  Bold sentences inside paragraphs are unaffected (covered by a test).

## D-015 Chunk sizes are measured in the embedding model's tokens and capped by its limit

- **Context:** The brief suggests 400–600-token chunks, but all-MiniLM-L6-v2 reads at most
  256 WordPiece tokens including [CLS]/[SEP]. Anything longer is silently truncated.
- **Decision:** Count tokens with the model's own tokenizer, warn when a chunk size exceeds
  254, record a `truncated` flag per chunk, and choose the baseline from measurements.
- **Evidence:** fixed-256 and fixed-512 indexes truncated 23 of 46 and 19 of 26 chunks.
  400–600 tokens would only make sense with a longer-context embedding model (e.g. BGE-M3,
  E5-large with 512 tokens), which is a later experiment.

## D-016 Structure-aware chunks with a "Title > heading path" context line (Phase 2)

- **Decision:** Active index = structure-aware, 200 tokens (including the context line),
  40 overlap when a section must be split.
- **Evidence (dev, 40 scored questions):** best nDCG@5 (0.805) and about 225 context tokens per
  query vs 565–1,669 for the alternatives. Removing the context line lowered MRR@10 from 0.859
  to 0.735 with identical chunks.
- **Caveat:** differences of a few hundredths are within noise for this sample size.

## D-017 One table for all indexes, one row per embedding space (Phase 2)

- **Decision:** `document_chunks.embedding` is an un-dimensioned `vector`; each chunk belongs
  to a `retrieval_indexes` row that fixes model + dimension + chunking config. Queries always
  filter by index and refuse an index built by a different encoder. A partial unique index
  allows at most one active index.
- **Consequences:** Several configurations coexist for side-by-side evaluation, and a model
  upgrade is build-new-then-switch (zero downtime). An ANN index (HNSW) will need a per-index
  expression/partial index with a fixed dimension, e.g.
  `CREATE INDEX ... USING hnsw ((embedding::vector(384)) vector_cosine_ops) WHERE index_id = '...'`.

## D-018 Exact search first (Phase 2)

- **Decision:** No ANN index. ~200 chunks are scanned in well under the measured ~30 ms p95
  (most of which is query embedding on CPU).
- **Consequences:** Results are the true top-k, the reference that HNSW recall will be
  measured against once the corpus is large enough for ANN to matter.

## D-019 Access and lifecycle filters inside the SQL query (Phase 2)

- **Decision:** Access level, department, document and `lifecycle_status` filters are WHERE
  clauses evaluated before ranking; the default is public + internal and active documents only.
- **Consequences:** Restricted chunks are never scored for an unauthorised query, so they
  cannot leak through ranking or post-filtering bugs (0 leaks across 60 questions × 6 indexes).
  Superseded policies (Leave Policy v2.1) stay stored for audit but are not served by default.

## D-020 Section-level relevance labels (Phase 2)

- **Decision:** Label (doc_id, section heading), not chunk ids, and map retrieved chunks to the
  sections they cover.
- **Consequences:** Labels survive re-chunking, so every chunking config is scored on the same
  ground truth. Side effect: chunks covering many sections get credit for any of them, so
  large chunks look better on recall/MRR than they are. Precision@k and context tokens are
  reported next to them to expose this.

## D-021 Two keyword retrievers: in-memory BM25 and PostgreSQL full-text (Phase 3)

- **Decision:** Implement Okapi BM25 (k1 = 1.5, b = 0.75) over an in-memory inverted index
  built from the chunks of a retrieval index, and PostgreSQL FTS (`to_tsvector` + GIN index,
  `ts_rank_cd`, query lexemes OR-ed) as a second option. Both score only chunks permitted by
  the same SQL filters as semantic search.
- **Why:** BM25 is the textbook baseline and runs on any database; FTS keeps everything in
  Postgres. Measuring both answers "why not just use Postgres full-text?" with data.
- **Result (dev):** BM25 nDCG@5 0.728 vs FTS 0.580. `ts_rank_cd` has no IDF, so rare,
  informative terms (P1, 809) get no extra weight; BM25 became the default keyword side.
- **Consequences:** The BM25 model is cached per index and rebuilt when the index's chunk
  count or latest chunk time changes. IDF is computed over the whole index (including chunks
  a user may not see): a small statistical side channel, documented, never a content leak.
  At ~10^5+ chunks the in-memory index should move to FTS with a BM25 extension or a search engine.

## D-022 Fusion with Reciprocal Rank Fusion (Phase 3)

- **Decision:** Fuse semantic and keyword rankings with RRF (k = 60), 10 candidates per
  retriever (tuned on dev; 30 was worse).
- **Why:** Cosine and BM25 scores are on incomparable scales; RRF needs only ranks and has
  one parameter.
- **Consequences:** Hybrid alone did not clearly beat semantic on dev (nDCG@5 0.809 vs 0.805).
  It helped exact-identifier questions and hurt paraphrases. Reported as measured.

## D-023 Default pipeline: hybrid + cross-encoder rerank of the top 20 (Phase 3)

- **Decision:** `EM_RETRIEVAL_PIPELINE=hybrid_rerank`: semantic + BM25 → RRF → rerank
  20 candidates with `cross-encoder/ms-marco-MiniLM-L-6-v2` → top k. Fixed on dev
  (reports/retrieval/hybrid_dev_tuning.md) BEFORE the held-out split was run.
- **Why:** Best dev numbers (nDCG@5 0.855, Recall@5 0.908, MRR@10 0.901), tied with
  semantic + rerank. Hybrid was kept because it puts exact keyword matches into the
  candidate pool even when the embedding misses them.
- **Consequences:** p95 latency goes from ~32 ms to ~310 ms on CPU, almost all of it
  cross-encoder inference. Acceptable before an LLM call that will take seconds; a GPU or
  smaller depth (10: −0.008 nDCG, about 90 ms faster) are the levers if needed.

## D-024 One OpenAI-compatible client for Groq, OpenAI and Ollama (Phase 4)

- **Decision:** A small httpx client for `POST /chat/completions`, configured by
  `EM_LLM_PROVIDER` / `EM_LLM_MODEL` / `EM_LLM_API_KEY` / `EM_LLM_BASE_URL`. Groq is the default
  (free tier, fast, no GPU); OpenAI and Ollama (`llama3.2:3b`, CPU offline fallback) use the
  same code. A `hf_local` provider runs a transformers model in-process for offline evaluation.
  Replaces the original Gemini plan at the user's request.
- **Why:** All three hosted/local servers speak the same API, so one client, one set of tests,
  no vendor SDKs. Retries with exponential backoff on 408/429/5xx only; 4xx auth errors fail fast.
- **Security:** keys come only from `.env`/environment (`SecretStr`), are sent only in the
  Authorization header, and never appear in logs, exceptions or API responses (tested).
  Without a key the API still starts; `/api/v1/ask` returns 503 `llm_unavailable`.

## D-025 Grounded prompt with numbered sources, validated citations, strict mode (Phase 4)

- **Decision:** Sources are rendered as `[S1] (DOC-ID: Title > Section)` blocks inside a
  `<sources>` wrapper; the system prompt says sources are data, not instructions; tag-like text
  that could close the wrapper is removed from chunk content. Every `S#` the model cites is
  checked against the ids actually in the prompt. With `EM_RAG_REQUIRE_CITATIONS=true` an
  answer that cites nothing valid is replaced by the abstention text (the draft is kept for
  evaluation).
- **Evidence (dev, local Qwen2.5-1.5B):** prompt v2 (ids only as XML attributes) gave 62.5%
  false abstentions because the model answered correctly but did not cite; v3 (ids shown in the
  exact citation form + format reminder at the end of the user turn) cut that to 20%.
- **Consequences:** Strict mode trades some correct-but-uncited answers for never returning an
  unverifiable one. A stronger hosted model is expected to cite far more reliably (not measured
  here: no API key in the build sandbox).

## D-026 Pre-LLM abstention gate on the reranker score (Phase 4)

- **Decision:** If the best cross-encoder logit is below −7.5, answer "I don't know based on
  the available documents." without calling the LLM (`EM_RAG_MIN_RERANK_SCORE`).
- **Why:** On dev the 1.5B model answered 3 of 5 unanswerable questions with off-topic or wrong
  content. The gate was chosen by simulating thresholds on the dev answers (exact, because the
  gate runs before the LLM): at −7.5 correct abstention on unanswerable questions rose from
  2/5 to 4/5 at the cost of 1 answerable question (a correct answer with a very low score).
- **Caveat:** Tuned on only 5 unanswerable dev questions, so the exact value is fragile. It is
  model-independent (depends only on retrieval), so it carries over to Groq/OpenAI.

## D-027 Answer evaluation without an LLM judge (Phase 4)

- **Decision:** Measure abstention (false and correct), citation validity and relevance
  (cited chunk covers a labelled section), a lexical key-fact heuristic, latency and tokens,
  plus a manual review of every dev answer. No LLM-as-judge yet.
- **Why:** A judge needs a second (stronger) model and its own validation; the manual review
  showed the lexical heuristic both misses paraphrases and gives false credit (D11 contains the
  right words but draws the wrong conclusion), so it is reported next to the manual verdicts.

## D-028 Seven intents and a group-split synthetic dataset (Phase 5)

- **Decision:** Labels `knowledge_question`, `it_troubleshooting`, `it_action`, `hr_action`,
  `escalation`, `smalltalk`, `out_of_scope`, chosen to match the handlers that exist or are
  planned (RAG, IT/HR agents in Phase 6, a human). 546 hand-written seed utterances in 182
  paraphrase groups; splits are made **by group** (70/15/15, stratified), augmentation
  (casing, polite prefix/suffix, one typo) only on train. Two extra test sets: a 70-item
  challenge set written later to be harder, and the 60 Phase 2 retrieval questions as an
  external set.
- **Why:** Splitting by sentence would put paraphrases of a test item in train and inflate
  scores. The build script asserts zero group overlap and reports exact/near duplicates
  (external set: 1 exact, 4 near duplicates of training seeds, disclosed).
- **Caveat:** All utterances were written by one author, so even the challenge set shares
  their style. Real user messages will be messier; expect lower scores in production.

## D-029 Deployed intent model: MiniLM embeddings + logistic regression (Phase 5)

- **Decision:** Use `minilm_lr`, chosen on dev before any test split was run.
- **Evidence (dev, 78 items):** macro-F1 tfidf_lr 0.719, tfidf_svc 0.709, **minilm_lr 0.823**,
  distilbert (fine-tuned, 4 epochs to best) 0.810. Latency per query 6.5 ms vs 14.5 ms,
  training 13 s vs 248 s on CPU, and it reuses the embedding model the API already loads.
- **Why not DistilBERT:** No measurable gain on dev (one item ≈ 0.013 macro-F1) for 66M extra
  parameters, slower inference, and over-confidence (its max probability was ≥ 0.5 on every dev
  item, including all 13 errors), which makes confidence routing useless.

## D-030 Confidence routing with asymmetric thresholds (Phase 5)

- **Decision:** confidence < 0.5 → fall back to RAG; smalltalk/out-of-scope may skip
  retrieval only at ≥ 0.6; if p(escalation) ≥ 0.15 the reply carries an escalation notice even
  when another label wins. Only smalltalk and out-of-scope short-circuit; every other intent
  still goes through RAG (agents are Phase 6), with a notice.
- **Why:** Errors have different costs. A wrong short-circuit leaves the user with nothing;
  a missed escalation is serious; a false escalation notice costs one extra sentence.
- **Evidence (dev):** at 0.5, 78% of messages are routed by intent with 88.5% accuracy;
  short-circuit at 0.6 kept 15/18 correct with 0 wrong; escalation floor 0.15 flagged 7/9
  escalations with 7/69 false notices. Escalation was the weakest class (dev F1 0.47).

## D-031 Agents act only through validated service methods with injected identity (Phase 6)

- **Decision:** HR and IT agents call allow-listed tools (`agents/tools.py`) that wrap
  `HRService` / `ITService`. Each tool has a Pydantic argument model with `extra="forbid"`.
  The acting employee id is injected from the request context; no tool accepts an employee
  id from the model. There is no SQL, shell, file or free network tool.
- **Why:** The model is untrusted input. Business rules (balance, notice period, casual-leave
  limit, probation, overlap, eligibility, ownership of tickets) are enforced in code, so a
  wrong or manipulated model output produces an error message, not a bad record. Asking for
  another person's data cannot work because there is no parameter to pass it through.
- **Consequence:** Writes are limited to things that are themselves requests (a leave
  request pending manager approval, a ticket, an escalation, cancelling your own request).
  Access requests become tickets in `pending_approval`; the agent never grants access.

## D-032 Prompt-based JSON actions instead of native function calling (Phase 6)

- **Decision:** The model replies with one JSON object, `{"tool": ..., "args": ...}` or
  `{"final": ...}`, parsed by `agents/parse.py`; one repair attempt on invalid output.
- **Why:** It works identically on Groq, OpenAI, Ollama and the local transformers model used
  for offline evaluation (which has no function-calling API), and keeps the protocol
  visible for testing with a scripted fake LLM. Native tool calling would give more reliable
  formatting on hosted models; it is a later swap behind the same tool registry.

## D-033 LangGraph supervisor with loop guards in code (Phase 6)

- **Decision:** A `StateGraph` with nodes supervisor → knowledge | hr_agent | it_agent |
  smalltalk | decline; agents loop through a `tools` node. Guards: max 6 LLM calls, max 4 tool
  calls, at most one successful write per message, identical calls are not executed twice
  (two repeats end the run as `loop_detected`), one repair for invalid output, and the
  LangGraph recursion limit (30) as a backstop. Every run is stored in `agent_runs`.
- **Why:** Small models loop and repeat calls; limits must not depend on the model obeying
  the prompt. One write per message bounds the damage of a misread request and makes each
  change traceable to one user message.
- **Routing:** `it_troubleshooting` now goes to the IT agent (it can search documented fixes
  and offer a ticket); low-confidence messages still go to RAG.

## D-034 Verified-action summary appended by code (Phase 6)

- **Decision:** The reply ends with "Verified actions" generated from successful tool
  results, not from the model's text. If the model claims an action ("I have raised a
  ticket") and no write happened, the run is flagged `unverified_claim` and the reply says no
  record was changed.
- **Why:** The model's final text can be wrong; the database is the source of truth.

## D-035 Demo identity header until Phase 8 (Phase 6)

- **Decision:** `X-Employee-Id` selects the acting employee. It is not authentication.
- **Why:** Authentication and RBAC are Phase 8. The header lets the agents be built and
  tested now; the API stays bound to 127.0.0.1, and the code path (identity injected by the
  server, never by the model) is the same one a real token will use.

## D-036 MCP server on the official low-level SDK, schemas from Pydantic (Phase 7)

- **Decision:** Use `mcp==2.3.0` (`mcp.server.lowlevel.Server`) and generate each tool's input
  schema from the Pydantic argument model used for validation (`additionalProperties: false`).
- **Why:** The low-level server lets us reuse the existing registry instead of redeclaring
  tools with decorators; one schema source means discovery and validation cannot drift.

## D-037 Identity bound when the server starts (Phase 7)

- **Decision:** `EM_MCP_EMPLOYEE_ID` is required at start; no tool has an employee argument;
  one stdio process serves one employee.
- **Why:** Same rule as Phase 6: the model never supplies identity. With stdio, one process
  per user is the simplest correct binding. HTTP transport will take identity from a verified
  token instead (Phase 8).

## D-038 Guards split between agent and server (Phase 7)

- **Decision:** Conversation-dependent guards (other-employee writes, ticket/date grounding,
  loop and write-per-message limits) stay in the agent; allow-list, validation, identity,
  business rules and a per-session write cap are in the server.
- **Why:** The server never sees the conversation, so it cannot check grounding. Documented
  limitation: external MCP hosts skip the agent guards; Phase 8 approvals cover writes.

## D-039 Least-privilege server environment (Phase 7)

- **Decision:** The client passes an allow-listed environment (database, model and offline
  settings); the server builds `Settings(_env_file=None)`.
- **Why:** The tool server never needs LLM keys, so it should never hold them, even by reading
  `.env` from the working directory.

## D-040 Contract check and lazy connection in the client (Phase 7)

- **Decision:** On connect the client compares the server's tool names and schemas with the
  local registry and refuses a mismatch. The session opens on the first tool call that passes
  the agent guards.
- **Why:** A version mismatch should fail loudly, not produce odd tool errors. Starting a
  server costs about 0.9 s, so messages that need no tool should not pay it.

## D-041 In-process tools remain the default backend (Phase 7)

- **Decision:** `EM_AGENT_TOOL_BACKEND=local` by default; `mcp` is opt-in.
- **Why:** Results are identical (42/42 replay) and local is about 0.9 s faster per tool-using
  message. MCP is the integration surface for other hosts and the path to a separately
  deployed, separately permissioned tool service.

## D-042 Own login with scrypt + short-lived JWT, account re-read per request (Phase 8)

- **Decision:** `POST /api/v1/auth/login` (work email or employee id + password) returns an
  HS256 JWT (30 min; `sub`, `role`, `ver`, `iss`, `aud`, `jti`). Passwords are scrypt hashes
  (standard library). Every request re-reads the account: inactive accounts, a bumped
  `token_version` (logout, password change) or a changed role apply immediately. Five failed
  logins lock the account for 15 minutes; every failure returns the same message.
- **Why:** No external identity provider is available for a laptop demo. Re-reading the
  account trades one indexed lookup per request for real revocation without a token
  blacklist. The API refuses to start without a 32+ character `EM_JWT_SECRET`.
- **Not done:** SSO/OIDC, refresh tokens, MFA, per-IP rate limiting.

## D-043 RBAC as code: four roles, permissions, document grants (Phase 8)

- **Decision:** Roles employee, hr_manager, it_admin, sys_admin (PLANNING §1.2), each with a
  permission set and document grants (access level x department). Being a manager is a
  relationship checked by the leave service, not a role. Roles are changed only on the server
  (`scripts/manage_accounts.py`), never through the API.
- **Why:** Small, reviewable, testable (one table in `security/rbac.py`). A policy engine
  (OPA, Casbin) would be the next step for many roles.
- **Choice made for the demo data:** sys_admin manages documents and reads the audit log but
  has no grant for restricted HR documents (least privilege: running the system does not
  require reading salaries).

## D-044 Document scope enforced in SQL, requests can only narrow it (Phase 8)

- **Decision:** The role's grants become an OR of (level, department) conditions in the same
  SQL query as vector, BM25/FTS and hybrid retrieval, so restricted chunks never reach ranking,
  the reranker, the LLM or the reply. Request filters are intersected with the grants (asking
  for `restricted` without a grant matches nothing). Documents a role cannot read answer 404,
  like missing ones.
- **Why:** Filtering after retrieval leaks through scores, counts and context windows, and
  "ask for less" is the only safe direction for client-supplied filters. Before Phase 8 a
  client could ask for restricted documents and get them; a test now covers that.

## D-045 Writes become approval requests: dry run, exact arguments, hash, single use (Phase 8)

- **Decision:** With `EM_AGENT_WRITE_APPROVAL=true` (default), a write tool call from an
  agent or any MCP host is validated, run once inside `dry_run()` (all business rules, then
  rollback), and stored with its exact arguments and SHA-256. Only the same employee can
  confirm it, within 15 minutes; `pending -> executing` is one conditional UPDATE so it runs
  once; the rules run again at execution, so a change in between makes it `failed`, not
  wrong. The reply lists the pending change and says nothing has changed yet.
- **Why not a LangGraph interrupt?** An interrupt needs a persistent checkpointer and resumes
  the LLM conversation; this design needs neither, executes without the LLM (so the model
  cannot alter the action after approval), and works the same for external MCP hosts, which
  have no graph to resume. Cost: the model's reply is written before the outcome is known.
- **Evaluation impact:** The Phase 6 agent evaluation keeps measuring the agent without the
  approval step (comparability). A replay shows the approval path writes the same records.

## D-046 Append-only audit log in the same database (Phase 8)

- **Decision:** `audit_events` records logins, token failures, access denials, approvals,
  leave/access decisions, document changes and agent runs, each in its own transaction (so
  denied and failed actions are recorded too). No update/delete code path; on PostgreSQL a
  trigger rejects UPDATE, DELETE and TRUNCATE. Read with `GET /api/v1/audit` (sys_admin).
- **Why:** Enough to answer "who did what, when, and was it allowed" for a demo. A database
  owner can still drop the trigger, so a production system would ship events to a separate
  write-once store (or hash-chain them).

## D-047 Bearer token in memory only (Phase 9)

- **Decision:** The SPA keeps the JWT in a module variable and React state; nothing in
  localStorage, sessionStorage or cookies. A 401 sends the user back to the login page.
- **Why:** Storage is readable by any injected script; memory limits that exposure, and the
  30-minute token already bounds the damage. Cost: a reload signs you out. A production setup
  would use an httpOnly SameSite cookie via a backend-for-frontend or OIDC with refresh tokens.

## D-048 Same origin through a proxy, no CORS (Phase 9)

- **Decision:** Vite dev/preview and nginx (Docker) forward `/api`, `/health`, `/ready` to the
  API. The API has no CORS configuration. nginx adds a strict CSP and `X-Frame-Options`.
- **Why:** One origin means no CORS surface and no browser path to LLM providers; keys stay
  in the API container.

## D-049 Small hash router instead of react-router (Phase 9)

- **Decision:** Nine pages selected by `#/page`, filtered by the user's permissions.
- **Why:** No nested routes or loaders needed; hash routes also work behind nginx and
  `vite preview` without rewrite rules. Easy to swap for react-router if the app grows.

## D-050 Dashboard reads committed report files through the API (Phase 9)

- **Decision:** `GET /api/v1/reports/summary` reads the JSON reports written by the evaluation
  scripts (`EM_REPORTS_DIR`, mounted read-only in Docker) and names each source file; missing
  files are listed. The browser never computes or hardcodes a metric.
- **Why:** The dashboard can only show numbers that exist in `reports/`, which keeps the
  "never invent metrics" rule enforceable and reviewable.

## D-051 Component tests plus one real-browser smoke test (Phase 9)

- **Decision:** Vitest + Testing Library with a mocked `fetch` for behaviour, and
  `scripts/smoke.mjs` (playwright-core driving an installed Chrome) against the real API for
  the exit criterion. Chart pages are lazy-loaded.
- **Why:** jsdom is fast but not a browser: the first real run caught a crash (Chrome returns
  a Promise from `scrollIntoView`) that jsdom could not. playwright-core avoids downloading
  browsers in CI or on a laptop that already has Chrome.

## D-052 Own trace store with OpenTelemetry GenAI attribute names (Phase 10)

- **Decision:** A small tracing module (contextvars) records spans for intent, retrieval,
  rerank, every LLM call and every agent tool call; the middleware stores one row per API
  request in `request_traces` (PostgreSQL). LLM span attributes use the OpenTelemetry GenAI
  names (`gen_ai.request.model`, `gen_ai.usage.input_tokens`, ...).
- **Why:** No extra service to run on a laptop, and the data sits next to the audit log for
  the dashboard. Using the OTel names means an OTLP exporter or Langfuse can be added later
  without renaming. Trade-off: no sampling, no cross-service propagation, aggregation in
  Python (fine at demo scale, not at production volume).

## D-053 Traces hold no content (Phase 10)

- **Decision:** Spans store timings, counts, ids, model names and token usage; never the
  question, prompt, answer or document text. Traces are sys_admin-only (`ops:read`) and
  pruned after `EM_TRACE_RETENTION_DAYS`.
- **Why:** Prompt logging is the usual way RAG systems leak restricted content to operators.
  Debugging a specific answer uses the agent run log, which already has its own access rules.

## D-054 One command for reproducible evaluation, held-out excluded (Phase 10)

- **Decision:** `scripts/run_eval_suite.py` runs the existing evaluation scripts into
  `reports/runs/<id>/`, writes a manifest (commit, dirty files, dataset SHA-256, package
  versions, config) and compares each suite with the committed report: exact match for the
  no-LLM suites, per-question comparison for LLM suites. Held-out splits are never run.
- **Why:** "Reproducible reports" (PLANNING exit criterion) means someone else can rerun
  and get the same numbers, and know when they do not. Keeping held-out out of the routine
  loop protects it from becoming a tuning set.

## D-055 Quality gates as floors, separate from reproducibility (Phase 10)

- **Decision:** `configs/eval_gates.yaml` holds minimums (and `:max` limits) on dev metrics,
  set a little below today's numbers. Reproducibility asks "same numbers as the committed
  report?"; gates ask "still good enough?" after an intended change.
- **Why:** An improvement should not fail CI because numbers changed, but a regression
  should, even when the new report is committed alongside it.

## D-056 Benchmark through the HTTP API with trace breakdown (Phase 10)

- **Decision:** `scripts/benchmark_api.py` measures client wall time per scenario (smalltalk,
  search, ask, HR agent) at chosen concurrency, then reads each request's trace to split the
  time into stages and tokens.
- **Why:** Latency that users feel includes HTTP, auth, routing and the database, not only
  the model call. The trace breakdown shows where to optimise (here: the LLM, then rerank).
