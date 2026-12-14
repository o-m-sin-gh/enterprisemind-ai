# Phase 11 Report: Deployment and documentation

Status: **complete** (2026-12-14). This is the last phase in PLANNING.md. Every result below
was measured in the build sandbox (Linux, 4 CPUs, Docker, no hosted LLM key).

The exit criterion is "fresh-clone setup works from README". To check it, I cloned the
repository into an empty folder, followed the README's Docker path step by step, fixed every
gap that showed up, and ran the browser smoke test against the resulting stack.

## 1. Features implemented

- **`scripts/init_env.py`** (standard library only): creates `.env` from `.env.example` with
  a random JWT secret and the demo password typed at a hidden prompt. It refuses to overwrite
  an existing `.env`.
- **`scripts/setup_demo.py`**: one idempotent command for the whole demo setup:
  1. migrations
  2. PDF rendering
  3. ingestion (duplicates skipped)
  4. semantic index (skipped if one is active)
  5. synthetic HR/IT records and accounts (skipped if present; only missing passwords are set)
  6. MiniLM intent model (skipped if present)

  It works in Docker (`docker compose exec api python scripts/setup_demo.py`) and on the host.
- **Docker Compose fixes for a fresh clone:**
  - The intent model now lives in a writable named volume (`intent`), not a host folder that
    a fresh clone does not have.
  - The model cache folder is created and owned by the app user in the image.
  - `EM_DEMO_PASSWORD` is passed to the API container so seeding can set passwords.
  - The compose header comment is updated.
- **The API picks up an intent model trained after start-up**, without a restart.
- **Docs:**
  - README rewritten around the new setup (status, limitations, LLM options including Ollama
    from Docker).
  - `docs/DEPLOYMENT.md`: services, prerequisites, first start, configuration, everyday
    commands, troubleshooting, and what production would need.
  - `docs/DEMO.md`: a five-minute demo script with the measured numbers to quote.
  - Interview pack: a pitch, the architecture in one minute and a numbers cheat sheet with
    sources at the top of `docs/INTERVIEW_PREP.md`, plus Phase 11 questions.
- **Git history:** at your request, the `Co-Authored-By` and `Claude-Session` lines were
  removed from every commit message, and all commits are authored and committed by
  `o-m-sin-gh <omsi21803@gmail.com>` (Phases 1-2 previously showed another name). File
  contents are unchanged (checked with `git diff` against the old history). Commit ids
  changed, so the docs now cite the new ids. The Phase 10 run's own `manifest.json` keeps the
  id that existed when it ran (`44ab389`, now `1c3be01`).

## 2. Files created or modified

- New:
  - `scripts/init_env.py`
  - `scripts/setup_demo.py`
  - `tests/test_setup_scripts.py`
  - `docs/DEPLOYMENT.md`
  - `docs/DEMO.md`
  - `docs/PHASE11_REPORT.md`
- Modified:
  - `docker-compose.yml`
  - `backend/Dockerfile`
  - `backend/app/state.py`
  - `README.md`
  - `docs/INTERVIEW_PREP.md`
  - `docs/PROGRESS.md`
  - `docs/PLANNING.md`
  - `reports/RESULTS.md`
  - `docs/PHASE10_REPORT.md` (new commit id)

## 3. Commands (Windows PowerShell)

```powershell
git clone <your-repo-url> enterprisemind-ai
cd enterprisemind-ai
python scripts\init_env.py
docker compose up -d --build
docker compose exec api python scripts/setup_demo.py
Start-Process http://127.0.0.1:8080
```

Host development, tests and evaluations: README "Option B", `docs/DEPLOYMENT.md`.

## 4. Expected behaviour

After the five commands, the app on port 8080 accepts `EMP-010` (and the other demo accounts)
with your demo password. Search, documents, reviews, approvals, the evaluation dashboard,
Operations and the audit log work. Chat answers need an LLM: Groq key, OpenAI key or Ollama.
Without one, `/ask` returns a clear 503.

## 5. Actual execution results

### Fresh clone (Docker, compose project `emfresh2`, new volumes)

1. Cloned the committed repository into `/tmp/fresh`. `init_env.py` wrote `.env` with exactly
   one JWT secret and one demo password.
2. `docker compose build api` with `PRELOAD_MODEL=false`. The frontend image was built from
   the same steps with mirrored base images, because of the sandbox's Docker Hub rate limit
   (Phase 9).
