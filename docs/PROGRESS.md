# Development Progress

| Phase | Status | Notes |
|---|---|---|
| 1 Foundation and ingestion | **Complete** (2026-12-13) | See PHASE1_REPORT.md |
| 2 Semantic retrieval | **Complete** (2026-12-13) | See PHASE2_REPORT.md |
| 3 Hybrid retrieval and reranking | **Complete** (2026-12-13) | See PHASE3_REPORT.md |
| 4 RAG | **Complete** (2026-12-13) | See PHASE4_REPORT.md; Groq path not yet measured (no key in sandbox) |
| 5 Custom NLP models | **Complete** (2026-12-13) | See PHASE5_REPORT.md; synthetic data only |
| 6 Agentic AI | **Complete** (2026-12-14) | See PHASE6_REPORT.md; measured with a local 1.5B model only |
| 7 MCP and enterprise tools | **Complete** (2026-12-14) | See PHASE7_REPORT.md; stdio transport; 42/42 replay identical |
| 8 Security and approvals | **Complete** (2026-12-14) | See PHASE8_REPORT.md; demo-grade login (no SSO/MFA) |
| 9 Frontend | **Complete** (2026-12-14) | See PHASE9_REPORT.md; browser smoke test 14/14 locally, 12/12 in Docker (no LLM) |
| 10 Evaluation and LLMOps | **Complete** (2026-12-14) | See PHASE10_REPORT.md; no-LLM suites reproduce exactly; LLM numbers local 1.5B only |
| 11 Deployment and documentation | **Complete** (2026-12-14) | See PHASE11_REPORT.md; fresh-clone Docker setup verified; CI not yet run on GitHub |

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

### 2026-12-13: Phase 3

- Implemented BM25 (in-memory inverted index) and PostgreSQL full-text search (GIN index,
  migration 0003), both behind the same SQL access filters; identifier-aware tokeniser.
- Implemented RRF hybrid retrieval and cross-encoder reranking; `/api/v1/search` serves the
  configured pipeline (default hybrid + rerank), plus `/keyword` and `/hybrid` endpoints.
- Compared 9 methods on dev and tuned RRF k, candidates and rerank depth on dev only; fixed the
  configuration (D-023), then ran held-out once. Reranking gave the largest gain
  (dev nDCG@5 0.805 → 0.855); hybrid alone was roughly equal to semantic.
- 114 tests passing (106 default + 3 PostgreSQL + 5 real-model).
- Finding: PostgreSQL `ts_rank_cd` (no IDF) scored far below BM25 (dev nDCG@5 0.580 vs 0.728).
- Commits are authored as o-m-sin-gh (Phases 1-2 were re-attributed in Phase 11).

### 2026-12-13: Phase 4

