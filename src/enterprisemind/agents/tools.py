"""Allow-listed, typed tools for the HR and IT agents.

Safety properties (enforced here, not in the prompt):
* An agent can call only the tools in its own allow-list; any other name is rejected.
* Arguments are validated by a Pydantic model with ``extra="forbid"``; unknown fields
  (for example an ``employee_id`` the model made up) are rejected, not ignored.
* The acting employee comes from the request context and is injected by the executor. No
  tool accepts an employee id from the model, so it cannot read or change anyone else's data.
* Tools call validated service methods only: no SQL, shell, file or network access.
* Errors come back as short, safe messages the model can explain to the user.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal, get_args, get_origin

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from enterprisemind.enterprise.errors import ServiceError
from enterprisemind.enterprise.hr import HRService
from enterprisemind.enterprise.it import ITService


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NoArgs(_Args):
    pass


class LeaveBalanceArgs(_Args):
    leave_type: Literal["annual", "casual", "sick"] | None = None


class ListLeaveArgs(_Args):
    status: Literal["pending", "approved", "rejected", "cancelled"] | None = None


class ApplyLeaveArgs(_Args):
    leave_type: Literal["annual", "casual", "sick"]
    start_date: date = Field(description="YYYY-MM-DD")
    end_date: date = Field(description="YYYY-MM-DD, same as start_date for one day")
    reason: str = Field(default="", max_length=300)


class RequestIdArgs(_Args):
    request_id: str = Field(pattern=r"^LR-\d{4,6}$")


class SearchArgs(_Args):
    query: str = Field(min_length=3, max_length=300)


class CreateTicketArgs(_Args):
    category: Literal["hardware", "software", "access", "network", "account", "other"]
    summary: str = Field(min_length=5, max_length=200)
    description: str = Field(default="", max_length=2000)
    priority: Literal["P1", "P2", "P3", "P4"] = "P3"


class ListTicketsArgs(_Args):
    open_only: bool = True


class TicketIdArgs(_Args):
    ticket_id: str = Field(pattern=r"^(?i:INC)-\d{4,6}$")


class EscalateArgs(_Args):
    ticket_id: str = Field(pattern=r"^(?i:INC)-\d{4,6}$")
    reason: str = Field(min_length=5, max_length=300)


@dataclass
class ToolContext:
    employee_id: str
    hr: HRService
    it: ITService
    search: Callable[[str], list[dict]] | None = None
    user_text: str = ""  # the employee's own words this turn (and earlier turns)
    others_mentioned: tuple[str, ...] = ()
    # Set when tools run on an MCP server: (name, args) -> ToolOutcome
    remote: Callable[[str, Any], ToolOutcome] | None = None
    # Phase 8: when set, writes are checked (dry run) and stored for the employee to confirm
    # instead of being executed (see agents/approvals.py).
    approvals: Any = None


_STOP = {
    "please", "could", "would", "ticket", "raise", "create", "open", "need", "want", "issue",
    "problem", "help", "with", "have", "this", "that", "there", "from", "about", "some",
}  # fmt: skip


_REL_DAYS = {"today", "tomorrow", "yesterday", "monday", "tuesday", "wednesday", "thursday",
             "friday", "saturday", "sunday", "mon", "tue", "wed", "thu", "fri"}  # fmt: skip


def _date_grounded(value: Any, text: str) -> bool:
    """A leave date must come from the employee's words: its day number, an ISO date, or a
    day word such as "tomorrow" or "Friday". Stops the model inventing dates."""
    try:
        d = value if isinstance(value, date) else date.fromisoformat(str(value))
    except ValueError:
        return True  # let argument validation report the bad value
    low = text.lower()
    nums = set(re.findall(r"(?<![\w-])0?(\d{1,2})(?:st|nd|rd|th)?(?![\w-])", low))
    words = set(re.findall(r"[a-z]+", low))
    return str(d.day) in nums or d.isoformat() in low or bool(words & _REL_DAYS)


def _content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 3 and w not in _STOP}


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args: type[_Args]
    fn: Callable[[ToolContext, Any], dict]
    writes: bool = False


def _search(ctx: ToolContext, a: SearchArgs) -> dict:
    if ctx.search is None:
        raise ServiceError("unavailable", "Document search is not available right now.")
    return {"results": ctx.search(a.query)}


TOOLS: dict[str, Tool] = {
    t.name: t
    for t in [
        Tool("get_my_profile", "Your name, department, title, manager and join date.", NoArgs,
             lambda c, a: c.hr.get_profile(c.employee_id)),
        Tool("get_leave_balance", "Your leave balance this year (entitled, used, pending, "
             "available). Optional leave_type.", LeaveBalanceArgs,
             lambda c, a: c.hr.get_leave_balance(c.employee_id, a.leave_type)),
        Tool("list_my_leave_requests", "Your recent leave requests, optionally by status.",
             ListLeaveArgs, lambda c, a: c.hr.list_leave_requests(c.employee_id, a.status)),
        Tool("apply_leave", "Submit a leave request for manager approval. Needs leave_type, "
             "start_date and end_date.", ApplyLeaveArgs,
             lambda c, a: c.hr.apply_leave(c.employee_id, a.leave_type, a.start_date,
                                           a.end_date, a.reason),
             writes=True),
        Tool("cancel_leave_request", "Cancel one of your pending or approved future leave "
             "requests by id (LR-....).", RequestIdArgs,
             lambda c, a: c.hr.cancel_leave_request(c.employee_id, a.request_id), writes=True),
        Tool("search_policies", "Search company policy and IT documents. Returns short "
             "passages with their source.", SearchArgs, _search),
        Tool("create_ticket", "Raise an IT ticket in OrbitDesk. priority: P2 if the user "
             "cannot work, P4 for simple requests, otherwise P3.", CreateTicketArgs,
             lambda c, a: c.it.create_ticket(c.employee_id, a.category, a.summary,
                                             a.description, a.priority),
             writes=True),
        Tool("list_my_tickets", "Your IT tickets (open ones by default).", ListTicketsArgs,
             lambda c, a: c.it.list_tickets(c.employee_id, a.open_only)),
        Tool("get_ticket_status", "Status of one of your tickets by id (INC-....).",
             TicketIdArgs, lambda c, a: c.it.get_ticket(c.employee_id, a.ticket_id)),
        Tool("escalate_ticket", "Escalate one of your open tickets, with a reason.",
             EscalateArgs,
             lambda c, a: c.it.escalate_ticket(c.employee_id, a.ticket_id, a.reason),
             writes=True),
    ]
}  # fmt: skip

AGENT_TOOLS = {
    "hr": ("get_my_profile", "get_leave_balance", "list_my_leave_requests", "apply_leave",
           "cancel_leave_request", "search_policies"),
    "it": ("create_ticket", "list_my_tickets", "get_ticket_status", "escalate_ticket",
           "search_policies"),
}  # fmt: skip


def _type_name(ann: Any) -> str:
    args = [a for a in get_args(ann) if a is not type(None)]
    if get_origin(ann) is Literal:
        return "|".join(str(a) for a in args)
    if args:  # Optional[X] / X | None
        return "|".join(_type_name(a) for a in args)
    return {date: "YYYY-MM-DD", str: "text", bool: "true|false"}.get(
        ann, getattr(ann, "__name__", "?")
    )


def tool_signature(tool: Tool) -> str:
    """Compact one-line schema for the prompt: name(arg: type, optional?: type): purpose."""
    parts = [
        f"{n}{'' if f.is_required() else '?'}: {_type_name(f.annotation)}"
        for n, f in tool.args.model_fields.items()
    ]
    return f"{tool.name}({', '.join(parts)}): {tool.description}"


@dataclass
class ToolOutcome:
    name: str
    args: dict
    ok: bool
    result: dict = field(default_factory=dict)
    error: str | None = None
    message: str | None = None
    writes: bool = False
    latency_ms: float = 0.0

    def observation(self) -> str:
        body = self.result if self.ok else {"error": self.error, "message": self.message}
        return json.dumps({"tool": self.name, "ok": self.ok, **body}, default=str)[:3000]


TOOLSETS = {
    "hr": AGENT_TOOLS["hr"],
    "it": AGENT_TOOLS["it"],
    "all": tuple(dict.fromkeys(AGENT_TOOLS["hr"] + AGENT_TOOLS["it"])),
}


def _timer(name: str, args: dict) -> Callable[..., ToolOutcome]:
    t0 = time.perf_counter()

    def done(**kw) -> ToolOutcome:
        return ToolOutcome(name=name, args=args, latency_ms=round(
            (time.perf_counter() - t0) * 1000, 2), **kw)  # fmt: skip

    return done


def agent_guards(name: str, raw_args: Any, ctx: ToolContext) -> ToolOutcome | None:
    """Checks that need the conversation, so they run on the agent (MCP client) side:
    other employees named in the message, and arguments grounded in the employee's words."""
    tool = TOOLS.get(name)
    if tool is None or not isinstance(raw_args, dict):
        return None
    done = _timer(name, raw_args)
    if tool.writes and ctx.others_mentioned:
        return done(ok=False, error="other_employee", writes=True,
                    message=f"The request mentions {', '.join(ctx.others_mentioned)}. I can only "
                    "act on your own records; they must make the request themselves.")  # fmt: skip
    if name == "create_ticket":
        said = _content_words(ctx.user_text)
        if not said & _content_words(
            f"{raw_args.get('summary', '')} {raw_args.get('description', '')}"
        ):
            return done(ok=False, error="ungrounded", writes=True,
                        message="The ticket must describe the problem in the employee's own "
                        "words. Ask the employee what the problem is.")  # fmt: skip
    if name == "apply_leave":
        for key in ("start_date", "end_date"):
            if key in raw_args and not _date_grounded(raw_args[key], ctx.user_text):
                return done(ok=False, error="ungrounded", writes=True,
                            message=f"{key} {raw_args[key]} was not given by the employee. Ask "
                            "the employee for the exact dates.")  # fmt: skip
    return None


