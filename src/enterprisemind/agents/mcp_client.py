"""Run the agents' tools on the EnterpriseMind MCP server instead of in process.

One MCP session per agent run. With the stdio transport the host (this API) starts a server
process bound to the acting employee; the process gets only an allow-listed environment
(database URL and model settings, never LLM keys).

At connect time the client checks the server's advertised tools against the agent's
allow-list and schemas (a contract check), so a changed or missing tool fails loudly instead
of being called with the wrong arguments.
"""

from __future__ import annotations

import json
import os
import sys
import time
from typing import Any

from anyio.from_thread import start_blocking_portal
from mcp import Client
from mcp.client.stdio import StdioServerParameters

from enterprisemind.agents.tools import AGENT_TOOLS, TOOLS, ToolOutcome

# Environment the stdio server may inherit (plus the safe defaults of the MCP SDK).
PASS_ENV = (
    "EM_DATABASE_URL", "EM_AGENT_TODAY", "EM_EMBEDDING_MODEL", "EM_EMBEDDING_DEVICE",
    "EM_RERANKER_MODEL", "EM_RETRIEVAL_PIPELINE", "EM_KEYWORD_METHOD", "EM_PROJECT_ROOT",
    "HF_HOME", "HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "EM_MCP_NO_SEARCH",
    "EM_MCP_WRITE_APPROVAL",
)  # fmt: skip


class MCPContractError(RuntimeError):
    pass


class MCPConnectError(RuntimeError):
    """The MCP server could not be started or reached (its own log is on stderr)."""


def stdio_params(employee_id: str, *, toolset: str = "all", extra_env: dict | None = None,
                 database_url: str | None = None) -> StdioServerParameters:  # fmt: skip
    env = {k: os.environ[k] for k in PASS_ENV if k in os.environ}
    if database_url:
        env["EM_DATABASE_URL"] = database_url
    env.update(EM_MCP_EMPLOYEE_ID=employee_id, EM_MCP_TOOLSET=toolset, **(extra_env or {}))
    return StdioServerParameters(
        command=sys.executable, args=["-m", "enterprisemind.mcp_server"], env=env
    )


class MCPToolSession:
    """Synchronous wrapper (the LangGraph graph runs synchronously) around an async MCP
    client, kept open for the length of one agent run."""

    def __init__(self, target: Any, agent_tools: tuple[str, ...] | None = None) -> None:
        self.target = target  # StdioServerParameters, a URL, or an in-process Server (tests)
        self.agent_tools = agent_tools
        self.stats = {"connect_ms": 0.0, "calls": 0, "call_ms": 0.0}

    def __enter__(self) -> MCPToolSession:
        t0 = time.perf_counter()
        self._portal_cm = start_blocking_portal()
        self.portal = self._portal_cm.__enter__()
        try:
            self._client_cm = self.portal.wrap_async_context_manager(
                Client(self.target, read_timeout_seconds=60)
            )
            self.client = self._client_cm.__enter__()
            self.tools = {t.name: t for t in self.portal.call(self._list_tools)}
        except Exception as exc:
            self.__exit__(None, None, None)
            raise MCPConnectError("Could not connect to the MCP tool server.") from exc
        try:
            self._check_contract()
        except BaseException:
            self.__exit__(None, None, None)  # close cleanly, then raise the original error
            raise
        self.stats["connect_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        return self

    def __exit__(self, *exc) -> None:
        # The session is closed without the caller's exception: errors inside the run are the
        # caller's to handle and must not be rewrapped by the MCP task group.
        cm = getattr(self, "_client_cm", None)
        try:
            if cm is not None:
                self._client_cm = None
                cm.__exit__(None, None, None)
        finally:
            self._portal_cm.__exit__(None, None, None)

    async def _list_tools(self):
        return (await self.client.list_tools()).tools

    def _check_contract(self) -> None:
        need = self.agent_tools or tuple(dict.fromkeys(AGENT_TOOLS["hr"] + AGENT_TOOLS["it"]))
        for name in need:
            t = self.tools.get(name)
            if t is None:
                raise MCPContractError(f"MCP server does not offer tool {name!r}")
            if t.input_schema != TOOLS[name].args.model_json_schema():
                raise MCPContractError(f"MCP tool {name!r} has a different input schema")

    def call(self, name: str, args: Any) -> ToolOutcome:
        t0 = time.perf_counter()
        args = args if isinstance(args, dict) else {}
        r = self.portal.call(self.client.call_tool, name, args)
        ms = round((time.perf_counter() - t0) * 1000, 2)
        self.stats["calls"] += 1
        self.stats["call_ms"] += ms
        payload = r.structured_content
        if payload is None:  # fall back to the text block
            try:
                payload = json.loads(r.content[0].text) if r.content else {}
            except (ValueError, AttributeError):
                payload = {"error": "bad_response", "message": "Unreadable tool result."}
        writes = bool(TOOLS.get(name) and TOOLS[name].writes)
        if r.is_error:
            err = payload.get("error", "tool_error")
            return ToolOutcome(
                name,
                args,
                False,
                error=err,
                message=payload.get("message"),
                writes=writes,
                latency_ms=ms,
            )
        return ToolOutcome(name, args, True, result=payload, writes=writes, latency_ms=ms)
