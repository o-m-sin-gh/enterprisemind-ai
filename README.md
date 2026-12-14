# EnterpriseMind AI

**Intelligent Enterprise Knowledge and Agentic Automation Platform**: a portfolio project
that builds, step by step, an enterprise AI system: document ingestion, hybrid retrieval
with reranking, grounded RAG with citations, a fine-tuned intent classifier, LangGraph
agents, MCP tools, human approval, evaluation and LLMOps.

> All documents and records are **synthetic**. They describe a fictional company
> ("Orbitra Solutions") and contain no real or confidential company data.

## Current status: Phase 7 complete (ingestion, hybrid search, grounded RAG, intent routing, HR/IT agents, MCP tools)

| Component | Status |
|---|---|
| Document ingestion (PDF/TXT/MD): validation, SHA-256 dedupe, parsing, cleaning, structure, status tracking | Implemented and tested |
| 24-document synthetic corpus + manifest | Implemented |
| FastAPI document endpoints, `/health`, `/ready` | Implemented and tested |
| PostgreSQL 16 + pgvector via Docker Compose, Alembic migration | Implemented and verified |
| Token-aware chunking, MiniLM embeddings, pgvector semantic search with access filters | Implemented and evaluated (Phase 2) |
| Retrieval evaluation set (60 questions) + metrics scripts | Implemented |
| BM25 + PostgreSQL full-text search, RRF hybrid retrieval, cross-encoder reranking | Implemented and evaluated (Phase 3) |
| RAG `/api/v1/ask`: cited answers, abstention, provider-swappable LLM (Groq default, OpenAI, Ollama) | Implemented; evaluated with a local 1.5B model (no Groq key in the build sandbox) |
| Intent classifier (TF-IDF, MiniLM + LR, fine-tuned DistilBERT) with confidence routing, `/api/v1/intent` | Implemented and evaluated on synthetic data (Phase 5) |
| LangGraph supervisor + HR and IT agents (allow-listed, validated tools; loop guards; run log), synthetic HR/IT records | Implemented and evaluated with a local 1.5B model (Phase 6) |
| MCP server (10 typed HR/IT tools, resources, prompts; stdio) + MCP client backend for the agents | Implemented and tested; replay of all 42 agent tasks identical to in-process tools (Phase 7) |
| Auth/RBAC, approvals, frontend | Planned (Phases 8–9) |

Measured results live in [reports/RESULTS.md](reports/RESULTS.md). The full plan is in
[docs/PLANNING.md](docs/PLANNING.md), with the Phase 1 report in
[docs/PHASE1_REPORT.md](docs/PHASE1_REPORT.md), [docs/PHASE2_REPORT.md](docs/PHASE2_REPORT.md), [docs/PHASE3_REPORT.md](docs/PHASE3_REPORT.md), [docs/PHASE4_REPORT.md](docs/PHASE4_REPORT.md), [docs/PHASE5_REPORT.md](docs/PHASE5_REPORT.md), [docs/PHASE6_REPORT.md](docs/PHASE6_REPORT.md) and [docs/PHASE7_REPORT.md](docs/PHASE7_REPORT.md).

Headline (dev split, 40 scored questions): hybrid + rerank reaches nDCG@5 0.855 vs 0.805 for
semantic search alone, at about 310 ms p95 on CPU; 0 restricted-document leaks.

## Quick start on Windows (PowerShell)

### Prerequisites

- Git
- Python 3.12 (3.11 also works): <https://www.python.org/downloads/> (tick "Add to PATH")
- Docker Desktop with the WSL 2 backend, running

### Option A: everything in Docker (fastest)

```powershell
git clone <your-repo-url> enterprisemind-ai
cd enterprisemind-ai
Copy-Item .env.example .env          # edit POSTGRES_PASSWORD if you like
docker compose up -d --build         # starts PostgreSQL+pgvector and the API (runs migrations)
docker compose ps                    # both services should show "healthy"

# Build the PDFs and ingest the corpus inside the API container
docker compose exec api python scripts/build_corpus.py
docker compose exec api python scripts/ingest_corpus.py
docker compose exec api python scripts/build_index.py --name structure-200-40 --strategy structure --size 200 --overlap 40 --activate
docker compose cp api:/app/reports/ingestion/ingestion_report.json reports/ingestion/

Invoke-RestMethod http://127.0.0.1:8000/ready
Start-Process http://127.0.0.1:8000/docs   # interactive OpenAPI docs
```

### Option B: Python on the host, database in Docker (best for development)

