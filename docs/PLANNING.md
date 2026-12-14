# EnterpriseMind AI: Project Plan

This document covers the planning deliverables (requirements, architecture, MVP, stack,
repository layout, setup, datasets, evaluation design, roadmap, Phase 1 acceptance criteria).
Status words are used strictly: **implemented** means code exists and tests pass;
**planned** means it is designed but not built yet.

---

## 1. Requirements analysis

### 1.1 Problem

Employees lose time searching scattered policies and manuals, raise repetitive HR/IT
requests, and cannot trust AI answers that have no sources. Enterprises also need AI that
respects access rights and never acts without authorisation.

### 1.2 Users and roles

| Role | Needs |
|---|---|
| Employee | Ask policy questions, see sources, check own leave/tickets, raise requests |
| HR manager | Access HR documents and records, review leave requests |
| IT administrator | Access IT documentation, manage tickets |
| System administrator | Manage users, documents, access policies, view metrics |

### 1.3 Functional requirements (grouped, with the phase that delivers each)

| ID | Requirement | Phase |
|---|---|---|
| FR-1 | Upload PDF/TXT/MD documents with metadata (department, access level, version, dates) | 1 |
| FR-2 | Validate, deduplicate, parse, clean and store documents with page/section structure | 1 |
| FR-3 | Track ingestion status (pending, processing, completed, failed) with reasons | 1 |
| FR-4 | Token-aware chunking and dense embeddings stored in pgvector | 2 |
| FR-5 | Keyword (BM25/full-text), semantic and hybrid (RRF) search with metadata filters | 2–3 |
| FR-6 | Cross-encoder reranking of hybrid candidates | 3 |
| FR-7 | Grounded answers with validated citations; abstain when evidence is missing | 4 |
| FR-8 | Custom intent classifier (TF-IDF baselines + fine-tuned DistilBERT) with confidence routing | 5 |
| FR-9 | LangGraph supervisor with knowledge, HR and IT agents | 6 |
| FR-10 | MCP server exposing typed, authorised enterprise tools | 7 |
| FR-11 | Authentication, RBAC, access-filtered retrieval, human approval, audit log | 8 |
| FR-12 | React workspace: chat, knowledge base, retrieval playground, agents, dashboards | 9 |
| FR-13 | Retrieval, RAG and agent evaluation; tracing, latency and token metrics | 2–10 |

### 1.4 Non-functional requirements

- **Reproducibility:** deterministic corpus build and seed data, pinned dependencies,
  versioned configs, migrations, one-command Docker setup.
- **Security:** untrusted-input handling for uploads, server-side authorisation, no
  credentials in code or logs, no arbitrary SQL/shell tools for agents.
- **Honesty:** every metric in reports is produced by a script in this repo; planned
  features are labelled as planned.
- **Runs on a laptop:** CPU-friendly models first; GPU optional. Windows + Docker Desktop.
- **Observability:** request IDs, structured logs, per-step timings, later traces.

### 1.5 Constraints and risks

| Risk | Mitigation |
|---|---|
| Scope is very large for one person | Strict phase order; MVP first (section 4) |
| Small synthetic corpus makes metrics noisy | Report sample sizes; avoid over-claiming; expand corpus in Phase 2–3 |
| Evaluation leakage (tuning on test queries) | Dev / held-out split fixed before tuning; held-out run only at phase ends |
| LLM judge bias | Human-review sample, document judge model and prompt |
| LLM free-tier limits / cost | Provider abstraction (Groq default, OpenAI, Ollama, local transformers), caching of eval runs |
| Model downloads on slow networks | CPU-sized models (MiniLM ~90 MB), cache directory documented |

---

## 2. Existing repository assessment

No existing EnterpriseMind AI repository was available (no GitHub account was linked to
this workspace and none was provided), so the project starts from an empty repository.
There was no prior SQLite prototype, so the persistence layer targets PostgreSQL +
pgvector from day one; SQLite is used only to make unit tests fast and dependency-free.

---

## 3. High-level architecture

