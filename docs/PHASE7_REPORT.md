# Phase 7 Report: MCP server and client (typed enterprise tools)

Status: **complete** (2026-12-14). Every number below was measured in the build sandbox
(Linux, CPU only, no hosted LLM key). Nothing here was measured on Groq or OpenAI.

The HR/IT service methods from Phase 6 are now exposed through a **Model Context Protocol
(MCP) server** built on the official Python SDK (`mcp==2.3.0`). The agents can use their tools
either in process (default, `EM_AGENT_TOOL_BACKEND=local`) or through an MCP client that
spawns the server over stdio (`EM_AGENT_TOOL_BACKEND=mcp`). Both paths call the same
validated service code, and a replay of all 42 recorded agent runs gave identical results.

## 1. Features implemented

**MCP server** (`src/enterprisemind/mcp_server/`, run with `python -m enterprisemind.mcp_server`)

- **10 typed tools**, the same allow-listed registry the agents use:

  | Tool | Toolset | Writes | Annotations |
  |---|---|---|---|
  | get_my_profile, get_leave_balance, list_my_leave_requests | hr | no | read-only, idempotent |
  | apply_leave | hr | yes | idempotent (duplicate request is rejected by the service) |
  | cancel_leave_request | hr | yes | **destructive**, idempotent |
  | get_ticket_status, list_my_tickets | it | no | read-only, idempotent |
  | create_ticket, escalate_ticket | it | yes | idempotent |
  | search_policies | hr + it | no | read-only, idempotent |

  All tools set `open_world_hint=False` (they only touch the company database).
- **Input schemas are generated from the same Pydantic models** that validate the arguments
  (`model_json_schema()`, `additionalProperties: false`). There is one source of truth, so the
  schema a client sees cannot drift from the validation that runs.
- **No tool takes an employee id.** Identity is bound when the server starts
  (`EM_MCP_EMPLOYEE_ID`); one stdio process serves one employee. A model cannot ask for
  another person's data by changing an argument, because there is no such argument.
- **Toolsets:** `EM_MCP_TOOLSET=hr|it|all`. An HR-only server does not list or execute
  `create_ticket`.
- **Per-session write cap** (`EM_MCP_MAX_WRITES`, default 20) on top of the service rules.
- **Results:** every call returns `structured_content` (JSON) plus a text copy for clients that
  only read text; failures return `is_error=true` with the service's error code, and internal
  exceptions are not leaked.
- **Resources:** `employee://me/profile`, `policy://catalog` (active, public/internal
  documents), and the template `policy://documents/{doc_id}` (full section text). Restricted,
  superseded and unknown documents answer "not found" (`INVALID_PARAMS`), so their existence
  is not revealed.
- **Prompts:** `request_leave` and `report_it_issue` (guided templates for MCP hosts).
- **Logging:** one JSON line per tool call on stderr (tool, ok/error code, latency).
  Stdout carries only the protocol.
- **Least privilege:** the server is started with an allow-listed environment (database URL,
  model settings, offline flags). LLM provider keys are never passed, and the server reads
  `Settings(_env_file=None)`, so it never loads `.env`.

**MCP client in the agents** (`src/enterprisemind/agents/mcp_client.py`)

- `MCPToolSession`: a synchronous wrapper around `mcp.Client` (anyio blocking portal) so the
  LangGraph agents can call it from normal code.
- **Contract check on connect:** the server's tool names and input schemas must equal the
  local registry, otherwise `MCPContractError`. A mismatched server version fails loudly
  instead of half-working.
- **Lazy connection:** the session opens on the first tool call that reaches the server.
  Smalltalk, declines, RAG answers and calls blocked by a guard never start a server process.
- **Guard split:**
  - Client side (`agent_guards`, need the conversation): the agent's own allow-list, blocking
    writes about other employees, ticket-id and leave-date grounding against the user's text,
    loop and step limits, one write per message.
  - Server side (`run_tool`, need nothing but the request): toolset allow-list, Pydantic
    validation, identity, service business rules, write cap.
- `AgentResult` / the API response gain `tool_backend` (`local` or `mcp`) and `mcp`
  (connected, connect_ms, calls, call_ms). If the server cannot start, `/agent/chat` returns
  **503 `tools_unavailable`**.

**Other changes**

- `retrieval/pipeline.py`: one `build_retriever()` used by both the API and the MCP server.
- `scripts/mcp_demo.py`: an MCP client CLI with no LLM (list tools/resources/prompts, read a
  resource, call a tool).
- `scripts/replay_agents_mcp.py`: replays the recorded Phase 6 model outputs through both
  backends and compares everything.

## 2. Files created or modified

