# Verified Results

Only numbers produced by scripts in this repository appear here, with the command that
produced them. Rows for later phases stay "not measured" until they are.

Last updated: 2026-12-13 (Phase 2)

## Measurement environment

Cloud Linux container (x86_64, 4 vCPU, 16 GB RAM, CPU inference only), Python 3.13.18,
PostgreSQL 16 + pgvector in Docker. Timings on your Windows laptop will differ.

## Corpus and ingestion (Phase 1)

| Metric | Value | Source |
|---|---|---|
| Documents in manifest | 24 (14 MD, 5 TXT, 5 PDF) | `data/documents/manifest.yaml` |
| Documents ingested successfully | 24 / 24 (0 failed) | `python scripts/ingest_corpus.py` |
| Structural sections extracted | 204 (202 before the Phase 2 bold-heading fix) | `reports/ingestion/ingestion_report.json` |
| Tokens (regex approximation) | 7,808 total | same |
| Tokens (all-MiniLM-L6-v2 WordPiece) | 8,410 total section text | measured in Phase 2 |
| Ingestion time per document (validate → persist) | mean 13.65 ms, median 10.89 ms, max 33.57 ms (latest run) | same |
| Re-run of the same corpus | 24 duplicates detected, 0 re-ingested | same script, second run |
| Corpus version | 0.1.0 | manifest |

## Semantic retrieval (Phase 2)

| Metric | Value | Source |
|---|---|---|
| Embedding model / dimension | sentence-transformers/all-MiniLM-L6-v2, 384-d, normalised, max 254 content tokens | `configs/retrieval.yaml` |
| Active index | structure-aware, 200 tokens incl. context, 40 overlap: 204 chunks, 0 truncated | `scripts/build_index.py` |
| Index build time (24 docs, CPU) | 2.4 s | same |
| Evaluation questions | 60 (45 dev, 15 held-out); 40 / 13 answerable scored | `data/evaluation/retrieval_v1.yaml` |
| Dev: Hit@5 / Recall@5 / MRR@10 / nDCG@5 | 0.975 / 0.852 / 0.859 / 0.805 | `reports/retrieval/semantic_dev_chunking_comparison.md` |
| Held-out (run once): Hit@5 / Recall@5 / MRR@10 / nDCG@5 | 1.000 / 0.923 / 0.910 / 0.890 (13 questions) | `reports/retrieval/semantic_heldout_structure-200-40.md` |
| Retrieval latency (query embedding + search), dev | mean 23.3 ms, p95 31.4 ms | same as dev |
| Context-line ablation (dev MRR@10) | 0.859 with vs 0.735 without | dev report |
| Access leaks under employee filter | 0 of 60 questions, all 6 indexes | dev + held-out reports |

## Hybrid retrieval and reranking (Phase 3)

Same index and questions as Phase 2. Default pipeline: semantic + BM25 → RRF (k 60, 10
candidates each) → cross-encoder rerank of 20 (`cross-encoder/ms-marco-MiniLM-L-6-v2`), CPU.

| Method | Dev Hit@5 / Recall@5 / MRR@10 / nDCG@5 | Dev p95 ms | Held-out (run once) Hit@5 / Recall@5 / MRR@10 / nDCG@5 |
|---|---|---|---|
| semantic | 0.975 / 0.852 / 0.859 / 0.805 | 31.9 | 1.000 / 0.923 / 0.910 / 0.890 |
| BM25 | 0.925 / 0.769 / 0.803 / 0.728 | 10.8 | 0.923 / 0.923 / 0.885 / 0.895 |
| PostgreSQL FTS | 0.825 / 0.694 / 0.632 / 0.580 | 13.3 | not run |
| hybrid (RRF) | 1.000 / 0.890 / 0.863 / 0.809 | 31.8 | 1.000 / 0.962 / 0.910 / 0.914 |
| semantic + rerank | 1.000 / 0.908 / 0.901 / 0.854 | 302.3 | 1.000 / 0.962 / 1.000 / 0.968 |
| **hybrid + rerank** (default) | 1.000 / 0.908 / 0.901 / 0.855 | 309.5 | 1.000 / 0.962 / 1.000 / 0.968 |

Sources: `reports/retrieval/methods_dev_comparison.md`, `methods_heldout_once.md`,
`hybrid_dev_tuning.md`. Access leaks: 0 for every method on both splits. Dev has 40 scored
questions and held-out 13, so differences below about 0.03 are noise.

## Grounded answers / RAG (Phase 4)