```powershell
git clone <your-repo-url> enterprisemind-ai
cd enterprisemind-ai
py -3.12 -m venv .venv
# If activation is blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install torch --index-url https://download.pytorch.org/whl/cpu   # CPU build (smaller)
pip install -r requirements-dev.txt
pip install --no-deps -e .

Copy-Item .env.example .env
# For /api/v1/ask: get a free Groq key (https://console.groq.com/keys) and set EM_LLM_API_KEY in .env
docker compose up -d db              # PostgreSQL + pgvector on 127.0.0.1:5432
alembic upgrade head                 # create the schema
python scripts\build_corpus.py       # render the 5 PDFs from data\documents\pdf_sources
python scripts\ingest_corpus.py      # ingest all 24 documents, write reports\ingestion\ingestion_report.json
# Build the semantic index (downloads all-MiniLM-L6-v2, ~90 MB, on first run) and evaluate it
python scripts\build_index.py --name structure-200-40 --strategy structure --size 200 --overlap 40 --activate
python scripts\evaluate_retrieval.py --split dev
# Compare retrieval methods (downloads the cross-encoder reranker, ~90 MB, on first run)
python scripts\evaluate_retrieval.py --split dev --methods semantic,bm25,hybrid,hybrid_rerank

uvicorn app.main:app --app-dir backend --reload
```

> If you changed `POSTGRES_PASSWORD` in `.env`, update `EM_DATABASE_URL` to match. The
> database password is applied only when the Docker volume is first created; to reset it,
> run `docker compose down -v` (this deletes the local database).

### Try the API

```powershell
# Upload a document (PowerShell 7+: Invoke-RestMethod -Form; curl.exe works in any version)
curl.exe -F "file=@data/documents/corpus/vpn_troubleshooting.md;filename=vpn.md" `
         -F "department=it" -F "access_level=internal" `
         http://127.0.0.1:8000/api/v1/documents/upload

Invoke-RestMethod "http://127.0.0.1:8000/api/v1/documents?department=hr"
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/documents/<id>?include_sections=true"
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/documents/<id>/status"
Invoke-RestMethod -Method Delete "http://127.0.0.1:8000/api/v1/documents/<id>"
```

Search (PowerShell). `/api/v1/search` uses the default pipeline (hybrid + rerank):

```powershell
$body = @{ query = "What is the first response time for a P1 incident?"; top_k = 3 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/search -ContentType "application/json" -Body $body
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/search/semantic -ContentType "application/json" -Body $body
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/search/keyword -ContentType "application/json" -Body $body
```

Ask a question (needs `EM_LLM_PROVIDER` + key in `.env`; returns 503 `llm_unavailable` otherwise):

```powershell
$q = @{ question = "How many days of annual leave do employees get?" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/ask -ContentType "application/json" -Body $q
```

Intent classifier (train once, ~15 s on CPU; the model is not in git):

```powershell
python scripts\train_intent.py --models minilm_lr      # writes artifacts\intent\minilm_lr
$t = @{ text = "please reset my MFA, I lost my phone" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/intent -ContentType "application/json" -Body $t
```

Once a model exists, `/api/v1/ask` classifies first: greetings and off-topic requests are
answered without retrieval, everything else still goes through RAG (with an escalation or
"agent planned" notice where relevant).

Agents (needs an LLM provider; seed the demo HR/IT records once):

```powershell
alembic upgrade head
python scripts\seed_synthetic.py
$h = @{ "X-Employee-Id" = "EMP-010" }   # demo identity (Arjun Nair); real auth arrives in Phase 8
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/v1/me -Headers $h
$m = @{ message = "How many annual leave days do I have left?" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/agent/chat -Headers $h -ContentType "application/json" -Body $m
```

Uploading the same bytes again returns HTTP 200 with `"duplicate": true` and the existing
document ID. Unsupported types return 415, files over the limit 413.

### Use the MCP server

The HR/IT tools are also an MCP server (one process per employee, stdio transport):

```powershell
python scripts\mcp_demo.py --employee EMP-010                          # list tools, resources, prompts
python scripts\mcp_demo.py --employee EMP-010 --call get_leave_balance
$env:EM_AGENT_TOOL_BACKEND = "mcp"     # agents call their tools through MCP (default: local)
python scripts\replay_agents_mcp.py    # local vs MCP equivalence on the 42 recorded agent runs
```

See [docs/PHASE7_REPORT.md](docs/PHASE7_REPORT.md) for an MCP Inspector / Claude Desktop config.

### Run the tests

