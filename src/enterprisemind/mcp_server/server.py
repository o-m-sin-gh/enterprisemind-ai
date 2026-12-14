"""EnterpriseMind MCP server.

One server process acts for exactly one employee, fixed when the host starts it
(``EM_MCP_EMPLOYEE_ID``). Tools never take an employee id, so a model connected through any
MCP host can only read and change that employee's own records. The employee's role (Phase 8)
decides which documents search and resources can return, and writes become proposals the
employee confirms in the app. The start-up identity is not authentication: whoever starts
the process chooses it (an HTTP transport with OAuth would replace it).

Exposed:
* tools: the same allow-listed HR/IT tools the agents use, with JSON Schemas generated from
  the same Pydantic models, and MCP tool annotations (read-only / idempotent hints);
* resources: ``employee://me/profile``, ``policy://catalog`` and
  ``policy://documents/{doc_id}`` (current versions the employee's role may read);
* prompts: ``request_leave`` and ``report_it_issue``.

All protocol traffic is on stdout, so logs go to stderr only.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from collections.abc import Callable
from datetime import date
from typing import Any

import mcp_types as types
from mcp.server.lowlevel import Server
from mcp.shared.exceptions import MCPError
from mcp_types import INVALID_PARAMS
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from enterprisemind import __version__
from enterprisemind.agents.approvals import ApprovalStore
from enterprisemind.agents.tools import TOOLS, TOOLSETS, ToolContext, run_tool
from enterprisemind.db.models import Document, DocumentSection, IngestionStatus
from enterprisemind.db.security_models import UserAccount
from enterprisemind.db.session import session_scope
from enterprisemind.enterprise.errors import ServiceError
from enterprisemind.enterprise.hr import HRService
from enterprisemind.enterprise.it import ITService
from enterprisemind.security.audit import AuditLog
from enterprisemind.security.rbac import can_read_document, scoped_filters

log = logging.getLogger("enterprisemind.mcp")

DESTRUCTIVE = {"cancel_leave_request"}  # removes a pending/approved request
IDEMPOTENT = {"apply_leave", "create_ticket", "escalate_ticket", "cancel_leave_request"}

INSTRUCTIONS = (
    "Orbitra Solutions HR and IT self-service for one employee. Tools act only on that "
    "employee's records. Leave requests go to the manager for approval; access requests need "
    "approval. Policy documents are available as resources."
)

PROMPTS = {
    "request_leave": types.Prompt(
        name="request_leave",
        description="Ask the HR assistant to file a leave request.",
        arguments=[
            types.PromptArgument(name="leave_type", description="annual, casual or sick",
                                 required=True),
            types.PromptArgument(name="start_date", description="YYYY-MM-DD", required=True),
            types.PromptArgument(name="end_date", description="YYYY-MM-DD", required=True),
            types.PromptArgument(name="reason", description="optional", required=False),
        ],
    ),
    "report_it_issue": types.Prompt(
        name="report_it_issue",
        description="Describe an IT problem so the assistant can suggest a fix or raise a ticket.",
        arguments=[types.PromptArgument(name="description", required=True)],
    ),
}  # fmt: skip


def tool_definitions(toolset: str) -> list[types.Tool]:
    out = []
    for name in TOOLSETS[toolset]:
        t = TOOLS[name]
        out.append(
            types.Tool(
                name=name,
                description=t.description,
                input_schema=t.args.model_json_schema(),
                annotations=types.ToolAnnotations(
                    read_only_hint=not t.writes,
                    destructive_hint=name in DESTRUCTIVE,
                    idempotent_hint=(not t.writes) or name in IDEMPOTENT,
                    open_world_hint=False,
                ),
            )
        )
    return out


def _json(obj: Any) -> str:
    return json.dumps(obj, default=str, ensure_ascii=False)


def build_server(
    employee_id: str,
    session_factory: sessionmaker[Session],
    *,
    toolset: str = "all",
    search: Callable[[str, Any], list[dict]] | None = None,
    today: date | None = None,
    max_writes: int = 20,
    write_approval: bool = True,
) -> Server:
    """``write_approval`` (default on, Phase 8): write tools return a proposal that the
    employee must confirm in the EnterpriseMind app; nothing changes until then. This also
    covers external MCP hosts, which do not run the agent's conversation guards."""
    if toolset not in TOOLSETS:
        raise ValueError(f"toolset must be one of {sorted(TOOLSETS)}")
    hr, it = HRService(session_factory, today=today), ITService(session_factory)
    try:
        hr.get_profile(employee_id)
    except ServiceError as exc:  # refuse to start for an unknown identity
        raise ValueError(f"unknown employee {employee_id}") from exc
    with session_scope(session_factory) as s:
        acc = s.get(UserAccount, employee_id)
        role = acc.role if acc is not None and acc.is_active else None
    if role is None:  # no active account: no tools
        raise ValueError(f"no active account for {employee_id}")
    scope = scoped_filters(role)
    audit = AuditLog(session_factory)
    approvals = ApprovalStore(session_factory, audit, source="mcp") if write_approval else None
    ctx = ToolContext(employee_id, hr, it,
                      (lambda q: search(q, scope)) if search is not None else None,
                      approvals=approvals)  # fmt: skip
    state = {"writes": 0, "calls": 0}
    tools = tool_definitions(toolset)

    async def list_tools(_ctx, _params) -> types.ListToolsResult:
        return types.ListToolsResult(tools=tools)

    async def call_tool(_ctx, params: types.CallToolRequestParams) -> types.CallToolResult:
        name, args = params.name, dict(params.arguments or {})
        t0 = time.perf_counter()
        if TOOLS.get(name) and TOOLS[name].writes and state["writes"] >= max_writes:
            outcome_ok, payload = False, {"error": "write_limit",
                                          "message": "Session write limit reached."}  # fmt: skip
        else:
            o = run_tool(toolset, name, args, ctx)
            outcome_ok = o.ok
            payload = o.result if o.ok else {"error": o.error, "message": o.message}
            if o.ok and o.writes:
                state["writes"] += 1
        state["calls"] += 1
        log.info(_json({"event": "tool_call", "employee": employee_id, "tool": name,
                        "ok": outcome_ok, "error": None if outcome_ok else payload.get("error"),
                        "ms": round((time.perf_counter() - t0) * 1000, 1)}))  # fmt: skip
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=_json(payload))],
            structured_content=payload,
            is_error=not outcome_ok,
        )

    async def list_resources(_ctx, _params) -> types.ListResourcesResult:
        return types.ListResourcesResult(
            resources=[
                types.Resource(name="my_profile", uri="employee://me/profile",
                               description="Your employee profile", mime_type="application/json"),
                types.Resource(name="policy_catalog", uri="policy://catalog",
                               description="Current policy and IT documents you can read",
                               mime_type="application/json"),
            ]
        )  # fmt: skip

    async def list_templates(_ctx, _params) -> types.ListResourceTemplatesResult:
        return types.ListResourceTemplatesResult(
            resource_templates=[
                types.ResourceTemplate(name="policy_document",
                                       uri_template="policy://documents/{doc_id}",
                                       description="Full text of one document, e.g. DOC-HR-002",
                                       mime_type="text/markdown"),
            ]
        )  # fmt: skip

    def _readable_docs(s: Session, doc_id: str | None = None) -> list[Document]:
        q = select(Document).where(
            Document.lifecycle_status == "active",
            Document.status == IngestionStatus.COMPLETED.value,
        )
        if doc_id is not None:
            q = q.where(Document.external_id == doc_id)
        docs = s.scalars(q.order_by(Document.external_id)).all()
        return [d for d in docs if can_read_document(role, d.access_level, d.department)]

    async def read_resource(_ctx, params: types.ReadResourceRequestParams):
        uri = str(params.uri)
        if uri == "employee://me/profile":
            text, mime = _json(hr.get_profile(employee_id)), "application/json"
        elif uri == "policy://catalog":
            with session_scope(session_factory) as s:
                docs = _readable_docs(s)
                text = _json(
                    [
                        {
                            "doc_id": d.external_id,
                            "title": d.title,
                            "department": d.department,
                            "version": d.version,
                            "uri": f"policy://documents/{d.external_id}",
                        }
                        for d in docs
                    ]
                )
            mime = "application/json"
        elif uri.startswith("policy://documents/"):
            doc_id = uri.removeprefix("policy://documents/")
            with session_scope(session_factory) as s:
                found = _readable_docs(s, doc_id)
                doc = found[0] if found else None
                if doc is None:  # restricted, superseded and missing look the same
                    raise MCPError(INVALID_PARAMS, f"Document {doc_id} not found")
                secs = s.scalars(
                    select(DocumentSection)
                    .where(DocumentSection.document_id == doc.id)
                    .order_by(DocumentSection.ordinal)
                ).all()
                text = f"# {doc.title} (version {doc.version})\n\n" + "\n\n".join(
                    (f"## {x.heading_path}\n\n" if x.heading_path else "") + x.text for x in secs
                )
            mime = "text/markdown"
        else:
            raise MCPError(INVALID_PARAMS, f"Unknown resource {uri}")
        return types.ReadResourceResult(
            contents=[types.TextResourceContents(uri=uri, mime_type=mime, text=text)]
        )

    async def list_prompts(_ctx, _params) -> types.ListPromptsResult:
        return types.ListPromptsResult(prompts=list(PROMPTS.values()))

    async def get_prompt(_ctx, params: types.GetPromptRequestParams) -> types.GetPromptResult:
        a = dict(params.arguments or {})
        if params.name == "request_leave":
            text = (f"Please file {a.get('leave_type', '')} leave from {a.get('start_date', '')} "
                    f"to {a.get('end_date', '')}."
                    + (f" Reason: {a['reason']}." if a.get("reason") else ""))  # fmt: skip
        elif params.name == "report_it_issue":
            text = (f"I have an IT problem: {a.get('description', '')}. Suggest a documented "
                    "fix first; if there is none, raise a ticket.")  # fmt: skip
        else:
            raise MCPError(INVALID_PARAMS, f"Unknown prompt {params.name}")
        return types.GetPromptResult(
            description=PROMPTS[params.name].description,
            messages=[types.PromptMessage(role="user",
                                          content=types.TextContent(type="text", text=text))],
        )  # fmt: skip

    return Server(
        "enterprisemind",
        version=__version__,
        instructions=INSTRUCTIONS,
        on_list_tools=list_tools,
        on_call_tool=call_tool,
        on_list_resources=list_resources,
        on_list_resource_templates=list_templates,
        on_read_resource=read_resource,
        on_list_prompts=list_prompts,
        on_get_prompt=get_prompt,
    )