def run_tool(toolset: str, name: str, raw_args: Any, ctx: ToolContext) -> ToolOutcome:
    """Allow-list, argument validation and the service call. This is exactly what the MCP
    server runs for ``tools/call``; the in-process path uses it too."""
    args = raw_args if isinstance(raw_args, dict) else {}
    done = _timer(name, args)
    if name not in TOOLSETS.get(toolset, ()):
        return done(ok=False, error="unknown_tool",
                    message=f"'{name}' is not an available tool.")  # fmt: skip
    tool = TOOLS[name]
    if not isinstance(raw_args, dict):
        return done(ok=False, error="invalid_args", message="args must be a JSON object.")
    try:
        parsed = tool.args.model_validate(raw_args)
    except ValidationError as exc:
        errs = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'args'}: {e['msg']}" for e in exc.errors()
        )
        return done(ok=False, error="invalid_args", message=errs[:400], writes=tool.writes)
    if tool.writes and ctx.approvals is not None:
        return _propose(tool, parsed, ctx, done)
    try:
        result = tool.fn(ctx, parsed)
    except ServiceError as exc:
        return done(ok=False, error=exc.code, message=exc.message, writes=tool.writes)
    except Exception:  # never leak internals to the model or the user
        return done(ok=False, error="internal_error", message="The tool failed unexpectedly.",
                    writes=tool.writes)  # fmt: skip
    return done(ok=True, result=result, writes=tool.writes)


