# Phase 9 Report: React frontend

Status: **complete** (2026-12-14). Every number below was measured in the build sandbox
(Linux, CPU only, no hosted LLM key, headless Chrome). Chat answers in the browser run came
from Qwen2.5-1.5B on CPU (`EM_LLM_PROVIDER=hf_local`), not Groq.

Phase 9 adds a React + TypeScript workspace on top of the Phase 1–8 API: login, chat with
sources and approval cards, a personal workspace, approvals, manager/IT review queues, a
role-filtered knowledge base, a retrieval playground, an evaluation dashboard built from the
committed report files, and an audit view for system admins.

![Chat with an approval card](images/phase9-chat-approval.png)

## 1. Features implemented

| Screen | What it does | API used |
|---|---|---|
| Login | Employee id or work email + password; generic error; password field cleared on failure | `POST /auth/login`, `GET /auth/me` |
| Assistant (chat) | Route selector (auto, knowledge, HR agent, IT agent), example prompts, last 6 turns sent as history. Shows the answer, numbered sources, notices, a warning when the reply claims an action that did not happen, badges (route, status, intent, LLM/tool calls, seconds, tool backend) and an expandable agent trace | `POST /agent/chat` |
| Approval cards | Each proposed change shows the exact action, request id and expiry; Approve/Reject call the Phase 8 endpoints; the result ("Done. Leave request LR-… is pending (your manager approves it next)" or "Not done: …") comes from the server | `POST /approvals/{id}/approve`, `/reject` |
| My workspace | Profile, leave balance chart (used / pending / available), leave requests, open tickets | `GET /me` |
| My approvals | Own proposals by status; pending ones as approval cards | `GET /approvals` |
| Reviews | Managers: direct reports' leave (HR manager: everyone's); IT admins: access requests. Approve/reject | `/leave-requests/review`, `/it/access-requests` |
| Knowledge base | Documents the caller's role may read (title and department filters, access badges); section view | `GET /documents`, `/documents/{id}?include_sections=true` |
| Retrieval playground | One query through semantic, BM25, hybrid (RRF) and hybrid + rerank side by side, with browser and server timings | `/search/semantic`, `/search/keyword`, `/search/hybrid` |
| Evaluation | Charts and tables from the committed evaluation reports, each block naming its source file; missing files are listed, never filled in | `GET /reports/summary` (new) |
| Audit log | sys_admin only (link hidden otherwise, API also enforces it); filter by action prefix and outcome | `GET /audit` |

Security choices in the browser:
- The bearer token lives in memory only (module variable + React state), not in localStorage,
  sessionStorage or cookies. A reload logs you out; a 401 returns to the login page.
- The browser only talks to its own origin. In development Vite proxies `/api`; in Docker
  nginx does. LLM provider keys stay in the API container and never reach the frontend.
- The UI hides links the role cannot use, but every check is still done by the API; the UI is
  convenience, not enforcement.
- nginx sends a Content-Security-Policy (`default-src 'self'`, no framing), `nosniff`,
  `no-referrer`; the page has a `no-referrer` meta tag too.
- An error boundary around each page keeps one broken page from blanking the app.

Backend addition: `GET /api/v1/reports/summary` (needs `assistant:use`) reads the JSON report
files under `EM_REPORTS_DIR` (default `reports/`; in Docker the repository's `reports/` folder is
mounted read-only at `/app/published_reports`). It only reads files; it never runs an evaluation.

## 2. Files created or modified

- `frontend/` (new): `package.json` + `package-lock.json` (exact versions: React 19.3.1,
  TypeScript 7.0.2, Vite 8.4.3, Tailwind 4.3.5, TanStack Query 5.108.7, Recharts 3.11.3,
  Vitest 5.1.2, Testing Library 16.3.3, playwright-core 1.66.0), `vite.config.ts`,
  `tsconfig.json`, `index.html`, `Dockerfile`, `nginx.conf`, `.dockerignore`
- `frontend/src/`: `api.ts` (fetch wrapper, `ApiError`, in-memory token, 401 handler),
  `auth.tsx`, `App.tsx` (hash routing, sidebar, lazy-loaded chart pages), `types.ts`,
  `components/` (`ui.tsx`, `ApprovalCard.tsx`, `ErrorBoundary.tsx`), `pages/` (Chat,
  Workspace, Approvals, Reviews, Documents, Playground, Metrics, Audit, Login)
