"""Runs the supervisor graph for one message and records the run (agent_runs table)."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.agents.approvals import ApprovalStore
from enterprisemind.agents.graph import ROUTES, Limits, build_graph
from enterprisemind.agents.mcp_client import MCPToolSession
from enterprisemind.agents.prompts import AGENT_PROMPT_VERSION
from enterprisemind.agents.tools import ToolContext
from enterprisemind.db.enterprise_models import AgentRun
from enterprisemind.db.session import session_scope
from enterprisemind.enterprise.errors import ServiceError
from enterprisemind.enterprise.hr import HRService
from enterprisemind.enterprise.it import ITService
from enterprisemind.intent.router import IntentRouter
from enterprisemind.llm.base import LLMClient
from enterprisemind.observability.tracing import annotate


@dataclass
class AgentResult:
    run_id: str
    route: str
    status: str  # answered | abstained | declined | completed | step_limit | parse_error | ...
    answer: str
    intent: dict | None
    notice: str | None
    actions: list[dict]
    steps: list[dict]
    flags: list[str]
    llm_calls: int
    tool_calls: int
    llm_tokens: dict
    total_ms: float
    citations: list[dict] = field(default_factory=list)
    prompt_version: str = AGENT_PROMPT_VERSION
    tool_backend: str = "local"
    mcp: dict | None = None
    pending_approvals: list[dict] = field(default_factory=list)


class _LazyMCP:
    def __init__(self, factory: Callable[[], MCPToolSession]) -> None:
        self.factory, self.session = factory, None

    def call(self, name: str, args: Any):
        if self.session is None:
            self.session = self.factory().__enter__()
        return self.session.call(name, args)

    @property
    def stats(self) -> dict:
        if self.session is None:
            return {"connect_ms": 0.0, "calls": 0, "call_ms": 0.0, "connected": False}
        return {**self.session.stats, "connected": True}

    def close(self) -> None:
        if self.session is not None:
            self.session.__exit__(None, None, None)


class AgentService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        llm_factory: Callable[[], LLMClient],
        rag_answer: Callable[[str, Any], dict] | None = None,
        search: Callable[[str, Any], list[dict]] | None = None,
        intent_router: IntentRouter | None = None,
        limits: Limits | None = None,
        today: date | None = None,
        mcp_target: Callable[[str], Any] | None = None,
        approvals: ApprovalStore | None = None,
    ) -> None:
        """``mcp_target(employee_id)`` returns where the MCP server is (stdio parameters, URL
        or an in-process server). When set, tools run on the MCP server (Phase 7).

        ``approvals``: when set, writes are proposed for the employee to confirm instead of
        executed (Phase 8). With MCP, the server makes that decision for itself; this store
        is then only used to link the proposals to the run."""
        self.mcp_target = mcp_target
        self.approvals = approvals
        self.sf = session_factory
        self._today = today
        self.hr = HRService(session_factory, today=today)
        self.it = ITService(session_factory)
        self.limits = limits or Limits()
        self.graph = build_graph(
            llm_factory=llm_factory,
            tool_context=lambda emp, said, others, remote, filters, approvals: ToolContext(
                emp,
                self.hr,
                self.it,
                (lambda q: search(q, filters)) if search is not None else None,
                said,
                others,
                remote,
                approvals,
            ),  # fmt: skip
            rag_answer=rag_answer,
            intent_router=intent_router,
            limits=self.limits,
        )

    @property
    def today(self) -> date:
        return self._today or date.today()

    def run(
        self,
        message: str,
        employee_id: str,
        history: list[dict] | None = None,
        route: str | None = None,
        filters: Any = None,
    ) -> AgentResult:
        """``filters``: the caller's document scope (``rbac.scoped_filters``). None keeps the
        retrievers' defaults (public and internal documents)."""
        if route is not None and route not in ROUTES:
            raise ValueError(f"route must be one of {ROUTES}")
        try:
            employee = self.hr.get_profile(employee_id)
        except ServiceError as exc:
            raise LookupError(exc.message) from exc
        t0 = time.perf_counter()
        session = None
        if self.mcp_target is not None:
            # Connected on the first tool call only: smalltalk, declines and RAG answers never
            # start an MCP server.
            session = _LazyMCP(lambda: MCPToolSession(self.mcp_target(employee_id)))
        try:
            state = self._invoke(message, history, employee, route, session, filters)
        finally:
            if session is not None:
                session.close()
        total = round((time.perf_counter() - t0) * 1000, 1)
        return self._record(employee_id, message, state, total, session)

    def _invoke(self, message, history, employee, route, session, filters=None) -> dict:
        return self.graph.invoke(
            {
                "message": message,
                "history": history or [],
                "employee": employee,
                "today": self.today,
                "route": route or "",
                "forced_route": route is not None,
                "others": self.hr.other_employees_mentioned(employee["employee_id"], message),
                "remote": session.call if session is not None else None,
                "filters": filters,
                "approvals": self.approvals if session is None else None,
            },
            config={"recursion_limit": self.limits.recursion_limit},
        )

    def _record(self, employee_id, message, state, total, session) -> AgentResult:
        rag = state.get("rag") or {}
        steps = state.get("steps", [])
        result = AgentResult(
            run_id="",
            route=state["route"],
            status=state.get("status", "completed"),
            answer=state.get("answer", ""),
            intent=state.get("intent"),
            notice=state.get("notice"),
            actions=state.get("actions", []),
            steps=steps,
            flags=state.get("flags", []),
            llm_calls=state.get("llm_calls", 0) + (1 if rag.get("llm") else 0),
            tool_calls=state.get("tool_calls", 0),
            llm_tokens=state.get("llm_tokens") or {},
            total_ms=total,
            citations=rag.get("citations", []),
            tool_backend="mcp" if session is not None else "local",
            mcp=session.stats if session is not None else None,
        )
        with session_scope(self.sf) as s:
            row = AgentRun(
                employee_id=employee_id,
                message=message[:4000],
                route=result.route,
                status=result.status,
                answer=result.answer,
                steps=steps,
                actions=result.actions,
                llm_calls=result.llm_calls,
                total_ms=total,
            )
            s.add(row)
            s.flush()
            result.run_id = row.id
        annotate(route=result.route, outcome=result.status, agent_run_id=result.run_id,
                 tool_backend=result.tool_backend, tool_calls=result.tool_calls)  # fmt: skip
        result.pending_approvals = [
            a["result"] for a in result.actions
            if a["result"].get("status") == "awaiting_confirmation"
        ]  # fmt: skip
        if self.approvals is not None:
            self.approvals.attach_run([p["approval_id"] for p in result.pending_approvals],
                                      result.run_id)  # fmt: skip
        return result
