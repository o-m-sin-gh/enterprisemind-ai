"""Runs the supervisor graph for one message and records the run (agent_runs table)."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.agents.graph import ROUTES, Limits, build_graph
from enterprisemind.agents.prompts import AGENT_PROMPT_VERSION
from enterprisemind.agents.tools import ToolContext
from enterprisemind.db.enterprise_models import AgentRun
from enterprisemind.db.session import session_scope
from enterprisemind.enterprise.errors import ServiceError
from enterprisemind.enterprise.hr import HRService
from enterprisemind.enterprise.it import ITService
from enterprisemind.intent.router import IntentRouter
from enterprisemind.llm.base import LLMClient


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


class AgentService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        llm_factory: Callable[[], LLMClient],
        rag_answer: Callable[[str], dict] | None = None,
        search: Callable[[str], list[dict]] | None = None,
        intent_router: IntentRouter | None = None,
        limits: Limits | None = None,
        today: date | None = None,
    ) -> None:
        self.sf = session_factory
        self._today = today
        self.hr = HRService(session_factory, today=today)
        self.it = ITService(session_factory)
        self.limits = limits or Limits()
        self.graph = build_graph(
            llm_factory=llm_factory,
            tool_context=lambda emp, said, others: ToolContext(
                emp, self.hr, self.it, search, said, others
            ),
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
    ) -> AgentResult:
        if route is not None and route not in ROUTES:
            raise ValueError(f"route must be one of {ROUTES}")
        try:
            employee = self.hr.get_profile(employee_id)
        except ServiceError as exc:
            raise LookupError(exc.message) from exc
        t0 = time.perf_counter()
        state = self.graph.invoke(
            {
                "message": message,
                "history": history or [],
                "employee": employee,
                "today": self.today,
                "route": route or "",
                "forced_route": route is not None,
                "others": self.hr.other_employees_mentioned(employee_id, message),
            },
            config={"recursion_limit": self.limits.recursion_limit},
        )
        total = round((time.perf_counter() - t0) * 1000, 1)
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
        return result
