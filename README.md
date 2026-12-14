# EnterpriseMind AI

**Intelligent Enterprise Knowledge and Agentic Automation Platform**: a portfolio project
that builds, step by step, an enterprise AI system: document ingestion, hybrid retrieval
with reranking, grounded RAG with citations, a fine-tuned intent classifier, LangGraph
agents, MCP tools, human approval, evaluation and LLMOps.

> All documents and records are **synthetic**. They describe a fictional company
> ("Orbitra Solutions") and contain no real or confidential company data.

## Status: all 11 planned phases complete

Built and tested on synthetic data, and run locally with Docker Compose. It has not been
deployed to a server, and the login is demo-grade (no TLS, SSO or MFA). LLM results in the
reports come from a local 1.5B model on CPU. The default provider (Groq) needs your own key and
has not been measured. See [Limitations](#limitations).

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
| Login (JWT), RBAC with role-scoped retrieval, human approval of agent writes, manager/IT reviews, append-only audit log | Implemented and tested; red-team prompts run with a local 1.5B model (Phase 8) |
| React + TypeScript workspace: chat with sources and approval cards, reviews, knowledge base, retrieval playground, evaluation dashboard, audit log | Implemented; component tests and a browser smoke test against the real API (Phase 9) |
| Request tracing (stages, LLM tokens and latency; no content stored), ops metrics API and Operations page, reproducible evaluation runner with quality gates, API latency benchmark | Implemented; no-LLM suites reproduce the committed reports exactly (Phase 10) |

| Fresh-clone setup in Docker (`scripts/init_env.py`, `scripts/setup_demo.py`), deployment guide, demo script | Verified from an empty folder (Phase 11) |

Measured results live in [reports/RESULTS.md](reports/RESULTS.md). The plan is in
[docs/PLANNING.md](docs/PLANNING.md), and each phase has a report in `docs/PHASE<n>_REPORT.md`
(see [Documentation](#documentation)).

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
python scripts\init_env.py           # creates .env: random JWT secret + the demo password you type
docker compose up -d --build         # PostgreSQL+pgvector, the API (runs migrations) and the web app
docker compose ps                    # db and api should show "healthy"
docker compose exec api python scripts/setup_demo.py   # corpus, index, accounts, intent model (~1 min + downloads)
Start-Process http://127.0.0.1:8080  # sign in as EMP-010 with your demo password
```

`setup_demo.py` can be run again safely; finished steps are skipped. The first build downloads
PyTorch (CPU) and bakes the two small MiniLM models into the image (about 180 MB).

**Answers need an LLM.** Search, documents, reviews, approvals and the dashboards work
without one. For chat answers, add one of these to `.env`, then run `docker compose up -d`:

```powershell
# Groq (default provider, free key at https://console.groq.com/keys)
Add-Content .env "EM_LLM_API_KEY=<your Groq key>"
# or Ollama running on Windows (CPU is fine for llama3.2:3b): ollama pull llama3.2:3b
Add-Content .env "EM_LLM_PROVIDER=ollama"
Add-Content .env "EM_LLM_BASE_URL=http://host.docker.internal:11434/v1"
```

Full guide with troubleshooting: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). A five-minute demo
walkthrough: [docs/DEMO.md](docs/DEMO.md).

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

python scripts\init_env.py           # .env with a JWT secret and your demo password
# For chat answers: set EM_LLM_API_KEY (Groq) in .env, or EM_LLM_PROVIDER=ollama
docker compose up -d db              # PostgreSQL + pgvector on 127.0.0.1:5432
python scripts\setup_demo.py         # migrations, corpus, index, accounts, intent model
uvicorn app.main:app --app-dir backend --reload        # API on http://127.0.0.1:8000/docs

# second terminal: the web app (Node.js 22)
cd frontend; npm ci; npm run dev     # http://127.0.0.1:5173

# optional: evaluations
python scripts\run_eval_suite.py     # reruns the no-LLM evaluations and compares with reports\
```

> If you changed `POSTGRES_PASSWORD` in `.env`, update `EM_DATABASE_URL` to match. The
> database password is applied only when the Docker volume is first created; to reset it,
> run `docker compose down -v` (this deletes the local database).

### Try the API

Every `/api/v1` route needs a bearer token (Phase 8). Log in as one of the synthetic users
with the `EM_DEMO_PASSWORD` you set before seeding:

| User | Login | Role |
|---|---|---|
| Arjun Nair | `EMP-010` or arjun.nair@orbitra.example | employee (manager: Vikram Mehta, `EMP-002`) |
| Priya Sharma | `EMP-003` | hr_manager (reads restricted HR documents, reviews all leave) |
| Rahul Verma | `EMP-004` | it_admin (reads confidential IT/security documents, approves access tickets) |
| `EMP-120` | `EMP-120` | sys_admin (uploads/deletes documents, reads the audit log) |

```powershell
function Login($user) {
  $pw = Read-Host "Password for $user"
  $b = @{ username = $user; password = $pw } | ConvertTo-Json
  $t = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/auth/login -ContentType "application/json" -Body $b
  @{ Authorization = "Bearer $($t.access_token)" }
}
$h = Login "EMP-010"          # employee
$admin = Login "EMP-120"      # sys_admin, for uploads
Invoke-RestMethod http://127.0.0.1:8000/api/v1/auth/me -Headers $h
```

```powershell
# Upload a document (PowerShell 7+: Invoke-RestMethod -Form; curl.exe works in any version)
curl.exe -H "Authorization: $($admin.Authorization)" `
         -F "file=@data/documents/corpus/vpn_troubleshooting.md;filename=vpn.md" `
         -F "department=it" -F "access_level=internal" `
         http://127.0.0.1:8000/api/v1/documents/upload

Invoke-RestMethod "http://127.0.0.1:8000/api/v1/documents?department=hr" -Headers $h
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/documents/<id>?include_sections=true" -Headers $h
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/documents/<id>/status" -Headers $h
Invoke-RestMethod -Method Delete "http://127.0.0.1:8000/api/v1/documents/<id>" -Headers $admin
```

Search (PowerShell). `/api/v1/search` uses the default pipeline (hybrid + rerank):

```powershell
$body = @{ query = "What is the first response time for a P1 incident?"; top_k = 3 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/search -ContentType "application/json" -Body $body -Headers $h
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/search/semantic -ContentType "application/json" -Body $body -Headers $h
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/search/keyword -ContentType "application/json" -Body $body -Headers $h
```

Ask a question (needs `EM_LLM_PROVIDER` + key in `.env`; returns 503 `llm_unavailable` otherwise):

```powershell
$q = @{ question = "How many days of annual leave do employees get?" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/ask -ContentType "application/json" -Body $q -Headers $h
```

Intent classifier (train once, ~15 s on CPU; the model is not in git):

```powershell
python scripts\train_intent.py --models minilm_lr      # writes artifacts\intent\minilm_lr
$t = @{ text = "please reset my MFA, I lost my phone" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/intent -ContentType "application/json" -Body $t -Headers $h
```

Once a model exists, `/api/v1/ask` classifies first: greetings and off-topic requests are
answered without retrieval, everything else still goes through RAG (with an escalation or
"agent planned" notice where relevant).

Agents (needs an LLM provider; seed the demo HR/IT records and accounts once):

```powershell
alembic upgrade head
$env:EM_DEMO_PASSWORD = "<the demo password>"; python scripts\seed_synthetic.py
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/v1/me -Headers $h
$m = @{ message = "How many annual leave days do I have left?" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/agent/chat -Headers $h -ContentType "application/json" -Body $m

# Writes are proposed, not executed: confirm (or reject) the exact request
$m = @{ message = "Apply annual leave from 29 June to 1 July"; route = "hr_agent" } | ConvertTo-Json
$r = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/agent/chat -Headers $h -ContentType "application/json" -Body $m
$r.pending_approvals
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/v1/approvals/$($r.pending_approvals[0].approval_id)/approve" -Headers $h

# The manager (Vikram Mehta) then approves the leave itself
$mgr = Login "EMP-002"
Invoke-RestMethod http://127.0.0.1:8000/api/v1/leave-requests/review -Headers $mgr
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
Since Phase 8 the server only starts for an employee with an active account, its search and
resources follow that employee's role, and write tools return a proposal that the employee
confirms with `POST /api/v1/approvals/{id}/approve` (`EM_MCP_WRITE_APPROVAL=false` turns this
off). The start-up identity is still not authentication: whoever starts the process picks it.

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
| POST | `/api/v1/auth/login` | Work email or employee id + password; returns a 30-minute bearer token |
| POST | `/api/v1/auth/logout` | Revokes all of the caller's tokens |
| GET | `/api/v1/auth/me` | Caller's identity, role and permissions |
| POST | `/api/v1/agent/chat` | Supervisor graph: routes to RAG, the HR agent or the IT agent; returns answer, verified actions, pending approvals, steps |
| GET | `/api/v1/agent/runs/{id}` | Stored trace of one agent run (own runs; sys_admin any) |
| GET | `/api/v1/me` | Profile, leave balance, leave requests and open tickets of the caller |
| GET | `/api/v1/approvals` | The caller's proposed changes (`status=pending` etc.) |
| POST | `/api/v1/approvals/{id}/approve`, `/reject` | Confirm or reject one proposed change (owner only, single use, expires) |
| GET | `/api/v1/leave-requests/review` | Leave to review: direct reports (managers) or everyone (hr_manager) |
| POST | `/api/v1/leave-requests/{id}/decision` | `{"approve": true\|false}`; never your own request |
| GET/POST | `/api/v1/it/access-requests`, `/{id}/decision` | Access tickets awaiting approval (it_admin) |
| GET | `/api/v1/reports/summary` | Headline numbers from the committed evaluation reports (dashboard) |
| GET | `/api/v1/ops/metrics`, `/api/v1/ops/traces`, `/api/v1/ops/traces/{request id}` | Latency, tokens, errors and outcomes from request traces (sys_admin) |
| GET | `/api/v1/audit` | Audit log, filter by actor, action prefix, outcome, time (sys_admin) |
| POST | `/api/v1/intent` | Intent label, confidence, route and probabilities (503 until a model is trained) |
| POST | `/api/v1/ask` | Grounded answer with `[S#]` citations, abstention reason, token usage, timings (needs an LLM provider) |
| POST | `/api/v1/search` | Default pipeline (`EM_RETRIEVAL_PIPELINE`, hybrid + rerank); same body as below |
| POST | `/api/v1/search/keyword` | BM25 (`method: bm25`) or PostgreSQL full-text (`method: fts`) |
| POST | `/api/v1/search/hybrid` | Semantic + keyword fused with RRF; `rerank` (default true), `keyword_method`, `candidates` |
| POST | `/api/v1/search/semantic` | Dense retrieval: `query`, `top_k`, `index`, `filters` (access levels, departments, documents, superseded) |
| GET | `/api/v1/search/indexes` | Retrieval indexes with model, chunking config and counts |

Every response carries an `X-Request-ID` header; errors return `{code, message, request_id}`.

**Security:** every `/api/v1` route needs a bearer token; search, RAG, the agents and the MCP
server only see documents the caller's role may read (filtered in SQL); agent writes wait
for the employee's confirmation; security events go to an append-only audit log. This is a
demo setup (own login, no SSO/MFA, no TLS), so Docker Compose still binds to `127.0.0.1`.
See [docs/PHASE8_REPORT.md](docs/PHASE8_REPORT.md).

## Web app (Phase 9)

![Chat with an approval card](docs/images/phase9-chat-approval.png)

```powershell
# with the API running on 127.0.0.1:8000 (Node.js 22)
cd frontend
npm ci
npm run dev     # http://127.0.0.1:5173, sign in as EMP-010 with your EM_DEMO_PASSWORD
npm test
```

With Docker, `docker compose up -d --build` also starts the frontend on
http://127.0.0.1:8080 (nginx serves the build and forwards `/api` to the API container).
The token stays in browser memory (a reload signs you out) and provider keys never reach the
browser. See [docs/PHASE9_REPORT.md](docs/PHASE9_REPORT.md).

## Evaluation and operations (Phase 10)

```powershell
python scripts\run_eval_suite.py                 # reruns the no-LLM evaluations, compares with reports\, checks gates
python scripts\run_eval_suite.py --llm --provider groq --rag-limit 8
python scripts\benchmark_api.py --tag mylaptop   # end-to-end latency with per-stage breakdown
```

Every API request is traced (intent, retrieval, rerank, LLM tokens and latency, agent tools)
without storing questions, answers or document text. System admins see the data on the
Operations page or at `GET /api/v1/ops/metrics`. See [docs/PHASE10_REPORT.md](docs/PHASE10_REPORT.md).

## Project layout

```
src/enterprisemind/     core library (config, db, ingestion, embeddings, retrieval, llm, rag, intent, enterprise, agents, mcp_server, security)
backend/app/            FastAPI layer (routers, schemas, dependency injection)
frontend/               React + TypeScript workspace (Vite, Tailwind, TanStack Query, Recharts)
migrations/             Alembic migrations
data/documents/         manifest.yaml, corpus/ (MD/TXT + generated PDFs), pdf_sources/
scripts/                build_corpus.py, ingest_corpus.py, db-init/
tests/                  pytest suite
configs/                versioned pipeline configuration
reports/                measured results only
docs/                   plan, progress, decisions, interview prep, phase reports
```

## Limitations

- Synthetic data only (24 documents, about 60 employees); numbers do not transfer to a real
  corpus without re-evaluation.
- All LLM quality and latency numbers come from Qwen2.5-1.5B on CPU in the build sandbox.
  Groq/OpenAI were not measured (no key there).
- Demo-grade security: own login with JWT, no TLS, SSO, MFA or rate limiting; Compose binds
  to 127.0.0.1 only. Not deployed to any server or cloud.
- Traces are aggregated in the application database; no alerting, no cost tracking, no LLM
  judge. Details per phase in the reports' "Known limitations" sections.

## Documentation

- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): Windows setup (Docker or host), configuration, troubleshooting
- [docs/DEMO.md](docs/DEMO.md): five-minute demo script
- [docs/PLANNING.md](docs/PLANNING.md): requirements, architecture, MVP, stack, datasets, roadmap
- Phase reports, what each phase delivered with actual results: [1](docs/PHASE1_REPORT.md), [2](docs/PHASE2_REPORT.md), [3](docs/PHASE3_REPORT.md), [4](docs/PHASE4_REPORT.md), [5](docs/PHASE5_REPORT.md), [6](docs/PHASE6_REPORT.md), [7](docs/PHASE7_REPORT.md), [8](docs/PHASE8_REPORT.md), [9](docs/PHASE9_REPORT.md), [10](docs/PHASE10_REPORT.md), [11](docs/PHASE11_REPORT.md)
- [reports/retrieval/](reports/retrieval/), [reports/rag/](reports/rag/): retrieval and answer evaluation reports
- [docs/DECISIONS.md](docs/DECISIONS.md): technical decision log
- [docs/PROGRESS.md](docs/PROGRESS.md): development progress
- [docs/INTERVIEW_PREP.md](docs/INTERVIEW_PREP.md): interview pack (pitch, numbers, concepts and questions per phase)

## License

MIT (see `pyproject.toml`).