- `frontend/src/test/`: `setup.ts`, `helpers.tsx` (fetch mock, users), `app.test.tsx` (7 tests)
- `frontend/scripts/smoke.mjs`: browser smoke test against a running API
- `src/enterprisemind/evaluation/summary.py`, `backend/app/api/reports.py`, `config.py`
  (`reports_dir`), `backend/app/main.py`; `tests/test_reports_summary.py` (4 tests)
- `docker-compose.yml` (frontend service on 127.0.0.1:8080, reports mount), `.dockerignore`
  (keeps `frontend/` out of the API image), `.github/workflows/ci.yml` (frontend job)
- `docs/images/phase9-*.png` (screenshots of synthetic data), README, PLANNING, PROGRESS,
  DECISIONS (D-047 to D-051), INTERVIEW_PREP, `reports/RESULTS.md`

## 3. Commands (Windows PowerShell)

```powershell
# Node.js 22 LTS. API running as in Phase 8 (uvicorn on 127.0.0.1:8000, .env with EM_JWT_SECRET)
cd frontend
npm ci
npm run dev          # http://127.0.0.1:5173 (proxies /api to 127.0.0.1:8000; set $env:EM_API_URL to change)
npm run typecheck
npm test             # component tests (jsdom, mocked API)
npm run build        # production build into dist/
npm run preview      # serves dist/ on http://127.0.0.1:4173 with the same proxy

# Browser smoke test (needs the API + preview running and Chrome installed)
$env:EM_DEMO_PASSWORD = "<your demo password>"
$env:CHROME_PATH = "C:\Program Files\Google\Chrome\Application\chrome.exe"
$env:EM_UI_URL = "http://127.0.0.1:4173"
npm run smoke        # set $env:EM_SMOKE_SKIP_CHAT = "1" if the API has no LLM configured

# Docker: API + database + nginx frontend on http://127.0.0.1:8080
cd ..
docker compose up -d --build
```

## 4. Expected behaviour

- Unknown user or wrong password: "Invalid credentials." and the password field is cleared.
- An employee sees 22 of the 24 documents (no restricted HR document, no confidential
  security document); the HR manager also sees DOC-HR-008; no Audit log link for employees.
- "Apply casual leave on 21 December" to the HR agent: the reply plus one approval card;
  nothing changes until Approve; after Approve the request is pending with the manager, who
  sees it under Reviews.
- The Evaluation page shows only numbers present in `reports/`; a missing file is named.

## 5. Actual execution results

### Tests

| Suite | Result |
|---|---|
| `npm run typecheck` (tsc 7.0.2, strict) | no errors |
| `npm test` (Vitest, jsdom) | 7/7 passed |
| `npm run build` | succeeded; main JS 283.84 kB (87.62 kB gzip), charts chunk 432.93 kB (122.31 kB gzip, loaded only on Workspace/Evaluation), CSS 21.29 kB |
| `pytest -q` | 202 passed, 8 skipped (4 new) |
| `ruff check .`, `ruff format --check .` | clean |

### Browser smoke test (headless Chrome, real API on PostgreSQL)

Against `vite preview` + uvicorn (hf_local Qwen 1.5B for chat): **14/14 checks passed**, whole
run 30.8 s. The chat turn took 23.9 s (29.5 s in the previous run) and produced one approval
card; approving returned "Done. Leave request LR-1077 is pending (your manager approves it
next)." The manager (EMP-002) then saw 1 pending request. Employee: 22 documents, no
DOC-HR-008; HR manager: DOC-HR-008 visible; sys_admin: audit log with 38 events; no browser
console errors.

The first browser run found a real bug that the jsdom tests missed: the chat page crashed in
Chrome with React's "destroy is not a function". The scroll effect returned the result of
`scrollIntoView`, which current Chrome returns as a Promise; React treats a returned value as
a clean-up function. Fixed (block-bodied effect), and the chat tests now stub `scrollIntoView`
to return a Promise so the regression stays covered. I also added the error boundary.

