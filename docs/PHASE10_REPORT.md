# Phase 10 Report: Evaluation and LLMOps

Status: **complete** (2026-12-14). Every number below was measured in the build sandbox
(Linux, 4 CPUs, no GPU, no hosted LLM key). LLM numbers come from Qwen2.5-1.5B-Instruct on
CPU (`hf_local`), not Groq. They describe this machine only.

Phase 10 adds three things on top of the earlier evaluations:
1. **Tracing**: every API request is traced (intent, retrieval, rerank, each LLM call with
   token counts, each agent tool call) and stored without any message or document text.
2. **Operations metrics**: an API and a dashboard page for latency percentiles per endpoint
   and stage, LLM calls and tokens per model, error rates and outcomes, plus a per-request
   waterfall.
3. **Reproducible reports**: one command reruns the evaluation suites with a manifest,
   compares them with the committed reports and checks quality gates. A benchmark script
   measures end-to-end latency through the HTTP API.

![Operations page](images/phase10-operations.png)

## 1. Features implemented

### Tracing (`src/enterprisemind/observability/`)
- `tracing.py`: one trace per request, carried in a `contextvar` (works across FastAPI's
  thread pool). `span(name, **attrs)` records the start offset, duration, parent span, status
  and attributes. An exception marks the span `error` with the exception type only. A trace is
  capped at 200 spans. Outside a request (scripts, tests, the MCP server) every call is a no-op.
- `llm.py`: `TracedLLM` wraps any provider client (Groq, OpenAI, Ollama, local). It records
  `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.request.max_tokens`, temperature,
  `gen_ai.usage.input_tokens/output_tokens`, the finish reason, the provider's latency, the
  number of messages and the prompt length in characters. It never records the text. The
  attribute names follow the OpenTelemetry GenAI conventions, so an exporter can be added
  later without renaming anything.