def main() -> None:  # pragma: no cover - exercised by the stdio test
    import os

    import anyio
    from mcp.server.stdio import stdio_server

    from enterprisemind.config import Settings
    from enterprisemind.db.session import make_engine, make_session_factory

    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(message)s")
    employee = os.environ.get("EM_MCP_EMPLOYEE_ID", "")
    if not employee:
        sys.exit("EM_MCP_EMPLOYEE_ID is required (the employee this server acts for)")
    settings = Settings(_env_file=None)  # environment only: never read .env (LLM keys)
    sf = make_session_factory(make_engine(settings.database_url))
    retriever = {}

    def search(query: str, filters) -> list[dict]:  # models load on the first search only
        from enterprisemind.retrieval.pipeline import build_retriever, snippets

        if "r" not in retriever:
            retriever["r"] = build_retriever(settings, sf)
        return snippets(retriever["r"], query, filters=filters)

    server = build_server(
        employee,
        sf,
        toolset=os.environ.get("EM_MCP_TOOLSET", "all"),
        search=None if os.environ.get("EM_MCP_NO_SEARCH") else search,
        today=settings.agent_today,
        max_writes=int(os.environ.get("EM_MCP_MAX_WRITES", "20")),
        write_approval=os.environ.get("EM_MCP_WRITE_APPROVAL", "true").lower() != "false",
    )

    async def run() -> None:
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())

    anyio.run(run)


if __name__ == "__main__":  # pragma: no cover
    main()