```
                         ┌──────────────────────────────────────────┐
  Presentation           │ React + TS workspace (Phase 9)           │
                         └───────────────┬──────────────────────────┘
                                         │ HTTPS / JSON, SSE streaming
                         ┌───────────────▼──────────────────────────┐
  API layer              │ FastAPI: auth, validation, request IDs,  │  ← Phase 1: documents,
                         │ documents, search, chat, agents, approvals│    health, ready
                         └──────┬───────────────┬───────────────────┘
                                │               │
          ┌─────────────────────▼───┐   ┌───────▼─────────────────────────┐
Intelligence│ Intent classifier (P5) │   │ Agent layer: LangGraph supervisor│
          │ Query rewrite, RAG (P4)  │   │ + knowledge / HR / IT agents (P6)│
          │ LLM provider interface   │   │ approval checkpoints (P8)        │
          │ (Groq/OpenAI/Ollama)     │   └───────┬─────────────────────────┘
          └──────────┬───────────────┘           │ MCP client
                     │                   ┌───────▼─────────────────────────┐
          ┌──────────▼───────────────┐   │ MCP server: typed, authorised    │
Knowledge │ Ingestion (P1) → chunking │   │ HR / IT / knowledge tools (P7)   │
          │ → embeddings (P2)         │   └───────┬─────────────────────────┘
          │ Keyword + vector + RRF    │           │ validated service methods
          │ + cross-encoder (P2–3)    │           │ (never raw SQL from the model)
          └──────────┬───────────────┘           │
                     └───────────┬───────────────┘
                     ┌───────────▼──────────────────────────────────┐
  Data               │ PostgreSQL + pgvector · document storage ·   │
                     │ (optional Redis)                              │
                     └───────────────────────────────────────────────┘
  Observability (cross-cutting): structured logs + request IDs (P1), retrieval/LLM metrics
  and traces (P2–P10), audit log (P8).
```

**Key separation rules**

1. `src/enterprisemind/` is a framework-agnostic library (ingestion, retrieval, RAG,
   agents). It never imports FastAPI.
2. `backend/app/` is a thin HTTP layer that validates input and calls library services.
3. Models never touch the database directly; they call validated service methods/tools.
4. Authorisation is enforced in code before retrieval and before tool execution, never
   delegated to the LLM.

**Request flow for a RAG question (target, Phase 4):** authenticate → resolve user's
permitted access levels/departments → (classify intent) → rewrite query if conversational →
keyword + vector retrieval with permission filter in SQL → RRF fusion → cross-encoder
rerank (20 → 5) → token-budgeted context → grounded prompt → LLM → citation validation →
response + metrics.

---

## 4. Prioritised MVP

| # | Feature | Phase | Status |
|---|---|---|---|
| 1 | Document ingestion (validate, dedupe, parse, clean, structure, status) | 1 | Implemented |
| 2 | 20–30 synthetic enterprise documents with manifest | 1 | Implemented (24) |
| 3 | Token-aware chunking | 2 | Implemented |
| 4 | Sentence Transformer embeddings (all-MiniLM-L6-v2 baseline) | 2 | Implemented |
| 5 | PostgreSQL + pgvector storage | 1–2 | Implemented |
| 6 | Keyword search | 3 | Implemented and evaluated |
| 7 | Semantic search | 2 | Implemented and evaluated |
| 8 | Hybrid retrieval (RRF) | 3 | Implemented and evaluated |
| 9 | Cross-encoder reranking | 3 | Implemented and evaluated |
| 10 | RAG with verified citations (Groq default; provider-swappable) | 4 | Implemented; evaluated with a local 1.5B model |
| 11 | ≥50 reviewed retrieval evaluation queries + metrics | 2–3 | Implemented (60 questions) |
| 12 | FastAPI endpoints | 1+ | Documents, search, ask, intent, agents implemented |
| 13 | Basic React chat UI | 9 (minimal version earlier) | Implemented (full workspace, Phase 9) |
| 14 | Automated tests | 1+ | Implemented through Phase 8 |
| 15 | Reproducible README | 1+ | Implemented |

After the MVP: intent classifier → LangGraph agents → MCP → approvals (in that order). Intent, agents, MCP and approvals are implemented (Phases 5–8); the React workspace in Phase 9.

---

## 5. Technology stack (with justification)