| File | Change |
|---|---|
| `src/enterprisemind/mcp_server/{__init__,__main__,server}.py` | New: server, tools, resources, prompts, entry point |
| `src/enterprisemind/agents/mcp_client.py` | New: stdio parameters, env allow-list, `MCPToolSession`, contract check |
| `src/enterprisemind/agents/tools.py` | `TOOLSETS`, `agent_guards`, `run_tool`; `execute` routes to MCP when connected |
| `src/enterprisemind/agents/graph.py`, `service.py` | Remote tool callable in state; lazy MCP session; `tool_backend`, `mcp` stats |
| `src/enterprisemind/retrieval/pipeline.py` | New: shared retriever builder and snippets |
| `src/enterprisemind/config.py` | `agent_tool_backend` (`local` or `mcp`) |
| `backend/app/state.py`, `api/agents.py`, `schemas/agents.py` | MCP target, 503 `tools_unavailable`, response fields |
| `tests/test_mcp.py` | New: 9 tests |
| `scripts/mcp_demo.py`, `scripts/replay_agents_mcp.py` | New |
| `reports/mcp/replay_equivalence.{json,md}` | New: measured replay |
| `requirements.txt`, `pyproject.toml` | `mcp==2.3.0` |
| `.env.example`, `docker-compose.yml` | `EM_AGENT_TOOL_BACKEND` |
| docs (README, PLANNING, PROGRESS, DECISIONS D-036..D-041, INTERVIEW_PREP, RESULTS) | Updated |

## 3. Commands (Windows PowerShell)

```powershell
# One-time: install the new dependency into your venv
pip install -r requirements-dev.txt
pip install --no-deps -e .

# Database up and seeded (Phase 6 commands)
docker compose up -d db
alembic upgrade head
python scripts\seed_synthetic.py --reset

# Talk to the MCP server without any LLM (as Arjun Nair, EMP-010)
python scripts\mcp_demo.py --employee EMP-010
python scripts\mcp_demo.py --employee EMP-010 --call get_leave_balance
# JSON arguments: this form works in Windows PowerShell 5.1 (in PowerShell 7.3+ drop the backslashes)
python scripts\mcp_demo.py --employee EMP-011 --call get_ticket_status --args '{\"ticket_id\":\"INC-2003\"}'
python scripts\mcp_demo.py --employee EMP-010 --resource policy://documents/DOC-HR-002

# Make the agents use MCP instead of in-process tools
$env:EM_AGENT_TOOL_BACKEND = "mcp"
uvicorn app.main:app --app-dir backend --reload
# (or put EM_AGENT_TOOL_BACKEND=mcp in .env and `docker compose up -d --build`)

# Replay equivalence (no LLM needed; uses the recorded Phase 6 outputs)
python scripts\replay_agents_mcp.py

# Tests
pytest tests\test_mcp.py -q
pytest -q
```

**Using the server from an MCP host** (MCP Inspector, Claude Desktop, VS Code). Example
`claude_desktop_config.json` entry; the host spawns the server for one employee:

```json
{
  "mcpServers": {
    "enterprisemind": {
      "command": "C:\\path\\to\\enterprisemind-ai\\.venv\\Scripts\\python.exe",
      "args": ["-m", "enterprisemind.mcp_server"],
      "env": {
        "EM_MCP_EMPLOYEE_ID": "EMP-010",
        "EM_DATABASE_URL": "postgresql+psycopg://enterprisemind:change-me-locally@localhost:5432/enterprisemind",
        "EM_MCP_TOOLSET": "all"
      }
    }
  }
}
```

MCP Inspector: `npx @modelcontextprotocol/inspector python -m enterprisemind.mcp_server`
with the same environment variables set. (Neither host was run in the sandbox; the config is
given for your machine and was not verified here.)

## 4. Expected behaviour

- A client lists 10 tools whose schemas match the Pydantic models, none with an employee id.
- Tool calls act only for the employee the server was started for; service rules (balances,
  notice periods, overlaps, ticket ownership) apply exactly as in Phase 6.
- Restricted or superseded policy documents cannot be read as resources.
- With `EM_AGENT_TOOL_BACKEND=mcp`, agent answers are the same as with `local`; only latency
  changes (one server start per message that uses a tool).

## 5. Actual execution results

### Replay equivalence (all 42 agent tasks, dev + held-out)

The model outputs recorded in Phase 6 (v3, Qwen2.5-1.5B) were replayed with tools in process
and with tools on the MCP server (stdio subprocess), each on a fresh database copy.
Source: `reports/mcp/replay_equivalence.md`.

| Metric | Value |
|---|---|
| Tasks with identical tool results, actions, answer, status and database | **42 / 42** |
| Tool calls requested | 43 (39 reached the MCP server; 4 stopped by client-side guards/limits) |
| MCP sessions opened | 39 (lazy: none for runs whose calls were all blocked) |
| Server start + handshake (connect) | median **923 ms**, p95 1038 ms |
| Tool call over MCP | median **7.5 ms** (in process: 1.4 ms) |

`search_policies` was disabled on both sides in the replay, because the task databases are
SQLite copies without the document index. It was checked separately against PostgreSQL
(below). This is equivalence of the tool layer, not a new quality evaluation; it adds no new
model runs.

### Live checks