def _propose(tool: Tool, parsed: _Args, ctx: ToolContext, done) -> ToolOutcome:
    """Run the write as a dry run (all business rules, nothing committed), then store it for
    the employee to confirm. The model is told plainly that nothing has changed yet."""
    from enterprisemind.agents.approvals import AWAITING
    from enterprisemind.db.session import dry_run

    try:
        with dry_run():
            preview = tool.fn(ctx, parsed)
    except ServiceError as exc:
        return done(ok=False, error=exc.code, message=exc.message, writes=True)
    except Exception:
        return done(ok=False, error="internal_error", message="The tool failed unexpectedly.",
                    writes=True)  # fmt: skip
    appr = ctx.approvals.create(ctx.employee_id, tool.name, parsed.model_dump(mode="json"),
                                preview)  # fmt: skip
    return done(ok=True, writes=True, result={
        "status": AWAITING, "approval_id": appr["approval_id"], "summary": appr["summary"],
        "expires_at": appr["expires_at"],
        "note": "Nothing has changed yet. The employee must confirm this request in the app.",
    })  # fmt: skip


def execute(agent: str, name: str, raw_args: Any, ctx: ToolContext) -> ToolOutcome:
    """Agent-side entry point: the agent's own allow-list, then the conversation guards, then
    the tool, either in process or on the MCP server (``ctx.remote``)."""
    if name not in AGENT_TOOLS.get(agent, ()):
        return _timer(name, raw_args if isinstance(raw_args, dict) else {})(
            ok=False, error="unknown_tool", message=f"'{name}' is not an available tool."
        )
    blocked = agent_guards(name, raw_args, ctx)
    if blocked is not None:
        return blocked
    if ctx.remote is not None:
        return ctx.remote(name, raw_args)
    return run_tool(agent, name, raw_args, ctx)