The model's reply in that run said the leave "has been submitted successfully" and mentioned
an email that does not exist; the UI showed its warning ("The reply mentions an action that
has not been carried out") next to the approval card. The small model's wording is still
wrong; the guard only makes it visible.

### Docker (`docker compose -p emfresh`)

The API image was rebuilt and the frontend image built; the stack ran with db, api and
frontend. `http://127.0.0.1:8080/` returned 200 with the CSP and `X-Frame-Options: DENY`
headers; `/ready` through nginx returned database ok, pgvector 1.0.0. Smoke test against
port 8080 with `EM_SMOKE_SKIP_CHAT=1` (no LLM in the container): **12/12 checks passed**
(23.4 s), including the evaluation dashboard reading the mounted reports.

Sandbox caveat: Docker Hub returned 429 (rate limit) and the container's npm could not reach
the registry through the sandbox proxy, so the image was built from the same steps with base
images from `public.ecr.aws/docker/library` and the proxy CA added (a sandbox-only copy of the
Dockerfile, not committed). The committed `frontend/Dockerfile` takes `NODE_IMAGE` and
`NGINX_IMAGE` build args for such mirrors. A plain `docker compose up -d --build` on your
machine was not run here.

## 6. Tests performed

Component tests (`frontend/src/test/app.test.tsx`, API mocked at `fetch`):
1. Login error shows the server's generic message and stays on the login page.
2. The token is sent as `Authorization: Bearer` and is not in localStorage, sessionStorage or
   `document.cookie`.
3. A 401 after login returns to the login page.
4. Employee: no Audit log link. 5. sys_admin: Audit log link shown.
6. Chat: answer, sources and an approval card; Approve calls the right endpoint once; the
   trace opens (with `scrollIntoView` returning a Promise, as in Chrome).
7. Unverified-claim warning is shown.

Backend (`tests/test_reports_summary.py`): summary matches the committed report files;
missing or unreadable files are listed and produce no numbers; the API reads
`EM_REPORTS_DIR`; no token gives 401.

Browser smoke test: listed in section 5.

## 7. Known limitations

- A reload logs you out (in-memory token, no refresh token). Deliberate for the demo; a
  production setup would use an httpOnly, SameSite cookie from a backend-for-frontend or OIDC.
- No streaming: chat waits for the whole answer (about 24–30 s with the 1.5B CPU model here).
- No document upload screen yet (the API supports it for sys_admin).
- Recharts makes the chart chunk 433 kB; it is lazy-loaded so the first page does not pay it.
- Accessibility: labelled controls and roles are used (the tests select by them), but no
  screen-reader or contrast audit was done. Only desktop width (1400 px) was checked.
- The Docker image build was verified only with mirrored base images (section 5).
- Browser smoke test ran once per configuration; latency numbers are single observations.

## 8. Concepts learned

- **SPA security:** the browser is untrusted, so the UI only hides what the server already
  refuses. Tokens in localStorage are readable by any injected script; memory is safer but
  does not survive a reload. CSP limits what an injected script could do.
- **Same-origin proxy:** Vite (dev) and nginx (Docker) forward `/api`, so no CORS is needed
  and the browser never sees provider keys.
- **Server state vs UI state:** TanStack Query caches API data and refetches after mutations
  (invalidate `approvals` and `me` after an approval).
- **Code splitting:** `React.lazy` keeps the chart library out of the first load.
- **Test pyramid for UIs:** fast component tests with a mocked API, plus one browser run
  against the real API, which caught a bug jsdom could not.

## 9. Acceptance criteria status

| Criterion (PLANNING Phase 9 / FR-12) | Status |
|---|---|
| Chat | Met (sources, approval cards, trace, warnings) |
| Knowledge base | Met (role-filtered list, section view; no upload screen) |
| Retrieval playground | Met (4 methods side by side with timings) |
| Agent view | Met (agent trace in chat, approvals, reviews) |
| Dashboards | Met (evaluation dashboard from committed reports, workspace chart, audit log) |
| Built and smoke-tested | Met: build, 7 component tests, browser smoke 14/14 (local) and 12/12 (Docker, no LLM) |

## 10. Next phase: Phase 10 (evaluation and LLMOps)

Per PLANNING: RAG and agent evaluation runs, tracing, latency and token metrics, reproducible
reports. Open items carried over: a Groq measurement (needs your key), streaming answers, and
token/latency monitoring per request that the dashboard can show.