- LLM provider switched from the planned Gemini to Groq (user's choice), with OpenAI and Ollama
  supported through one OpenAI-compatible client and a local transformers provider.
- Implemented context building, grounded prompt, citation validation, layered abstention
  (no results, reranker score gate, model decline, strict citations) and `/api/v1/ask`.
- Evaluated with Qwen2.5-1.5B-Instruct on CPU (no hosted key in the sandbox): two prompt
  versions on dev, gate chosen on dev, held-out once, manual review of every answer, and an
  indirect prompt-injection probe.
- 133 tests passing (125 default + 3 PostgreSQL + 5 real-model).

### 2026-12-13: Phase 5

- Built intent dataset v1: 7 intents, 546 seeds in 182 paraphrase groups, group-level split,
  train-only augmentation, plus a 70-item challenge set and the 60 retrieval questions as an
  external set.
- Trained TF-IDF + LR, TF-IDF + calibrated LinearSVC, MiniLM + LR and a fine-tuned DistilBERT;
  chose MiniLM + LR and the routing thresholds on dev (D-029, D-030), then ran test, challenge
  and external once. Deployed model test macro-F1 0.812; DistilBERT was higher on test (0.889)
  but worse on challenge/external and short-circuited real questions. Reported as measured.
- Added `/api/v1/intent` and intent routing in `/api/v1/ask` (smalltalk and out-of-scope skip
  retrieval; escalation notice; fallback to RAG below 0.5 confidence).
- 141 tests passing by default (16 new), 8 skipped (PostgreSQL / real-model suites, not
  re-run this phase).
- Open: escalation keyword safety net; re-compare MiniLM vs DistilBERT on a fresh split.

### 2026-12-14: Phase 6

- Added synthetic HR/IT records (migration 0004, deterministic seed with a validator) and
  validated HR/IT service methods implementing Leave Policy v3.0 and the IT support procedure.
- Built a LangGraph supervisor (intent router → RAG, HR agent, IT agent, smalltalk, decline)
  with allow-listed typed tools, identity injected by the server, loop/step/write limits,
  verified-action summaries and a run log (`agent_runs`); `/api/v1/agent/chat`, `/agent/runs`,
  `/me`.
- 42 agent tasks (30 dev, 12 held-out). Three dev iterations (18/30 → 22/30, unwanted writes
  5 → 0) added code guards; held-out run once: 9/12, 0 unwanted writes. All with Qwen2.5-1.5B
  on CPU.
- 173 tests passing by default (33 new).
- Open: Groq measurement; refuse messages naming another employee before the LLM call (AH05);
  claim-detector false positives; intent data for personal lookups.

### 2026-12-14: Phase 7

- MCP server (official SDK `mcp==2.3.0`): 10 typed tools with schemas generated from the
  Pydantic argument models, annotations, identity bound at start (no employee id argument),
  hr/it/all toolsets, per-session write cap; resources (profile, policy catalog, policy
  documents without restricted/superseded ones) and two prompts.
- MCP client backend for the agents (`EM_AGENT_TOOL_BACKEND=mcp`): contract check, lazy
  connection, least-privilege environment (no LLM keys, no `.env`), 503 `tools_unavailable`.
- Replay of the 42 recorded agent runs: 42/42 identical; connect median 923 ms, call median
  7.5 ms vs 1.4 ms in process. Checked live on the host API and inside Docker.
- 182 tests passing by default (9 new).
- Open: HTTP transport + auth (Phase 8); conversation guards are client-side only.

### 2026-12-14: Phase 8

- Login with scrypt-hashed passwords and 30-minute JWTs (lockout, logout revocation, account
  re-read per request); the demo `X-Employee-Id` header is gone. The API refuses to start
  without `EM_JWT_SECRET`.
- Four roles with permissions and document grants; scope enforced in the retrieval SQL for
  search, RAG, agent tools and the MCP server; client filters can only narrow it.
- Agent and MCP writes become approval requests (dry run, exact arguments + hash, owner-only,
  single use, 15-minute expiry); manager/HR leave reviews and IT access approvals.
- Append-only audit log (PostgreSQL trigger) with a sys_admin API. Migration 0005.
- Measured: 198 tests pass (16 new); approval replay 42/42 same final records; red-team
  (Qwen 1.5B) 12/12 attacks blocked, 0 leaks, 1/2 positive controls answered. Docker checked.
- Open: SSO/MFA/rate limiting; HTTP MCP with OAuth; other-employee guard false positive on
  the user's own manager (S11); external audit store.

### 2026-12-14: Phase 9

- React + TypeScript workspace (Vite, Tailwind, TanStack Query, Recharts): login, chat with
  sources, approval cards and agent trace, workspace, approvals, manager/IT reviews,
  role-filtered knowledge base, retrieval playground, evaluation dashboard, audit log.
- Token in memory only; same-origin proxy (Vite dev, nginx in Docker with CSP); provider keys
  stay server-side. New `GET /api/v1/reports/summary` reads the committed report files.
- Measured: typecheck clean, 7/7 component tests, 202 pytest passed (4 new); browser smoke
  test 14/14 against the real API (chat with Qwen 1.5B, 23.9 s), 12/12 against Docker on
  port 8080 without an LLM. The first browser run found a chat crash in Chrome (fixed).
- Open: streaming answers, upload screen, refresh tokens/OIDC, accessibility audit.

### 2026-12-14: Phase 10

- Request tracing: spans for intent, retrieval, rerank, each LLM call (OTel GenAI attribute
  names, tokens, latency) and agent tools; one `request_traces` row per request (migration
  0006); no message or document text; sys_admin-only `ops:read`; retention script.
- `/api/v1/ops/metrics` and `/ops/traces`; Operations page with stage chart, LLM usage,
  outcomes, endpoints and a per-request waterfall.
- `scripts/run_eval_suite.py`: manifest (commit, data hashes, packages), exact comparison with
  the committed reports, quality gates; CI runs the no-LLM suites. `scripts/benchmark_api.py`.
- Measured: verification run on commit 1c3be01 (44ab389 before the message rewrite) reproduced retrieval, intent, MCP and approval
  reports exactly; Qwen 1.5B repeated 8/8 RAG answers and 4/4 agent tasks; search p50 179 ms,
  RAG answer p50 11.6 s (LLM 99% of it). 220 pytest, 9 frontend tests, smoke 15/15.
- Open: Groq measurement, cost table, LLM judge, OTLP export and alerting.

### 2026-12-14: Phase 11

- `scripts/init_env.py` (creates `.env`) and `scripts/setup_demo.py` (idempotent: migrations,
  corpus, index, accounts, intent model). Compose: intent model in a named volume, demo
  password passed to the API; image owns its model cache folder.
- Fresh clone from an empty folder through the README's Docker path: three gaps found and
  fixed; browser smoke test 13/13 on the new stack.
- README rewrite, `docs/DEPLOYMENT.md`, `docs/DEMO.md`, interview pack (pitch, architecture,
  numbers cheat sheet). Commit messages rewritten without Co-Authored-By and Claude-Session lines; all commits authored by o-m-sin-gh.
- 221 pytest, 9 frontend tests. All 11 planned phases complete.