```powershell
pytest                                # unit + API tests (SQLite, no Docker or model needed)
$env:EM_RUN_MODEL_TESTS = "1"; pytest -m model   # real embedding model + reranker checks

# Integration test against PostgreSQL + pgvector (needs: docker compose up -d db)
$env:TEST_DATABASE_URL = "postgresql+psycopg://enterprisemind:change-me-locally@localhost:5432/enterprisemind_test"
pytest -m integration
Remove-Item Env:TEST_DATABASE_URL

ruff check .; ruff format --check .   # lint + formatting
```

The `enterprisemind_test` database is created automatically the first time the Postgres
volume is initialised (`scripts/db-init/01-test-db.sql`). The password in `TEST_DATABASE_URL`
must match `POSTGRES_PASSWORD` in your `.env` (`change-me-locally` in `.env.example`).

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/ready` | DB connectivity, schema present, pgvector version |
| POST | `/api/v1/documents/upload` | Multipart upload + metadata (title, department, access_level, version, dates) |
| GET | `/api/v1/documents` | List with filters: `department`, `access_level`, `status`, `q`, `limit`, `offset` |
| GET | `/api/v1/documents/{id}` | Metadata; `include_sections=true` for extracted sections |
| GET | `/api/v1/documents/{id}/status` | Ingestion status + latest job with per-step timings |
| DELETE | `/api/v1/documents/{id}` | Delete document, sections, jobs, chunks and stored file |
| POST | `/api/v1/documents/{id}/reindex` | Re-chunk and re-embed one document into the active (or named) index |
| POST | `/api/v1/agent/chat` | Supervisor graph: routes to RAG, the HR agent or the IT agent; returns answer, verified actions, steps (header `X-Employee-Id`) |
| GET | `/api/v1/agent/runs/{id}` | Stored trace of one agent run (own runs only) |
| GET | `/api/v1/me` | Profile, leave balance, leave requests and open tickets for the demo identity |
| POST | `/api/v1/intent` | Intent label, confidence, route and probabilities (503 until a model is trained) |
| POST | `/api/v1/ask` | Grounded answer with `[S#]` citations, abstention reason, token usage, timings (needs an LLM provider) |
| POST | `/api/v1/search` | Default pipeline (`EM_RETRIEVAL_PIPELINE`, hybrid + rerank); same body as below |
| POST | `/api/v1/search/keyword` | BM25 (`method: bm25`) or PostgreSQL full-text (`method: fts`) |
| POST | `/api/v1/search/hybrid` | Semantic + keyword fused with RRF; `rerank` (default true), `keyword_method`, `candidates` |
| POST | `/api/v1/search/semantic` | Dense retrieval: `query`, `top_k`, `index`, `filters` (access levels, departments, documents, superseded) |
| GET | `/api/v1/search/indexes` | Retrieval indexes with model, chunking config and counts |

Every response carries an `X-Request-ID` header; errors return `{code, message, request_id}`.

**Security note:** authentication and RBAC arrive in Phase 8. Until then the API is for
local use only, which is why Docker Compose binds ports to `127.0.0.1`.

## Project layout

```
src/enterprisemind/     core library (config, db, ingestion, embeddings, retrieval, llm, rag, intent, enterprise, agents, mcp_server)
backend/app/            FastAPI layer (routers, schemas, dependency injection)
migrations/             Alembic migrations
data/documents/         manifest.yaml, corpus/ (MD/TXT + generated PDFs), pdf_sources/
scripts/                build_corpus.py, ingest_corpus.py, db-init/
tests/                  pytest suite
configs/                versioned pipeline configuration
reports/                measured results only
docs/                   plan, progress, decisions, interview prep, phase reports
```

## Documentation

- [docs/PLANNING.md](docs/PLANNING.md): requirements, architecture, MVP, stack, datasets, roadmap
- [docs/PHASE1_REPORT.md](docs/PHASE1_REPORT.md), [docs/PHASE2_REPORT.md](docs/PHASE2_REPORT.md), [docs/PHASE3_REPORT.md](docs/PHASE3_REPORT.md), [docs/PHASE4_REPORT.md](docs/PHASE4_REPORT.md), [docs/PHASE5_REPORT.md](docs/PHASE5_REPORT.md), [docs/PHASE6_REPORT.md](docs/PHASE6_REPORT.md), [docs/PHASE7_REPORT.md](docs/PHASE7_REPORT.md): what each phase delivered, with actual results
- [reports/retrieval/](reports/retrieval/), [reports/rag/](reports/rag/): retrieval and answer evaluation reports
- [docs/DECISIONS.md](docs/DECISIONS.md): technical decision log
- [docs/PROGRESS.md](docs/PROGRESS.md): development progress
- [docs/INTERVIEW_PREP.md](docs/INTERVIEW_PREP.md): concepts and interview questions per phase

## License

MIT (see `pyproject.toml`).