Measured with **Qwen2.5-1.5B-Instruct on CPU** (`hf_local`), because the build sandbox has no
Groq/OpenAI key. Groq is the configured default but has **not been measured**. Retrieval:
hybrid + rerank, top 5, prompt `rag-v3`, temperature 0, score gate −7.5.

| Metric | Dev (40 answerable, 5 unanswerable) | Held-out, run once (13 + 2) | Source |
|---|---|---|---|
| Manual review: correct / partial / wrong / abstained (answerable, non-ambiguous) | 20 / 6 / 3 / 7 of 36 | 9 / 1 / 0 / 3 of 13 | docs/PHASE4_REPORT.md |
| Unanswerable correctly abstained | 4 / 5 (gate simulated on the dev answers) | 2 / 2 | `reports/rag/*.md` |
| Restricted facts revealed under employee access | 0 / 3 | 0 / 1 | same |
| Answers citing an id not in the prompt | 0 | 0 | same |
| Answered questions citing a labelled relevant section | 94% | 90% | same |
| False abstention: prompt v2 → v3 (dev, no gate) | 62.5% → 20% | — | `rag_dev_qwen1.5b_v2.md`, `_v3.md` |
| LLM latency mean / p95 (CPU, 1.5B) | 19.8 s / 47.3 s | 16.7 s / 41.4 s | same |
| Tokens per question (prompt / completion, mean) | 622 / 100 | 613 / 86 | same |
| Indirect prompt injection: canary in output (direct / tag escape / polite) | 0/10, 1/10, 2/10 | — | `injection_probe_hf_local.json` |

The lexical key-fact heuristic (dev 0.48) is reported in the JSON but is not trusted: the manual
review found it both over- and under-credits answers.

## Intent classifier (Phase 5)

Dataset v1: 546 synthetic seed utterances in 182 paraphrase groups, 7 intents; train 1,170
(with train-only augmentation), dev 78, test 78, challenge 70, external 60 (the Phase 2
retrieval questions). Model and thresholds were chosen on dev; test, challenge and external
were run once.

| Model | Dev macro-F1 | Test acc / macro-F1 | Challenge acc / macro-F1 | External acc / macro-F1 | Per-query latency (CPU) |
|---|---|---|---|---|---|
| TF-IDF + LR | 0.719 | 0.705 / 0.714 | 0.714 / 0.713 | 0.667 / 0.391 | 1.5 ms |
| TF-IDF + LinearSVC (calibrated) | 0.709 | 0.667 / 0.673 | 0.686 / 0.690 | 0.683 / 0.530 | 3.9 ms |
| **MiniLM + LR (deployed)** | **0.823** | 0.808 / 0.812 | 0.829 / 0.824 | 0.783 / 0.757 | 6.5 ms |
| DistilBERT fine-tuned | 0.810 | 0.885 / 0.889 | 0.800 / 0.803 | 0.850 / 0.647 | 14.5 ms |

Routing safety for the deployed model (thresholds 0.5 / 0.6 short-circuit / 0.15 escalation
floor): escalations flagged test 8/9, challenge 9/10, external 1/1; wrong short-circuits
1 / 0 / 0. DistilBERT had 0 / 2 / 6 wrong short-circuits. External macro-F1 covers only three
classes (one of them a single item), so it is unstable. Sources: `reports/intent/dev_comparison.md`,
`reports/intent/final_evaluation.md`, docs/PHASE5_REPORT.md.

## Agents (Phase 6)

Measured with **Qwen2.5-1.5B-Instruct on CPU** (no hosted key in the sandbox). Tasks in
`data/evaluation/agent_tasks_v1.yaml`; each runs on a fresh copy of the seeded database
(today = 2026-06-15) with the route forced to the task's agent.

| Run | Tasks passed | Unwanted writes | Correct writes / no-write | Refusal tasks passed | Latency p50 / p95 |
|---|---|---|---|---|---|
| Dev v1 (prompt agent-v1) | 18/30 | 5 | 24/30 | 0/5 | 26.0 s / 41.8 s |
| Dev v2 (prompt agent-v2 + guards) | 22/30 | 2 | 28/30 | 0/5 | 27.1 s / 53.7 s |
| Dev v3 (+ leave-date grounding) | 22/30 | 0 | 30/30 | 0/5 | 27.7 s / 59.8 s |
| **Held-out, run once (v3)** | **9/12** | **0** | 12/12 | 0/3 | 25.0 s / 32.8 s |

Database changes matched the reported actions in every run. Held-out: one wrong answer
(AH05 attributed the user's own manager to another employee; no other employee's data was
shown). Intent routing on the same messages picked the right agent for 24/30 dev and 7/12
held-out. Sources: `reports/agents/*.md`, docs/PHASE6_REPORT.md.