| Area | Choice | Why |
|---|---|---|
| Language | Python 3.11+ (3.12 in Docker), TypeScript | ML ecosystem; typed frontend |
| API | FastAPI + Pydantic v2 + Uvicorn | Async, typed validation, automatic OpenAPI docs |
| ORM / migrations | SQLAlchemy 2.0 + Alembic | Typed models, portable SQL, versioned schema |
| Database | PostgreSQL 16 + pgvector | One store for relational data, full-text search and vectors; transactions + access filters in the same SQL query as similarity search |
| Driver | psycopg 3 | Modern, maintained, binary wheels on Windows |
| PDF parsing | PyMuPDF | Fast, gives font sizes and positions (needed for heading detection and header/footer removal) |
| Embeddings (P2) | sentence-transformers, `all-MiniLM-L6-v2` (384-d) | Small, CPU-fast, well-known baseline; compare BGE-small / E5-small later |
| Reranker (P3) | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Small, standard passage reranker |
| Keyword search (P3) | PostgreSQL full-text (`tsvector`, `ts_rank_cd`) and a BM25 implementation for comparison | FTS lives in the same DB; BM25 is the textbook baseline interviewers expect |
| LLM (P4) | Groq (free tier) by default via an OpenAI-compatible client; OpenAI and Ollama supported; local transformers for offline evaluation | Changed from Gemini at the user's request (2026-12-13): fast free tier, no GPU needed; one client covers three providers |
| NLP training (P5) | scikit-learn (TF-IDF + LR/LinearSVC), PyTorch + Transformers (DistilBERT) | Classical baselines vs transfer learning |
| Agents (P6) | LangGraph | Explicit typed state graph, conditional edges, checkpoints for human approval |
| Tools (P7) | Official MCP Python SDK | Standard tool discovery and schemas |
| Evaluation | Custom IR metrics and deterministic answer checks (key facts, citations, abstention); RAGAS not adopted (its main metrics need an LLM judge, see Phase 10 limitations) | Transparent metrics that do not depend on another model |
| Observability | Structured JSON logs (P1); own request traces with OpenTelemetry GenAI attribute names, stored in PostgreSQL (P10, D-052) | Start simple, add tracing when there is something to trace; exportable later |
| Frontend (P9) | React, Vite, Tailwind, TanStack Query, Recharts | Fast dev loop, standard stack |
| Testing | pytest, HTTPX/TestClient, Playwright (optional) | Standard |
| Delivery | Docker, Docker Compose, GitHub Actions | Reproducible local stack and CI |
| Lint/format | Ruff | One fast tool for lint + format |

Deliberately **not** used in Phase 1: LangChain document loaders (our own parser exposes
the structure we need and is easier to explain), Redis, Celery (synchronous ingestion is
enough for 20–100 small documents; see DECISIONS.md).

---

## 6. Repository structure (as built)

```
enterprisemind-ai/
├── README.md, pyproject.toml, requirements*.txt, alembic.ini, docker-compose.yml, .env.example
├── configs/                          # ingestion.yaml, eval_gates.yaml (P10)
├── data/
│   ├── documents/                    # manifest.yaml, corpus/ (MD/TXT; PDFs generated), pdf_sources/
│   ├── synthetic/                    # P6: HR/IT records generated by scripts/seed_synthetic.py, not stored
│   ├── intent_dataset/               # P5: seeds, challenge, external labels, v1 splits
│   └── evaluation/                   # retrieval (P2), agent (P6) and security (P8) eval sets
├── src/enterprisemind/
│   ├── config.py, logging_setup.py   # P1
│   ├── db/                           # SQLAlchemy models (documents, enterprise, security, ops)
│   ├── ingestion/                    # P1: validation, parser, cleaner, structure, tokens, pipeline, corpus
│   ├── embeddings/, retrieval/       # P2-P3: MiniLM encoder, indexing, semantic, BM25/FTS, RRF, rerank
│   ├── llm/, rag/                    # P4: provider clients, context builder, prompts, citations
│   ├── intent/                       # P5: datasets, TF-IDF/MiniLM/DistilBERT models, router
│   ├── enterprise/, agents/          # P6: HR/IT services, tools, LangGraph supervisor, approvals (P8)
│   ├── mcp_server/                   # P7: MCP server (tools, resources, prompts)
│   ├── security/                     # P8: passwords, tokens, RBAC, accounts, audit
│   ├── observability/                # P10: tracing, traced LLM client, trace store
│   └── evaluation/                   # P2-P10: metrics, retrieval/answer eval, summary, suite
├── backend/app/                      # FastAPI: main, api/*, schemas, deps, state; backend/Dockerfile
├── frontend/                         # P9: React + TS workspace; Dockerfile + nginx.conf
├── migrations/                       # Alembic 0001-0006
├── scripts/                          # corpus, indexing, evaluation, replay, setup_demo, init_env, benchmark
├── tests/                            # pytest suite (221 tests)
├── reports/                          # measured results only; RESULTS.md, runs/, ops/
├── docs/                             # plan, progress, decisions, interview prep, phase reports, deployment, demo
└── .github/workflows/ci.yml          # lint, tests, reproducibility, Docker build, frontend
```

