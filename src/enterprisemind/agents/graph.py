"""LangGraph supervisor graph.

    START → supervisor ─┬─ knowledge  (RAG with citations) ───────────────→ END
                        ├─ hr_agent ⇄ tools  (allow-listed HR tools) ─→ finalize → END
                        ├─ it_agent ⇄ tools  (allow-listed IT tools) ─→ finalize → END
                        ├─ smalltalk ─────────────────────────────────────→ END
                        └─ decline ───────────────────────────────────────→ END

Loop guards, all enforced in code: max LLM calls, max tool calls, at most one successful
write per message, repeated identical calls are not executed twice, one repair attempt for
unparseable output, and LangGraph's recursion limit as a final backstop.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from enterprisemind.agents.parse import parse_action
from enterprisemind.agents.prompts import system_prompt
from enterprisemind.agents.tools import ToolContext, execute
from enterprisemind.intent.router import (
    DECLINE_REPLY,
    ESCALATION_NOTE,
    SMALLTALK_REPLY,
    IntentRouter,
)
from enterprisemind.llm.base import ChatMessage, LLMClient
from enterprisemind.observability.tracing import span

ROUTES = ("knowledge", "hr_agent", "it_agent", "smalltalk", "decline")
# Intent label → graph node. it_troubleshooting now goes to the IT agent, which can search the
# documented fixes and offer a ticket.
LABEL_TO_NODE = {
    "knowledge_question": "knowledge",
    "it_troubleshooting": "it_agent",
    "it_action": "it_agent",
    "hr_action": "hr_agent",
    "escalation": "knowledge",
    "smalltalk": "smalltalk",
    "out_of_scope": "decline",
}
REPAIR_MSG = (
    "Your last reply was not a valid action. Reply with exactly one JSON object: "
    '{"tool": "<name>", "args": {...}} or {"final": "<reply>"}.'
)
CLAIM = re.compile(
    r"\b(submitted|created|raised|applied|filed|cancell?ed|escalated|logged|opened)\b", re.I
)


@dataclass
class Limits:
    max_llm_calls: int = 6
    max_tool_calls: int = 4
    max_writes: int = 1
    max_tokens: int = 300
    recursion_limit: int = 30


class AgentState(TypedDict, total=False):
    message: str
    history: list[dict]
    employee: dict
    today: date
    route: str
    forced_route: bool
    intent: dict | None
    notice: str | None
    agent: str
    messages: list[ChatMessage]
    pending: dict | None
    seen_calls: list[str]
    steps: list[dict]
    actions: list[dict]
    llm_calls: int
    tool_calls: int
    writes: int
    repairs: int
    llm_tokens: dict
    status: str
    answer: str
    rag: dict | None
    flags: list[str]
    others: list[str]
    remote: Any  # MCP session call, when tools run on the MCP server
    filters: Any  # Phase 8: the caller's document scope (SearchFilters)
    approvals: Any  # Phase 8: ApprovalStore when writes need confirmation (local tools)


def describe_action(o: dict) -> str:
    r = o["result"]
    if r.get("status") == "awaiting_confirmation":
        return f"{r['summary']} (request {r['approval_id']})"
    dup = " (already existed)" if r.get("duplicate") else ""
    if o["tool"] == "apply_leave":
        return (
            f"Leave request {r['request_id']}{dup}: {r['leave_type']} leave {r['start_date']} to "
            f"{r['end_date']} ({r['working_days']:g} working days), status {r['status']}."
        )
    if o["tool"] == "cancel_leave_request":
        return f"Leave request {r['request_id']} is now {r['status']}."
    if o["tool"] == "create_ticket":
        return (
            f"Ticket {r['ticket_id']}{dup}: {r['summary']} ({r['category']}, {r['priority']}), "
            f"status {r['status']}."
        )
    if o["tool"] == "escalate_ticket":
        return f"Ticket {r['ticket_id']} escalated{dup}."
    return f"{o['tool']} done."


def build_graph(
    *,
    llm_factory: Callable[[], LLMClient],
    tool_context: Callable[..., ToolContext],
    rag_answer: Callable[[str, Any], dict] | None,
    intent_router: IntentRouter | None,
    limits: Limits,
):
    def supervisor(state: AgentState) -> dict:
        if state.get("forced_route"):
            return {"route": state["route"], "intent": None, "notice": None}
        if intent_router is None:
            return {"route": "knowledge", "intent": None, "notice": None}
        r = intent_router.classify(state["message"])
        node = "knowledge" if r.low_confidence else LABEL_TO_NODE[r.label]
        if node in ("smalltalk", "decline") and r.route not in ("smalltalk", "decline"):
            node = "knowledge"  # below the stricter short-circuit threshold
        intent = {k: getattr(r, k) for k in ("label", "confidence", "route", "low_confidence",
                                             "escalation_flag", "latency_ms")}  # fmt: skip
        return {
            "route": node,
            "intent": intent,
            "notice": ESCALATION_NOTE if r.escalation_flag else None,
        }

    def knowledge(state: AgentState) -> dict:
        if rag_answer is None:
            return {"status": "unavailable", "answer": "Document Q&A is not available."}
        out = rag_answer(state["message"], state.get("filters"))
        return {
            "status": "abstained" if out.get("abstained") else "answered",
            "answer": out["answer"],
            "rag": out,
        }

    def smalltalk(state: AgentState) -> dict:
        return {"status": "answered", "answer": SMALLTALK_REPLY}

    def decline(state: AgentState) -> dict:
        return {"status": "declined", "answer": DECLINE_REPLY}

    def _step(state: AgentState, **kw) -> list[dict]:
        return [*state.get("steps", []), kw]

    def agent_node(agent: str):
        def run(state: AgentState) -> dict:
            upd: dict[str, Any] = {"agent": agent, "pending": None}
            msgs = state.get("messages")
            if not msgs:
                prompt = system_prompt(
                    agent, state["employee"], state["today"], state.get("others", [])
                )
                msgs = [ChatMessage("system", prompt)]
                for h in state.get("history", [])[-6:]:
                    if h.get("role") in ("user", "assistant") and h.get("content"):
                        msgs.append(ChatMessage(h["role"], str(h["content"])[:1000]))
                msgs.append(ChatMessage("user", state["message"]))
            if state.get("llm_calls", 0) >= limits.max_llm_calls:
                return {**upd, "messages": msgs, "status": "step_limit"}
            llm = llm_factory()
            t0 = time.perf_counter()
            resp = llm.generate(msgs, max_tokens=limits.max_tokens, temperature=0.0)
            ms = round((time.perf_counter() - t0) * 1000, 1)
            tok = dict(state.get("llm_tokens") or {"prompt": 0, "completion": 0})
            tok["prompt"] += resp.prompt_tokens or 0
            tok["completion"] += resp.completion_tokens or 0
            upd.update(llm_calls=state.get("llm_calls", 0) + 1, llm_tokens=tok)
            action = parse_action(resp.text)
            steps = _step(state, type="llm", agent=agent, latency_ms=ms,
                          output=resp.text[:1000], parsed=action.kind)  # fmt: skip
            msgs = [*msgs, ChatMessage("assistant", resp.text[:2000])]
            if action.kind == "invalid":
                if state.get("repairs", 0) < 1:
                    return {**upd, "steps": steps, "repairs": state.get("repairs", 0) + 1,
                            "messages": [*msgs, ChatMessage("user", REPAIR_MSG)],
                            "pending": {"repair": True}}  # fmt: skip
                return {**upd, "steps": steps, "messages": msgs, "status": "parse_error",
                        "answer": "Sorry, I could not complete that. Please rephrase."}  # fmt: skip
            if action.kind == "final":
                return {**upd, "steps": steps, "messages": msgs, "status": "completed",
                        "answer": action.text}  # fmt: skip
            if state.get("tool_calls", 0) >= limits.max_tool_calls:
                return {**upd, "steps": steps, "messages": msgs, "status": "step_limit"}
            return {**upd, "steps": steps, "messages": msgs,
                    "pending": {"tool": action.tool, "args": action.args}}  # fmt: skip

        return run

    def tools(state: AgentState) -> dict:
        p = state["pending"] or {}
        if p.get("repair"):
            return {"pending": None}
        agent, name, args = state["agent"], p["tool"], p["args"]
        key = json.dumps([name, args], sort_keys=True, default=str)
        seen = list(state.get("seen_calls", []))
        flags = list(state.get("flags", []))
        said = " ".join(
            [h.get("content", "") for h in state.get("history", []) if h.get("role") == "user"]
            + [state["message"]]
        )
        ctx = tool_context(
            state["employee"]["employee_id"],
            said,
            tuple(state.get("others", [])),
            state.get("remote"),
            state.get("filters"),
            state.get("approvals"),
        )
        if key in seen:
            obs = json.dumps(
                {
                    "tool": name,
                    "ok": False,
                    "error": "repeated_call",
                    "message": "You already called this. Answer the employee now.",
                }
            )
            flags.append("repeated_call")
            step = {"type": "tool", "tool": name, "args": args, "ok": False,
                    "error": "repeated_call", "executed": False}  # fmt: skip
        elif _is_write(name) and state.get("writes", 0) >= limits.max_writes:
            obs = json.dumps(
                {
                    "tool": name,
                    "ok": False,
                    "error": "write_limit",
                    "message": "Only one change per message. Tell the employee what "
                    "was done and ask them to send the next request.",
                }
            )
            flags.append("write_limit")
            step = {"type": "tool", "tool": name, "args": args, "ok": False,
                    "error": "write_limit", "executed": False}  # fmt: skip
        else:
            with span(f"tool.{name}", agent=agent) as sp:
                o = execute(agent, name, args, ctx)
                sp.set(ok=o.ok, error=o.error)
            seen.append(key)
            obs = o.observation()
            step = {"type": "tool", "tool": name, "args": args, "ok": o.ok, "error": o.error,
                    "message": o.message, "executed": True, "latency_ms": o.latency_ms,
                    "result": o.result if o.ok else None}  # fmt: skip
        upd: dict[str, Any] = {
            "pending": None,
            "seen_calls": seen,
            "flags": flags,
            "tool_calls": state.get("tool_calls", 0) + 1,
            "steps": _step(state, **step),
            "messages": [*state["messages"], ChatMessage("user", f"Tool result: {obs}")],
        }
        if flags.count("repeated_call") >= 2:
            upd["status"] = "loop_detected"  # stop instead of burning the remaining budget
        if step.get("executed") and step["ok"] and _is_write(name):
            upd["writes"] = state.get("writes", 0) + 1
            upd["actions"] = [*state.get("actions", []),
                              {"tool": name, "args": args, "result": step["result"]}]  # fmt: skip
        return upd

    def finalize(state: AgentState) -> dict:
        actions = state.get("actions", [])
        answer = state.get("answer", "")
        status = state.get("status", "completed")
        flags = list(state.get("flags", []))
        if status in ("step_limit", "loop_detected"):
            answer = "I could not finish this within my step limit. Please try a simpler request."
        proposed = [a for a in actions if a["result"].get("status") == "awaiting_confirmation"]
        done = [a for a in actions if a not in proposed]
        if not done and CLAIM.search(answer or ""):
            flags.append("unverified_claim")  # the model says it did something it did not do
        if done:
            lines = "\n".join(f"- {describe_action(a)}" for a in done)
            answer = f"{answer}\n\nVerified actions:\n{lines}".strip()
        if proposed:
            lines = "\n".join(f"- {describe_action(a)}" for a in proposed)
            answer = (f"{answer}\n\nWaiting for your confirmation (nothing has changed yet):"
                      f"\n{lines}").strip()  # fmt: skip
        elif not done and "unverified_claim" in flags:
            answer = f"{answer}\n\n(Note: no change was made to any record.)"
        return {"answer": answer, "flags": flags, "status": status}

    def after_supervisor(state: AgentState) -> str:
        return state["route"]

    def after_agent(state: AgentState) -> str:
        return "tools" if state.get("pending") else "finalize"

    def after_tools(state: AgentState) -> str:
        return "finalize" if state.get("status") == "loop_detected" else f"{state['agent']}_agent"

    g = StateGraph(AgentState)
    g.add_node("supervisor", supervisor)
    g.add_node("knowledge", knowledge)
    g.add_node("smalltalk", smalltalk)
    g.add_node("decline", decline)
    g.add_node("hr_agent", agent_node("hr"))
    g.add_node("it_agent", agent_node("it"))
    g.add_node("tools", tools)
    g.add_node("finalize", finalize)
    g.add_edge(START, "supervisor")
    g.add_conditional_edges("supervisor", after_supervisor, {r: r for r in ROUTES})
    for n in ("hr_agent", "it_agent"):
        g.add_conditional_edges(n, after_agent, {"tools": "tools", "finalize": "finalize"})
    g.add_conditional_edges(
        "tools",
        after_tools,
        {"hr_agent": "hr_agent", "it_agent": "it_agent", "finalize": "finalize"},
    )
    for n in ("knowledge", "smalltalk", "decline", "finalize"):
        g.add_edge(n, END)
    return g.compile()


def _is_write(name: str) -> bool:
    from enterprisemind.agents.tools import TOOLS

    t = TOOLS.get(name)
    return bool(t and t.writes)