- `mcp_demo.py` against PostgreSQL (EMP-010): connected in 1160 ms; 10 tools, 2 resources +
  1 template, 2 prompts listed; profile, leave balance (annual 19 / casual 6 / sick 11) and
  tickets returned in about 8–10 ms each; `search_policies` "VPN error 809" returned the
  DOC-IT-002 VPN 809 passage; `policy://documents/DOC-HR-002` returned the full text.
- API on the host (uvicorn, hf_local Qwen2.5-1.5B, `EM_AGENT_TOOL_BACKEND=mcp`): "How many
  sick leave days do I have left?" → hr_agent, `tool_backend: mcp`, connect 941 ms, 1 MCP call
  (14.6 ms), answer "You have 11 sick leave days left this year.", 33.7 s total (almost all of
  it the CPU model).
- Docker: image rebuilt with `mcp` (exit 0), stack up with `EM_AGENT_TOOL_BACKEND=mcp`,
  `/ready` ok. Inside the container, `mcp_demo.py --employee EMP-011 --call get_ticket_status`
  connected in 1485 ms and returned INC-2003 `pending_user` in 6.8 ms. A smalltalk message
  returned `tool_backend: mcp` with 0 calls but paid a 1738 ms connect. **That measurement
  was before the lazy connection change**; after it, the tests show no session is opened when
  no call reaches the server. The lazy version was not re-checked in Docker.

### Tests

`pytest`: **182 passed, 8 skipped** (9 new). `ruff check .` and `ruff format --check .` clean.

## 6. Tests performed (`tests/test_mcp.py`)

1. Discovery: tools and input schemas equal the local registry; annotations correct; no
   `employee_id` in any schema; the `hr` toolset hides `create_ticket`.
2. Execution and permissions: reads run for the bound employee; a spoofed `employee_id`
   argument is rejected (`invalid_args`); another person's ticket is `not_found` with no
   details leaked; an unlisted tool (`run_sql`) is `unknown_tool`; bad dates are
   `invalid_args`; a policy rule (casual leave limit) is enforced.
3. Session write cap and refusal to start for an unknown employee or toolset.
4. Resources: only readable documents in the catalog; restricted/superseded/unknown → not found.
5. Prompts list and render.
6. Contract check rejects a server missing tools.
7. Agent through MCP gives the same actions as local; guards block before the server
   (0 MCP calls, session never opened).
8. Real stdio subprocess round trip (sick balance 11; search reported unavailable when disabled).
9. The server environment excludes LLM keys.

## 7. Known limitations

- **stdio only.** No HTTP transport or OAuth yet; that belongs with authentication in Phase 8.
- **Identity at spawn is not authentication.** Whoever starts the process chooses
  `EM_MCP_EMPLOYEE_ID`. Inside this app the API chooses it from the request header (still the
  Phase 6 demo header).
- **Grounding guards are client-side.** An external MCP host (e.g. Claude Desktop) bypasses
  the conversation-based guards. The service rules, identity binding, toolset allow-list and
  write cap still apply, but a host could, for example, open a ticket the user never asked
  for. Phase 8 approvals are the fix for writes.
- **About 0.9 s extra per message that uses a tool** (server start + model-free handshake).
  A long-lived server per user, or HTTP transport, would remove it.
- `search_policies` inside the server loads the embedding and reranker models on first use
  (slow first call, more memory per process).
- No Groq/OpenAI measurement, and no new quality evaluation: the replay proves equivalence of
  the tool layer only.
- MCP Inspector and Claude Desktop configs were not run in the sandbox.

## 8. Concepts learned

- MCP roles: **host** (the app with the LLM), **client** (one connection), **server** (exposes
  capabilities). Primitives: **tools** (model-controlled actions), **resources** (app-controlled
  read-only context), **prompts** (user-chosen templates).
- MCP vs function calling: function calling is how a model asks for a call; MCP is how any
  host discovers and invokes tools from any server, with schemas, annotations and errors in a
  standard protocol.
- Tool annotations are hints for hosts (e.g. confirm destructive actions); they are not
  enforcement. Enforcement stays in the server.
- Why identity is never a tool argument: anything in the arguments can be chosen by the model
  (or by injected text).
- Contract tests between client and server; least-privilege process environment.

## 9. Acceptance criteria status

| Criterion (PLANNING Phase 7) | Status |
|---|---|
| MCP server exposing typed, authorised enterprise tools (FR-10) | Met: 10 tools, Pydantic schemas, identity bound, toolsets, write cap |
| MCP client | Met: agents switchable to MCP, contract check, lazy connect |
| Tool discovery tests | Met (tests 1, 6) |
| Tool execution tests | Met (tests 2, 3, 7, 8) and 42/42 replay equivalence |
| "Authorised" in the full sense (real users, RBAC) | Partly: identity binding and allow-lists now; authentication is Phase 8 |

## 10. Next phase: Phase 8 (security and approvals)

Real authentication (JWT) replacing the demo header, RBAC, human approval for writes bound to
the exact parameters (LangGraph interrupt), idempotency keys, an audit log, prompt-injection
and unauthorized-access tests, and HTTP MCP transport with authentication if time allows.