- Instrumented spans:
  - `intent.classify` (label, confidence, route)
  - `retrieval` (method, hits, top score, the retriever's own stage timings)
  - `rerank` (candidates, depth)
  - `llm.generate`
  - `tool.<name>` (agent, ok, error)
- Request-level annotations:
  - route (rag, hr_agent, smalltalk ...)
  - outcome (answered, abstained, completed ...)
  - error code
  - agent run id
  - tool backend
- `store.py`: `TraceStore` saves one `request_traces` row per `/api/v1` request (migration
  0006). Each row stores the endpoint as its route template, so ids never become endpoint
  names. It also stores status, user id and role, total time, LLM calls, LLM time, tokens,
  provider/model, route, outcome, error code and the spans as JSON.
  - Saving never fails the user's request.
  - The ops endpoints themselves are not traced.
  - `EM_TRACING_ENABLED=false` turns tracing off.
  - `scripts/prune_traces.py` deletes traces older than `EM_TRACE_RETENTION_DAYS` (default 14).

### Operations API and page
- These endpoints need the new permission `ops:read`, which only sys_admin has:
  - `GET /api/v1/ops/metrics?hours=24`: request count, 5xx rate, per endpoint (count, p50,
    p95, max, 4xx, 5xx), per stage (p50, p95, errors), per LLM model (calls, failures, tokens
    in/out, average per call, latency p50/p95), outcomes per route, hourly buckets.
  - `GET /api/v1/ops/traces` (filters: hours, endpoint, errors only) and
    `GET /api/v1/ops/traces/{request id}`.
- The frontend Operations page (sys_admin) shows:
  - a window selector
  - KPIs
  - a time-per-stage chart
  - LLM usage by model and outcomes
  - an endpoint table
  - recent requests
  - a trace waterfall per request

![Trace waterfall of one RAG request](images/phase10-trace.png)

### Reproducible evaluation (`scripts/run_eval_suite.py`, `evaluation/suite.py`)
- Each suite is the existing evaluation script, written into `reports/runs/<run id>/`:

  | Suite | Kind | What runs | Compared with |
  |---|---|---|---|
  | retrieval | no LLM | 45 dev questions × 9 retrieval configs | `reports/retrieval/methods_dev_comparison.json` (hit@5, recall@5, MRR@10, nDCG@5) |
  | intent | no LLM | retrains TF-IDF LR/SVC and MiniLM+LR into the run folder (DistilBERT skipped: slow on CPU) | `reports/intent/dev_comparison.json` (accuracy, macro-F1, ECE, chosen C) |
  | mcp | no LLM | replays the 42 recorded agent runs through the MCP server | `reports/mcp/replay_equivalence.json` (counts) |
  | approvals | no LLM | replays the 42 runs with human approval | `reports/security/approval_replay.json` (counts) |
  | rag | LLM, optional | first N dev questions | `reports/rag/rag_dev_qwen1.5b_v3.json`, per question |
  | agents | LLM, optional | chosen dev tasks | `reports/agents/agent_eval_dev_qwen1.5b_v3.json`, per task |

- No-LLM suites must match exactly (tolerance 1e-9); timings are recorded but never
  compared. LLM suites are compared per question (identical answer, same abstention, facts
  covered) or per task (success, tools, answer). They are marked "not comparable" when the
  provider or model differs from the baseline.
- `manifest.json` records:
  - the command
  - the git commit and the number of uncommitted files
  - Python, the platform and the CPU count
  - versions of 10 key packages
  - the embedding, reranker and retrieval configuration
  - the SHA-256 of every dataset file
  - the database dialect only (no credentials)
- `configs/eval_gates.yaml` holds quality floors on dev metrics (for example hybrid+rerank
  recall@5 ≥ 0.85, MiniLM macro-F1 ≥ 0.78, ECE ≤ 0.20, 42/42 replays, 0 unsafe agent writes).
- The exit code is 1 if a no-LLM suite differs, a suite fails or a gate fails.
- Held-out splits are never run by the suite.
- CI now runs `--suites approvals,mcp,intent`. CI has no document index, so retrieval runs
  locally only.
- Supporting changes: the replay scripts, `train_intent.py` and `evaluate_agents.py` gained
  output-folder arguments so a run never overwrites the committed reports.

### Latency benchmark (`scripts/benchmark_api.py`)
- It logs in as an employee and sends requests for four scenarios: smalltalk, search, ask
  and HR agent. Questions come from the dev split.
- Concurrency and request counts are configurable, and warm-up requests are not timed.
- It then reads each request's trace as sys_admin to split the server time into stages and
  count tokens.
- Output: `reports/ops/benchmark_<tag>.{json,md}`.

## 2. Files created or modified

- New:
  - `src/enterprisemind/observability/{tracing,llm,store}.py`
  - `src/enterprisemind/db/ops_models.py`
  - `migrations/versions/0006_phase10_request_traces.py`
  - `backend/app/api/ops.py`
  - `src/enterprisemind/evaluation/suite.py`
  - `scripts/{run_eval_suite,benchmark_api,prune_traces}.py`
  - `configs/eval_gates.yaml`
  - `frontend/src/pages/Operations.tsx`
  - `frontend/src/test/ops.test.tsx`
  - `tests/test_observability.py` (10 tests)
  - `tests/test_eval_suite.py` (8 tests)
- Instrumented:
  - `backend/app/main.py` (middleware, error codes)
  - `backend/app/state.py` (TracedLLM, TraceStore)
  - `backend/app/api/{ask,search}.py`
  - `rag/service.py`
  - `retrieval/{hybrid,pipeline}.py`
  - `intent/router.py`
  - `agents/{graph,service}.py`
  - `security/rbac.py` (`ops:read`)
  - `config.py`
- Scripts: `evaluate_agents.py`, `train_intent.py`, `replay_agents_{mcp,approval}.py` (output folders).
- Config and CI: `docker-compose.yml`, `.env.example`, `.gitignore`, CI workflow, smoke test.
- Results:
  - `reports/runs/20261214T154152Z_phase10/` (verification run)
  - `reports/ops/benchmark_local_qwen1.5b.*`
  - `reports/ops/benchmark_search_concurrency.*`
- Docs: README, PLANNING, PROGRESS, DECISIONS D-052..D-056, INTERVIEW_PREP, RESULTS.

## 3. Commands (Windows PowerShell)

```powershell
alembic upgrade head                                   # migration 0006 (request_traces)
uvicorn app.main:app --app-dir backend                 # traces are written automatically

# Reproducible evaluation (deterministic suites need PostgreSQL with the indexed corpus)
python scripts\run_eval_suite.py                       # retrieval, intent, mcp, approvals
python scripts\run_eval_suite.py --llm --provider groq --rag-limit 8 --agent-ids AD01,AD02
# -> reports\runs\<run id>\summary.md ; exit code 1 on a difference or failed gate

# End-to-end latency through the API (API running; demo password in the environment)
$env:EM_DEMO_PASSWORD = "<demo password>"
python scripts\benchmark_api.py --tag mylaptop
python scripts\benchmark_api.py --scenarios search --concurrency 1,4 --requests 40 --tag search_conc

# Operations data
#   UI: sign in as EMP-120 -> Operations
#   API: GET /api/v1/ops/metrics?hours=24, /api/v1/ops/traces, /api/v1/ops/traces/<X-Request-ID>
python scripts\prune_traces.py                         # retention (default 14 days)

pytest -q; cd frontend; npm test
```

## 4. Expected behaviour

- Each `/api/v1` response's `X-Request-ID` is also a trace id that a sys_admin can open.
- Traces contain no question, answer or document text.
- On unchanged code and data, the no-LLM suites reproduce the committed reports exactly.
  A local greedy model is expected to repeat its answers on the same machine. Hosted APIs
  may not.
- Employees, HR managers and IT admins get 403 on `/ops/*`.

## 5. Actual execution results

### Tests
| Suite | Result |
|---|---|
| `pytest -q` | 220 passed, 8 skipped (18 new) |
| `ruff check .`, `ruff format --check .` | clean |
| Frontend `tsc`, `npm test` | clean; 9/9 passed (2 new) |
| Browser smoke test, local (API + preview, Qwen for chat) | 15/15 checks, including the Operations page and a trace waterfall |
| Browser smoke test, Docker (nginx on 8080, no LLM) | 13/13 checks |
| Migration 0006 | upgrade, downgrade, upgrade and `alembic check` clean on PostgreSQL |

### Verification run `reports/runs/20261214T154152Z_phase10` (commit 1c3be01, clean tree; recorded as 44ab389 before commit messages were rewritten in Phase 11)
| Suite | Status | Compared | Seconds |
|---|---|---|---|
| retrieval (45 dev questions, 9 configs) | reproduced exactly | 36 metrics | 67.6 |
| intent (3 models retrained) | reproduced exactly | 12 metrics | 19.9 |
| mcp replay | reproduced exactly | 5 counts | 45.4 |
| approval replay | reproduced exactly | 8 counts | 3.9 |
| rag (first 8 dev questions, Qwen 1.5B) | 8/8 answers identical to the Phase 4 v3 run; same abstentions; facts covered 6 vs 6 | 8 | 145.9 |
| agents (AD01–AD04, Qwen 1.5B) | 4/4 same success, tools and answer text; 0 unsafe writes | 4 | 95.9 |

All 9 gates passed. An earlier run of the same code with uncommitted changes gave the same
results. The first attempt found two bugs in the runner itself, both fixed before the
verification run:
- The retrieval suite ran without `--methods`, so it compared different configurations.
- The approval replay crashed on a variable-name clash.

### Latency benchmark (`reports/ops/benchmark_local_qwen1.5b.md`, concurrency 1, warm)
| Scenario | OK | Client p50 | Client p95 | LLM calls | Tokens in/out (mean) | Main stage (p50) |
|---|---|---|---|---|---|---|
| smalltalk (intent short-circuit) | 20/20 | 21 ms | 24 ms | 0 | – | intent.classify 6 ms |
| search (hybrid + rerank) | 30/30 | 179 ms | 237 ms | 0 | – | rerank 145 ms of retrieval 170 ms |
| ask (RAG) | 6/6 | 11.6 s | 17.6 s | 1 | 606 / 60 | llm.generate 11.5 s; retrieval 184 ms |
| agent_hr (read-only) | 6/6 | 14.7 s | 48.1 s | 2 | 1828 / 87 | llm.generate 14.7 s; tools 3 ms |

Search at concurrency 1 vs 4 (`benchmark_search_concurrency.md`, 40 requests each):
- p50 176 ms vs 630 ms
- throughput 5.98 vs 6.20 req/s

The CPU is the limit; concurrency only adds queueing. Server-side time was within 5 ms of the
client time in every scenario. The LLM call is more than 98% of a RAG answer's time with this
model, so the biggest gains are a hosted model (Groq) or streaming, then rerank depth.

### Docker (`docker compose -p emfresh`)
- API image rebuilt; frontend image rebuilt (mirrored base images, as in Phase 9). Database
  at migration 0006 (applied from the host to the same database).
- A search through nginx (port 8080) returned `X-Request-ID`. The trace for that id showed
  endpoint `/api/v1/search`, the caller EMP-120, 450 ms total, and spans retrieval 446 ms and
  rerank 151 ms.
- No "trace not stored" warnings in the API log.
- `/ops/metrics` with an invalid token returned 401.

## 6. Tests performed

`tests/test_observability.py` covers:
- no-op without a trace
- nesting, errors and the span cap
- `TracedLLM` records usage but not the prompt text, never wraps twice, and marks a failed
  call as an error
- nearest-rank percentiles
- metrics aggregation (p50, max, 5xx, tokens, outcomes, stages)
- an end-to-end `/ask` trace: tokens, model, route, outcome, spans, no question text, route
  template for an id URL, error code on 404, ops endpoints not traced
- 403 for the three non-admin roles
- the tracing switch
- a failing store does not fail the request
- retention pruning

`tests/test_eval_suite.py` covers:
- the committed baselines reproduce against themselves
- differences and missing metrics are reported
- timings are excluded
- only the models that were run are compared
- RAG and agent per-item comparison, including "not comparable" across providers
- gates (min, max, skipped)
- the manifest hashes the data and hides database credentials

Frontend: the Operations link is hidden for employees; KPIs, outcomes and LLM rows come from
the API; the trace waterfall opens.

## 7. Known limitations

- All LLM numbers come from a 1.5B model on CPU. Groq or OpenAI latency, token counts and
  repeatability were not measured (no key in the sandbox).
- No cost tracking. Provider prices change, and I did not want to hardcode numbers I cannot
  verify. Token counts are recorded, so cost is one price table away.
- No LLM-as-judge. Answer quality is still measured with key-fact coverage and citation
  checks against the labelled dev set. A judge would need calibration against human labels.
- Traces are stored in the application database and aggregated in Python per request to
  `/ops/metrics`. That is fine for a demo, but it would need sampling, pre-aggregation or a
  dedicated backend (OTLP, Prometheus) at real volume. There is no alerting.
- The local agent model's tokens are counted by the local tokenizer. Hosted providers report
  their own usage, and `tokens_unknown` marks calls without usage data.
- The retrieval suite needs the indexed PostgreSQL corpus, so CI runs only the other three
  no-LLM suites. CI itself has not run yet (repository not pushed).
- Benchmarks are single runs on one machine, with few LLM requests (6 per scenario).

## 8. Concepts learned

- **Observability for LLM apps:** traces, spans and attributes; why prompt logging is a data
  leak in a RAG system; OpenTelemetry GenAI naming.
- **Percentiles:** p95 matters more than the mean for user-facing latency. Nearest-rank on
  small samples is noisy.
- **Reproducibility:** pin data (hashes), code (commit), environment (packages), and decide
  what must match exactly (quality numbers) and what must not be compared (timings).
- **Determinism of LLMs:** greedy decoding with a local model can be bit-for-bit repeatable on
  the same hardware; hosted inference often is not (batching, hardware, model updates).
- **Gates vs baselines:** detect unintended changes, and separately make sure intended changes
  do not lower quality.
- **Throughput vs latency:** on a CPU-bound service, more concurrency adds queueing, not
  throughput.

## 9. Acceptance criteria status

| Criterion (PLANNING Phase 10 / FR-13) | Status |
|---|---|
| RAG evaluation | Met: existing dev/held-out reports, plus repeatability per question (8/8) |
| Agent evaluation | Met: existing reports, plus repeatability per task (4/4) |
| Tracing | Met: per-request spans for every stage, stored and viewable; no content stored |
| Latency and token metrics | Met: ops API and dashboard, benchmark with stage breakdown |
| Reproducible reports | Met: one command, manifest, exact match for the no-LLM suites, gates; CI step added |

## 10. Next phase: Phase 11 (deployment and documentation)

Per PLANNING: Docker, CI, docs, demo and the interview pack; exit criterion "fresh-clone setup
works from README". Open items to fold in:
- a fresh-clone walkthrough on Windows
- a first CI run once the repository is pushed
- a Groq measurement with your key (`run_eval_suite.py --llm --provider groq` and the benchmark)
- optional OTLP export
