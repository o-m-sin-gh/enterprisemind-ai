# Deployment guide (Windows, local)

EnterpriseMind AI runs on one machine with Docker Compose. This guide covers a fresh setup
on Windows 10/11, the configuration you can change, and what to do when something fails. It
is a local demo deployment. It is not hardened for a shared network or the internet (see
"Going further" at the end).

## 1. What runs

| Service | Image | Port (localhost only) | Purpose |
|---|---|---|---|
| `db` | `pgvector/pgvector:pg16` | 127.0.0.1:5432 | PostgreSQL 16 + pgvector: documents, chunks, embeddings, HR/IT records, accounts, audit log, traces |
| `api` | built from `backend/Dockerfile` | 127.0.0.1:8000 | FastAPI: ingestion, retrieval, RAG, agents, approvals, ops metrics. Runs `alembic upgrade head` on start |
| `frontend` | built from `frontend/Dockerfile` | 127.0.0.1:8080 | nginx serving the React app; forwards `/api` to `api` (one origin, CSP headers) |

Volumes:
- `pgdata`: the database
- `docstore`: the uploaded files
- `hfcache`: the model cache
- `intent`: the trained intent model

`./reports` is mounted read-only so the Evaluation page can read the committed reports.

## 2. Prerequisites

- Docker Desktop with the WSL 2 backend, running. Give it at least 4 GB RAM (Settings >
  Resources).
- Git, and Python 3.11+ (only for `scripts\init_env.py`, which uses the standard library).
- About 6 GB free disk for images and models.
- Optional, for chat answers: a Groq API key, or Ollama installed on Windows.

## 3. First start

```powershell
git clone <your-repo-url> enterprisemind-ai
cd enterprisemind-ai
python scripts\init_env.py                      # creates .env (asks for the demo password)
docker compose up -d --build                    # first build: about 5-15 minutes
docker compose ps                               # db and api "healthy", frontend "Up"
docker compose exec api python scripts/setup_demo.py
Start-Process http://127.0.0.1:8080
```

`setup_demo.py` does the following. It is safe to run again; finished steps are skipped.
1. Applies the migrations.
2. Renders the 5 PDFs.
3. Ingests the 24 documents.
4. Builds and activates the semantic index `structure-200-40`.
5. Seeds the synthetic employees, leave, tickets and accounts. The accounts get the password
   from `EM_DEMO_PASSWORD`.
6. Trains the MiniLM intent classifier into the `intent` volume.

Demo accounts (all use your demo password):

| Login | Role | Try |
|---|---|---|
| `EMP-010` | employee (Arjun Nair) | chat, apply for leave, approve your own request card |
| `EMP-002` | employee and manager of EMP-010 | Reviews: decide Arjun's leave |
| `EMP-003` | hr_manager | sees the restricted HR document; reviews all leave |
| `EMP-004` | it_admin | sees confidential IT/security documents; approves access tickets |
| `EMP-120` | sys_admin | Operations, Audit log; document upload through the API |

## 4. Configuration (`.env`)

`.env.example` lists every setting with a comment. The most useful ones:

| Setting | Default | Notes |
|---|---|---|
| `EM_JWT_SECRET` | none (required) | The API refuses to start without it; `init_env.py` generates one |
| `EM_DEMO_PASSWORD` | none | Password given to the demo accounts when seeding |
| `EM_LLM_PROVIDER` | `groq` | `groq`, `openai`, `ollama`, `hf_local` (local transformers, slow on CPU), `none` |
| `EM_LLM_API_KEY` | none | Groq or OpenAI key. Stays in the API container, never sent to the browser |
| `EM_LLM_MODEL`, `EM_LLM_BASE_URL` | provider default | For example Ollama from Docker: `http://host.docker.internal:11434/v1` |
| `EM_AGENT_WRITE_APPROVAL` | `true` | Agent writes wait for the employee's confirmation |
| `EM_TRACING_ENABLED` | `true` | Request traces for the Operations page (no message text stored) |
| `POSTGRES_PASSWORD` | `enterprisemind` | Applied only when the `pgdata` volume is first created |

After changing `.env`, run `docker compose up -d` again. The API container is recreated with
the new values.

## 5. Everyday commands

```powershell
docker compose logs -f api                     # JSON logs with request ids
docker compose exec api python scripts/run_eval_suite.py --suites retrieval,approvals
docker compose exec api python scripts/prune_traces.py --days 7
docker compose stop                            # keep data
docker compose down                            # remove containers, keep volumes
docker compose down -v                         # also delete the database and models (fresh start)
```

Updating after a `git pull`: run `docker compose up -d --build`, then
`docker compose exec api python scripts/setup_demo.py`. Migrations run when the API starts.

## 6. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `docker compose up` stops with "Set EM_JWT_SECRET in .env" | Run `python scripts\init_env.py`, or set the value by hand (32+ characters) |
| Login says "Invalid credentials" for every user | The accounts were seeded without a password. Set `EM_DEMO_PASSWORD` in `.env`, run `docker compose up -d`, then `setup_demo.py` again (it only sets passwords that are missing) |
| Chat answers "LLM unavailable" (503) | No provider configured. Add a Groq key or Ollama settings (README, Option A) |
| Ollama from Docker cannot connect | Use `EM_LLM_BASE_URL=http://host.docker.internal:11434/v1`, and make sure `ollama serve` is running and the model is pulled |
| Port 5432, 8000 or 8080 already in use | Stop the other program, or change the left side of the port mapping in `docker-compose.yml` |
| Build fails while downloading models | Build with `docker compose build --build-arg PRELOAD_MODEL=false api`; the models then download on first use into the `hfcache` volume |
| First search or answer is slow | Models load on first use (about 10-50 s on CPU); later requests are fast. See `reports/ops/` for measured numbers |
| Database password changed but login to Postgres fails | The password only applies to a new volume: `docker compose down -v` (deletes data) |
| The Evaluation page lists missing reports | `./reports` must be present next to `docker-compose.yml` (it is in the repository) |

## 7. Going further (not done in this project)

For a shared or production deployment you would add:
- TLS termination and a real domain
- SSO (OIDC) with MFA instead of the demo login, and rate limiting
- a secrets manager instead of `.env`
- managed PostgreSQL with backups
- migrations as a separate job
- more than one API replica behind a load balancer
- a GPU or hosted LLM
- OTLP export of traces with alerting on latency, errors and token spend
- an external write-once store for the audit log

None of this has been built or tested here.