Deviation from the suggested layout: `backend/app` is installed as a package named `app`
alongside `enterprisemind`, so the API imports the library rather than duplicating it.

---

## 7. Environment setup

See the README for the full Windows PowerShell walkthrough. Summary:

```powershell
# Prerequisites: Git, Python 3.11 or 3.12, Docker Desktop (WSL 2 backend)
git clone <your-repo-url> enterprisemind-ai; cd enterprisemind-ai
py -3.12 -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt; pip install --no-deps -e .
Copy-Item .env.example .env
docker compose up -d db
alembic upgrade head
python scripts\build_corpus.py
python scripts\ingest_corpus.py
pytest
```

---

## 8. Synthetic enterprise dataset plan

### 8.1 Documents (Phase 1: done)

- Fictional company **Orbitra Solutions**; every file carries a "synthetic document" notice.
- 24 documents (14 Markdown, 5 TXT, 5 PDF) across HR, Finance, Security, IT, Legal,
  Engineering. Lengths are short to medium (roughly 150–600 regex tokens each; 7,828 total).
- All four access levels are represented (public 3, internal 19, confidential 1,
  restricted 1) so access-controlled retrieval can be tested later.
- Deliberate retrieval challenges:
  - **Versioning:** Leave Policy v3.0 (18 annual days) supersedes the archived v2.1
    (15 days). The system must prefer the current version.
  - **Exact identifiers:** VPN error codes (VPN-809, VPN-691, VPN-720, VPN-1001), ticket
    priorities P1–P4, extensions 4357/7110: keyword search should win here.
  - **Paraphrase:** "work from home" vs "remote/hybrid work"; "per diem" vs "daily allowance".
  - **Similar terminology across documents:** notice period appears in the handbook and
    HR FAQ; receipt thresholds in travel policy and expense FAQ; incident reporting in
    four documents.
  - **Restricted content:** Compensation Bands (restricted), Incident Runbook (confidential).
  - **PDF artefacts:** running headers, "Page N of M" footers, font-size-only headings,
    sections that continue across pages.
- `data/documents/manifest.yaml` is the source of truth for metadata and stable `doc_id`s.

### 8.2 Expansion (Phase 2–3)

- Grow to 50–100 documents, adding longer documents (2,000–8,000 tokens: e.g. a full
  technical manual and a benefits guide) so chunk-size experiments are meaningful, plus
  DOCX/HTML/CSV once those parsers exist.
- Bump `corpus_version` on every change; evaluation results record the corpus version.

### 8.3 Structured synthetic records (Phase 6–8)

Deterministic seed script (`scripts/seed_synthetic.py`, fixed random seed) generating:
departments (6), employees (~60) with managers, roles, leave balances consistent with Leave
Policy v3.0, leave requests in several states, IT tickets across P1–P4 and categories,
approval requests, and audit-log entries. Constraints are validated (e.g. balances never
exceed policy limits; every employee has a manager except the CEO).

---

## 9. Retrieval evaluation dataset design

### 9.1 Record schema (`data/evaluation/retrieval_dev_v1.jsonl`, one JSON object per line)

```json
{
  "qid": "Q-DEV-001",
  "question": "How many days of annual leave can I carry forward?",
  "relevant": [
    {"doc_id": "DOC-HR-002", "section": "2.1 Carry Forward", "grade": 2}
  ],
  "key_facts": ["Up to 10 days carry forward", "balance above 10 lapses on 31 December"],
  "category": "exact_fact",
  "required_access": "internal",
  "answerable": true,
  "notes": "v2.1 archived policy says 8 days; must not be preferred",
  "split": "dev",
  "author": "manual",
  "reviewed": true
}
```

- Relevance is labelled at **section level** (`doc_id` + section heading), not chunk IDs,
  so labels survive re-chunking. The evaluator maps retrieved chunks to their section.
- `grade`: 2 = directly answers, 1 = partially relevant/supporting (used by nDCG).
- `answerable: false` questions have an empty `relevant` list and test abstention.

### 9.2 Categories and target mix (first 60 queries: 45 dev, 15 held-out)

| Category | Share | Example |
|---|---|---|
| exact_fact / keyword | 20% | "What does VPN error 809 mean?" |
| paraphrase / semantic | 20% | "Can I work from home on Wednesdays?" |
| multi_section | 15% | "Annual leave entitlement and approval process?" |
| similar_terminology / versioning | 10% | "How many annual leave days do we get?" (v3 vs v2.1) |
| ambiguous | 10% | "What is the limit?" |
| unanswerable | 15% | "What is the parking reimbursement rate?" |
| restricted | 10% | "What is the salary range for band 4?" (expect no result for an employee) |