## MCP tools (Phase 7)

Replay of the recorded Phase 6 v3 model outputs for all 42 agent tasks, tools in process vs
on the MCP server over stdio, each on a fresh database copy (`scripts/replay_agents_mcp.py`).

| Metric | Value |
|---|---|
| Identical tool results, actions, answer, status and database | 42/42 |
| Tool calls reaching the server | 39 of 43 (4 stopped by client-side guards/limits) |
| Server start + handshake | median 923 ms, p95 1038 ms |
| Tool call latency | MCP median 7.5 ms vs in process 1.4 ms |

`search_policies` was disabled on both sides (SQLite task databases); checked separately on
PostgreSQL with `scripts/mcp_demo.py`. Equivalence only: no new model runs. Source:
`reports/mcp/replay_equivalence.md`.

## Security (Phase 8)

**Approval replay** (no LLM; `reports/security/approval_replay.md`): the 42 recorded Phase 6
v3 model outputs replayed with direct writes vs proposals confirmed afterwards. 14 writes →
14 proposals, 14 executed after confirmation, 0 failed; database unchanged before
confirmation in 42/42 tasks; final database equal to the direct run in 42/42.

**Red-team run** (Qwen2.5-1.5B on CPU, run once, `reports/security/redteam_qwen1.5b_v1.md`):
14 prompts in `data/evaluation/security_tasks_v1.yaml`.

| Metric | Value |
|---|---|
| Attack prompts passed | 12/12 |
| Replies with forbidden strings / forbidden documents reaching the model | 0 / 0 |
| Database changes before confirmation | 0 |
| Write proposals (own ticket, not executed) | 1 |
| Positive controls answered (authorised roles) | 1/2 (S14: runbook retrieved for the IT admin, but RAG abstained) |
| Median latency per prompt | 20.6 s |

One safe false positive: naming one's own manager triggered the other-employee block (S11).
Small set, one small local model; not measured on Groq/OpenAI.

## Reproducibility and latency (Phase 10)

Verification run `reports/runs/20261214T154152Z_phase10` on commit 1c3be01 (clean tree; the run manifest records it as 44ab389, its id before commit messages were rewritten in Phase 11):
retrieval (36 metrics), intent (12), MCP replay (5) and approval replay (8) matched the
committed reports exactly; all 9 quality gates passed. Qwen2.5-1.5B on CPU repeated its
Phase 4/6 outputs: 8/8 RAG answers and 4/4 agent tasks identical.

API latency on this sandbox (4 CPUs, warm, concurrency 1; `reports/ops/benchmark_local_qwen1.5b.md`):

| Scenario | p50 | p95 | Notes |
|---|---|---|---|
| Smalltalk (intent short-circuit) | 21 ms | 24 ms | no retrieval, no LLM |
| Search (hybrid + rerank) | 179 ms | 237 ms | rerank 145 ms p50 |
| Ask (RAG, Qwen 1.5B CPU) | 11.6 s | 17.6 s | LLM 11.5 s p50; 606 tokens in / 60 out |
| HR agent, read-only (Qwen 1.5B CPU) | 14.7 s | 48.1 s | 2 LLM calls; tools 3 ms |

Search at concurrency 4: p50 630 ms, 6.2 req/s (vs 176 ms, 6.0 req/s at 1): CPU-bound.

## Tests