3. `docker compose up -d`: db and api healthy, `/ready` ok (database, schema, pgvector 1.0.0).
4. `setup_demo.py`:
   - The first attempts failed, which exposed the gaps listed below.
   - After the fixes it finished: migrations 1.0 s, PDFs 0.4 s, ingestion 1.1 s, index 8.0 s,
     seed 3.0 s, intent model 14.5 s.
   - A second run skipped the index, seed and intent steps.
5. Browser smoke test against port 8080 (no LLM): **13/13 checks passed**. Through the API:
   - `hello` was routed to smalltalk by the freshly trained intent model.
   - `/ask` returned 503 `llm_unavailable` with the message to set a Groq key, as expected
     without a key.

Gaps found by the fresh-clone run, all fixed and re-verified:

| Gap | Effect | Fix |
|---|---|---|
| README told you to append `EM_JWT_SECRET=` to a `.env` that already has an empty `EM_JWT_SECRET=` line | Two keys in `.env`; which one wins depends on the tool | `scripts/init_env.py` sets the existing key |
| Compose mounted `./artifacts/intent` from the host, which a fresh clone does not have | No intent model in Docker unless you trained one on the host first | Named volume; `setup_demo.py` trains into it |
| With `PRELOAD_MODEL=false`, the `hfcache` volume's mount point was created by Docker as root | Index build failed: `Permission denied: /home/appuser/.cache/huggingface/hub` | Image creates the folder owned by `appuser` |

Sandbox-only workaround, not a project change: the container could not download models from
the Hugging Face CDN through the sandbox network. I copied the two MiniLM models from the
host's cache into the container's cache volume. On a normal machine they download on first
use, or are baked in with the default `PRELOAD_MODEL=true`. The default build with
`PRELOAD_MODEL=true` was not tested here (the sandbox cannot download during builds; see
Phase 2).

### Tests and checks
| Check | Result |
|---|---|
| `pytest -q` | 221 passed, 8 skipped (1 new) |
| `ruff check .`, `ruff format --check .` | clean |
| Frontend `tsc`, `npm test` | clean, 9/9 |
| CI workflow file | parses (3 jobs: lint-and-test incl. the reproducibility step, docker-build, frontend); not run on GitHub (repository not pushed yet) |
| PostgreSQL integration tests | not re-run in Phase 11 (last run: Phase 8, 3 passed) |

## 6. Tests performed

`tests/test_setup_scripts.py`: `init_env.render` fills the existing keys exactly once. The
rest of the phase was verified end to end by the fresh-clone run (section 5), which a unit
test cannot replace.

## 7. Known limitations

- Local deployment only; nothing has been deployed to a server or cloud. Demo-grade security
  (no TLS, SSO, MFA or rate limiting).
- The default image build (models baked in) and the frontend build from Docker Hub images were
  not run in the sandbox. Equivalent builds with mirrors and `PRELOAD_MODEL=false` were.
- Windows commands were written for PowerShell but executed here on Linux. The Docker steps are
  the same on Docker Desktop; host paths use backslashes in the docs.
- CI has never run on GitHub.
- All LLM numbers are from a local 1.5B model on CPU.

## 8. Concepts learned

- **Idempotent setup:** each step checks state before acting, so the script is safe after a
  partial failure or an update.
- **Docker volume ownership:** a named volume copies the image folder's ownership on first
  mount. If the folder does not exist, it is created as root, and a non-root app cannot write.
- **Fresh-clone testing:** the only reliable way to test a README is to follow it from an
  empty folder; three of three gaps here were invisible on the development machine.
- **Rewriting history safely:** rewrite only unpublished history, check that trees are
  unchanged, and update documents that cite commit ids.

## 9. Acceptance criteria status

| Criterion (PLANNING Phase 11) | Status |
|---|---|
| Docker | Met: three-service Compose stack verified from a fresh clone |
| CI | Defined (backend, reproducibility, Docker build, frontend); not yet run on GitHub |
| Docs | Met: README, deployment guide, 11 phase reports, decisions, results |
| Demo | Met: `docs/DEMO.md` plus synthetic demo accounts |
| Interview pack | Met: pitch, architecture, numbers cheat sheet, questions for all phases |
| Fresh-clone setup works from README | Met in the sandbox (section 5), with the noted mirror and model-copy workarounds |

## 10. What's next (optional, beyond the plan)

- Push to GitHub and let CI run.
- Measure with your Groq key: `python scripts\run_eval_suite.py --llm --provider groq` and
  `python scripts\benchmark_api.py --tag groq`.
- Add answer streaming, an upload screen, OTLP export and a calibrated LLM judge.