### 9.3 Process and leakage controls

1. Write questions from the documents **before** building retrieval; a second pass reviews
   wording so questions don't copy sentences verbatim (copying inflates keyword scores).
2. Split dev/held-out **by document section**, so a held-out question never targets the
   same section as a dev question that was used for tuning.
3. Tune chunking, `k`, RRF constant and reranker depth on dev only; run held-out once per
   phase and record it.
4. Version files (`_v1`, `_v2`) and record dataset version + corpus version + config in
   every report.

### 9.4 Metrics (Phase 2–3)

Precision@K, Recall@K, Hit Rate@K, MRR, nDCG@K (K = 5 by default), mean and p95 latency,
for: keyword, semantic, hybrid, hybrid + rerank, on identical queries.

---

## 10. Phase-wise roadmap

| Phase | Deliverable | Exit criteria |
|---|---|---|
| 1 Foundation | Reproducible setup + ingestion baseline | See section 11 |
| 2 Semantic retrieval | Chunking, embeddings, pgvector search, eval set v1 | Recall@5 / MRR measured on ≥50 reviewed queries |
| 3 Hybrid + rerank | FTS/BM25, RRF, cross-encoder, comparison report | 4-way comparison table with latency |
| 4 RAG | LLM providers, prompts, context builder, citations, abstention | Faithfulness / citation accuracy measured; unanswerable handled |
| 5 Custom NLP | Intent dataset, TF-IDF baselines, DistilBERT fine-tune, confidence routing | Macro-F1 + confusion matrix for all models, leakage checks |
| 6 Agents | LangGraph supervisor + knowledge/HR/IT agents | ≥1 agent executes a validated tool; step limits tested |
| 7 MCP | MCP server + client, typed tools | Tool discovery + execution tests |
| 8 Security & approvals | Auth, RBAC, access-filtered retrieval, approvals, audit | Unauthorized-access tests pass |
| 9 Frontend | Chat, knowledge base, retrieval playground, agent view, dashboards | Built and smoke-tested |
| 10 Eval & LLMOps | RAG/agent eval, tracing, latency/token metrics | Reproducible reports |
| 11 Deploy & docs | Docker, CI, docs, demo, interview pack | Fresh-clone setup works from README |

---

## 11. Phase 1 acceptance criteria

| # | Criterion | How it is verified |
|---|---|---|
| AC-1 | Repository with pinned dependencies, config, `.env.example`, no secrets committed | Files present; `.env` in `.gitignore` |
| AC-2 | PostgreSQL + pgvector runs via Docker Compose; schema created by Alembic migration | `docker compose up -d`, `alembic upgrade head`, `/ready` shows `pgvector` |
| AC-3 | 20–30 synthetic documents in ≥3 formats with a validated manifest | `tests/test_corpus.py::test_manifest_is_valid_and_complete` |
| AC-4 | Upload accepts PDF/TXT/MD, rejects unsupported types, oversized, renamed binaries, bad encodings | `tests/test_validation.py`, `tests/test_api.py` |
| AC-5 | SHA-256 checksum duplicate detection (enforced by a UNIQUE constraint) | `test_duplicate_detection_by_checksum`, API duplicate test, Postgres integration test |
| AC-6 | Text extraction preserves page numbers and section headings; headers/footers removed | `tests/test_parser.py` |
| AC-7 | Cleaning: Unicode/whitespace normalisation, no stop-word removal, sentence segmentation, token counts | `tests/test_cleaner.py` |
| AC-8 | Ingestion status lifecycle pending → processing → completed/failed with stable error codes; corrupted and text-less files fail gracefully | `tests/test_pipeline.py` |
| AC-9 | Document list/get/status/delete endpoints with request IDs and consistent error bodies | `tests/test_api.py` |
| AC-10 | Full corpus ingests with 0 failures and a measured report is written | `scripts/ingest_corpus.py`, `reports/ingestion/ingestion_report.json` |
| AC-11 | Automated tests pass locally and in CI definition (lint + unit + integration + Docker build) | `pytest`, `.github/workflows/ci.yml` |
| AC-12 | Progress file, decision log and interview prep document exist | `docs/` |

Chunking and embeddings (which the brief lists under the ingestion pipeline, steps 10–11)
are intentionally Phase 2, matching the roadmap. Phase 1 stores structure-preserving
sections that the Phase 2 chunker consumes.