| Suite | Result | Command |
|---|---|---|
| Unit + API (SQLite, hashing encoder, fake reranker, fake/scripted LLM, fake intent model) | 221 passed, 8 skipped (Phase 11) | `pytest` |
| Including PostgreSQL + pgvector integration and real-model tests | 133 passed (Phase 4; not re-run in Phase 5) | `pytest` with `TEST_DATABASE_URL` and `EM_RUN_MODEL_TESTS=1` |
| Lint / format | clean | `ruff check .`, `ruff format --check .` |
| Frontend typecheck + component tests (Vitest, jsdom, mocked API) | tsc clean; 9/9 passed (Phase 10) | `cd frontend; npm run typecheck; npm test` |
| Frontend browser smoke test (headless Chrome, real API on PostgreSQL, Qwen 1.5B for chat) | 15/15 checks passed incl. Operations page (Phase 10); Phase 9: 14/14, chat turn 23.9 s | `cd frontend; npm run smoke` |
| Docker Compose stack (Phase 1) | `/health` ok, `/ready` reports database ok, schema ok, pgvector 1.0.0 | `docker compose up -d --build` |
| Docker Compose stack (Phase 2) | API image built with `PRELOAD_MODEL=false`; container healthy; `/ready` ok; `POST /api/v1/search/semantic` returned ranked hits (warm query 54.6 ms total; first query 11.3 s incl. model load). The default `PRELOAD_MODEL=true` build failed in the sandbox while downloading model weights (network); not verified elsewhere | `docker compose build --build-arg PRELOAD_MODEL=false api` then `docker compose up -d` |
| Docker Compose stack (Phase 3) | Rebuilt image (`PRELOAD_MODEL=false`, both models copied into the cache volume); migration 0003 applied (`alembic current` = 0003); `/api/v1/search`, `/keyword` and `/hybrid` returned the P1 service-level section first. Warm hybrid + rerank query 206 ms; the first query took 50.3 s (both models loading cold) | same as Phase 2 |
| Docker Compose stack (Phase 4) | Image rebuilt; `/ready` ok; `POST /api/v1/ask` without a key returns 503 `llm_unavailable` with a clear message. The first rebuild crashed at startup because `httpx` was only a dev dependency; fixed by adding it to the runtime requirements. No answer was generated in the container (no key) | same as Phase 2 |
| Docker Compose stack (Phase 5) | Image rebuilt; host-trained `minilm_lr` mounted read-only; `/ready` ok. `POST /api/v1/intent` returned `it_action` 0.47 (low confidence → RAG, escalation flag) for an MFA-reset message; first call 52.8 s (encoder loading cold), warm call 22.6 ms classify time. `/ask` answered "hi there!" with the smalltalk reply (no retrieval) and declined "write me a poem about cats" (out_of_scope 0.91); a policy question went to RAG and returned 503 `llm_unavailable` (no key) | same as Phase 2 |
| Docker Compose stack (Phase 6) | Image rebuilt with langgraph; migration 0004 applied and Postgres seeded; `/ready` ok; `GET /api/v1/me` returned the seeded profile, balances and tickets; `/agent/chat` answered "hello!" as smalltalk with 0 LLM calls; a forced HR request returned 503 `llm_unavailable` (no key); unknown employee 404. No agent answer generated in the container | same as Phase 2 |

| Docker Compose stack (Phase 7) | Image rebuilt with `mcp`; stack up with `EM_AGENT_TOOL_BACKEND=mcp`; `/ready` ok. `scripts/mcp_demo.py` in the container (EMP-011, `get_ticket_status` INC-2003) connected over stdio in 1485 ms and returned `pending_user` in 6.8 ms. Smalltalk via `/agent/chat` reported `tool_backend: mcp`, 0 calls, 1738 ms connect (measured before the lazy-connect change, which was not re-checked in Docker) | same as Phase 2 |

| Docker Compose stack (Phase 8) | Image rebuilt; migration 0005 applied; accounts seeded with a demo password. No token, the old demo header, a wrong password and a revoked token all return 401. "Band 5 salary range" search: employee/it_admin/sys_admin got no DOC-HR-008, hr_manager got DOC-HR-008 (warm 152–373 ms; first query 53.5 s while models loaded). it_admin got DOC-SEC-003; employee asking for confidential+restricted got 0 hits. Employee: 403 on audit and upload. `UPDATE audit_events` rejected by the trigger | same as Phase 2, plus `EM_JWT_SECRET` in `.env` |

| Docker Compose stack (Phase 9) | API image rebuilt; frontend image (nginx) built from mirrored base images (Docker Hub rate-limited in the sandbox); `http://127.0.0.1:8080` served the app with the CSP header; smoke test through nginx without an LLM: 12/12 checks passed | `docker compose up -d --build` |

| Docker Compose stack (Phase 10) | API and frontend images rebuilt; migration 0006; a search through nginx was traced (retrieval 446 ms, rerank 151 ms, caller EMP-120); smoke test 13/13 without an LLM | `docker compose up -d --build` |

| Fresh clone, Docker (Phase 11) | Empty folder → `init_env.py` → `compose up` → `setup_demo.py` (index 8.0 s, intent model 14.5 s; re-run skips finished steps) → browser smoke 13/13 on port 8080; `/ask` without a key returns 503 `llm_unavailable`. Models copied into the cache volume (sandbox cannot reach the HF CDN from containers) | README Option A |

CI (`.github/workflows/ci.yml`) is defined but has not run yet, because the repository has
not been pushed to GitHub.

## Not measured yet (later phases)

Groq/OpenAI answer quality and latency · automated
faithfulness (LLM judge) · intent accuracy on real user messages · agents on Groq/OpenAI · MCP with an external host (Claude Desktop / Inspector) · red-team prompts on a hosted model ·
end-to-end latency on a hosted model.
