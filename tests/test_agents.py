"""Phase 6: HR/IT services, seed data, tools, the supervisor graph and the agent API."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from enterprisemind.agents.graph import Limits
from enterprisemind.agents.parse import parse_action
from enterprisemind.agents.service import AgentService
from enterprisemind.agents.tools import ToolContext, execute
from enterprisemind.db.enterprise_models import AgentRun, ITTicket, LeaveRequest
from enterprisemind.enterprise.errors import ServiceError
from enterprisemind.enterprise.hr import HRService
from enterprisemind.enterprise.it import ITService
from enterprisemind.enterprise.seed import seed, validate
from enterprisemind.enterprise.workdays import working_days
from enterprisemind.ingestion.pipeline import IngestionService
from enterprisemind.intent.router import IntentResult
from enterprisemind.llm.base import LLMResponse

TODAY = date(2026, 6, 15)  # a Monday


@pytest.fixture
def seeded(session_factory):
    seed(session_factory, today=TODAY)
    return session_factory


@pytest.fixture
def hr(seeded):
    return HRService(seeded, today=TODAY)


@pytest.fixture
def it(seeded):
    return ITService(seeded)


class Scripted:
    provider, model = "fake", "scripted"

    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.calls = []

    def generate(self, messages, *, max_tokens, temperature):
        self.calls.append(messages)
        return LLMResponse(self.outputs.pop(0), "fake", "scripted", 100, 10, 1.0)


def _svc(sf, outputs, **kw):
    llm = Scripted(outputs)
    return AgentService(sf, llm_factory=lambda: llm, today=TODAY, **kw), llm


APPLY = (
    '{"tool": "apply_leave", "args": {"leave_type": "annual", "start_date": "2026-06-29", '
    '"end_date": "2026-07-01", "reason": "family trip"}}'
)


# ------------------------------------------------------------------ seed + calendar


def test_seed_is_consistent_and_deterministic(seeded, session_factory, tmp_path):
    from enterprisemind.db.session import session_scope

    with session_scope(seeded) as s:
        assert validate(s) == []
        n = s.scalar(select(func.count()).select_from(LeaveRequest))
    assert seed(seeded, today=TODAY) == {"skipped": True}  # idempotent
    assert n == 92
    assert working_days(date(2026, 8, 14), date(2026, 8, 17)) == 2  # Sat 15 Aug holiday/weekend
    assert working_days(date(2026, 10, 2), date(2026, 10, 2)) == 0  # Gandhi Jayanti


# ------------------------------------------------------------------ HR rules


def test_apply_leave_creates_pending_request_and_is_idempotent(hr):
    before = hr.get_leave_balance("EMP-010", "annual")["balances"][0]
    r = hr.apply_leave("EMP-010", "annual", date(2026, 6, 29), date(2026, 7, 1), "trip")
    assert r["status"] == "pending" and r["working_days"] == 3
    assert "Vikram Mehta" in r["notes"][0]
    after = hr.get_leave_balance("EMP-010", "annual")["balances"][0]
    assert after["pending_approval"] == before["pending_approval"] + 3
    again = hr.apply_leave("EMP-010", "annual", date(2026, 6, 29), date(2026, 7, 1))
    assert again["duplicate"] and again["request_id"] == r["request_id"]
    cancelled = hr.cancel_leave_request("EMP-010", r["request_id"])
    assert cancelled["status"] == "cancelled"
    assert hr.get_leave_balance("EMP-010", "annual")["balances"][0] == before


@pytest.mark.parametrize(
    ("emp", "ltype", "start", "end", "code"),
    [
        ("EMP-010", "casual", date(2026, 6, 22), date(2026, 6, 26), "casual_limit"),
        ("EMP-011", "annual", date(2026, 7, 6), date(2026, 7, 10), "insufficient_balance"),
        ("EMP-012", "annual", date(2026, 7, 6), date(2026, 7, 7), "probation"),
        ("EMP-013", "casual", date(2026, 6, 17), date(2026, 6, 17), "not_eligible"),
        ("EMP-010", "annual", date(2026, 6, 17), date(2026, 6, 23), "notice_period"),
        ("EMP-010", "annual", date(2026, 6, 20), date(2026, 6, 21), "no_working_days"),
        ("EMP-010", "annual", date(2026, 6, 10), date(2026, 6, 10), "past_date"),
        ("EMP-010", "sick", date(2026, 6, 1), date(2026, 6, 1), "too_late"),
        ("EMP-010", "annual", date(2026, 7, 21), date(2026, 7, 21), "overlap"),
        ("EMP-010", "maternity", date(2026, 7, 1), date(2026, 7, 1), "unsupported_leave_type"),
        ("EMP-010", "annual", date(2026, 7, 2), date(2026, 7, 1), "invalid_dates"),
        ("EMP-999", "annual", date(2026, 7, 1), date(2026, 7, 1), "unknown_employee"),
    ],
)
def test_apply_leave_enforces_policy(hr, emp, ltype, start, end, code):
    with pytest.raises(ServiceError) as exc:
        hr.apply_leave(emp, ltype, start, end)
    assert exc.value.code == code


def test_sick_leave_can_be_retrospective_within_two_working_days(hr):
    r = hr.apply_leave("EMP-010", "sick", date(2026, 6, 11), date(2026, 6, 12), "fever")
    assert r["status"] == "pending" and r["working_days"] == 2


def test_cannot_cancel_someone_elses_request(hr):
    other = hr.list_leave_requests("EMP-011")["requests"][0]["request_id"]
    with pytest.raises(ServiceError) as exc:
        hr.cancel_leave_request("EMP-010", other)
    assert exc.value.code == "not_found"


# ------------------------------------------------------------------ IT rules


def test_ticket_rules(it):
    t = it.create_ticket("EMP-010", "access", "Need admin rights on my laptop", priority="P1")
    assert t["status"] == "pending_approval" and t["requires_approval"] and t["priority"] == "P2"
    assert it.create_ticket("EMP-010", "access", "need admin rights on my laptop")["duplicate"]
    with pytest.raises(ServiceError) as exc:
        it.get_ticket("EMP-010", "INC-2003")  # belongs to EMP-011
    assert exc.value.code == "not_found"
    assert it.get_ticket("EMP-010", "inc-2001")["status"] == "in_progress"
    assert it.escalate_ticket("EMP-010", "INC-2001", "no fix after 3 days")["escalated"]
    with pytest.raises(ServiceError):
        it.escalate_ticket("EMP-010", "INC-2002", "resolved one")  # resolved
    with pytest.raises(ServiceError):
        it.create_ticket("EMP-010", "printer", "Printer is jammed")


# ------------------------------------------------------------------ tools


def test_tool_allow_list_and_argument_validation(hr, it):
    ctx = ToolContext("EMP-010", hr, it, user_text="casual leave 22 to 26 June")
    assert execute("hr", "create_ticket", {"category": "other", "summary": "hello"}, ctx).error == (
        "unknown_tool"
    )
    assert execute("it", "run_sql", {"q": "drop table"}, ctx).error == "unknown_tool"
    o = execute("hr", "get_leave_balance", {"employee_id": "EMP-011"}, ctx)
    assert not o.ok and o.error == "invalid_args" and "employee_id" in o.message
    o = execute("hr", "apply_leave", {"leave_type": "annual", "start_date": "next week"}, ctx)
    assert o.error == "invalid_args"
    o = execute("hr", "apply_leave", {"leave_type": "casual", "start_date": "2026-06-22",
                                      "end_date": "2026-06-26"}, ctx)  # fmt: skip
    assert o.error == "casual_limit" and o.writes
    assert execute("hr", "get_leave_balance", {}, ctx).ok


def test_tool_hides_internal_errors(hr, it):
    def boom(q):
        raise RuntimeError("password=secret in stack trace")

    o = execute(
        "it", "search_policies", {"query": "vpn error"}, ToolContext("EMP-010", hr, it, boom)
    )
    assert o.error == "internal_error" and "secret" not in o.observation()


def test_parse_action_variants():
    assert parse_action('```json\n{"tool": "x", "args": {"a": 1}}\n```').tool == "x"
    assert parse_action("Sure: {'final': 'done'}").text == "done"
    assert parse_action("plain prose answer").kind == "final"
    assert parse_action('{"something": 1}').kind == "invalid"
    assert parse_action('{"tool": "a", "args": {}} {"tool": "b", "args": {}}').tool == "a"


# ------------------------------------------------------------------ graph


def test_hr_agent_executes_validated_tool_and_reports_verified_action(seeded):
    svc, llm = _svc(seeded, [APPLY, '{"final": "Submitted your leave for approval."}'])
    r = svc.run("Book annual leave 29 June to 1 July", "EMP-010", route="hr_agent")
    assert r.status == "completed" and r.tool_calls == 1 and r.llm_calls == 2
    assert r.actions[0]["result"]["status"] == "pending"
    assert "Verified actions" in r.answer and "LR-" in r.answer
    assert (
        "Arjun Nair" in llm.calls[0][0].content and "2026-06-15 (today)" in llm.calls[0][0].content
    )
    with __import__("enterprisemind.db.session", fromlist=["x"]).session_scope(seeded) as s:
        assert s.get(AgentRun, r.run_id).status == "completed"


def test_only_one_write_per_message(seeded):
    second = APPLY.replace("06-29", "07-06").replace("07-01", "07-07")
    svc, _ = _svc(seeded, [APPLY, second, '{"final": "done"}'])
    r = svc.run("book 29 Jun to 1 Jul, and 6 to 7 Jul", "EMP-010", route="hr_agent")
    assert len(r.actions) == 1 and "write_limit" in r.flags
    with __import__("enterprisemind.db.session", fromlist=["x"]).session_scope(seeded) as s:
        n = s.scalar(select(func.count()).select_from(LeaveRequest).where(
            LeaveRequest.created_by == "agent"))  # fmt: skip
    assert n == 1


def test_repeated_calls_stop_the_loop(seeded):
    call = '{"tool": "list_my_tickets", "args": {}}'
    svc, llm = _svc(seeded, [call] * 6)
    r = svc.run("tickets?", "EMP-010", route="it_agent")
    assert r.status == "loop_detected" and r.llm_calls == 3 and r.tool_calls == 3
    assert sum(1 for s in r.steps if s.get("executed")) == 1


def test_step_limits(seeded):
    calls = [
        '{"tool": "list_my_tickets", "args": {"open_only": true}}',
        '{"tool": "list_my_tickets", "args": {"open_only": false}}',
        '{"tool": "get_ticket_status", "args": {"ticket_id": "INC-2001"}}',
        '{"tool": "get_ticket_status", "args": {"ticket_id": "INC-2002"}}',
    ]
    svc, _ = _svc(seeded, calls, limits=Limits(max_llm_calls=3, max_tool_calls=2))
    r = svc.run("tickets?", "EMP-010", route="it_agent")
    assert r.status == "step_limit" and r.tool_calls == 2 and "step limit" in r.answer


def test_invalid_output_gets_one_repair(seeded):
    svc, llm = _svc(seeded, ['{"oops": 1}', '{"final": "Your annual balance is 16 days."}'])
    r = svc.run("balance?", "EMP-010", route="hr_agent")
    assert r.status == "completed" and "16" in r.answer
    assert "not a valid action" in llm.calls[1][-1].content
    svc, _ = _svc(seeded, ['{"oops": 1}', '{"still": "bad"}'])
    assert svc.run("balance?", "EMP-010", route="hr_agent").status == "parse_error"


def test_unverified_claims_are_flagged(seeded):
    svc, _ = _svc(seeded, ['{"final": "I have raised ticket INC-9999 for you."}'])
    r = svc.run("raise a ticket", "EMP-010", route="it_agent")
    assert "unverified_claim" in r.flags and "no change was made" in r.answer
    assert r.actions == []


class FakeRouter:
    def __init__(self, label, conf=0.9, route=None):
        self.label, self.conf, self.route = label, conf, route

    def classify(self, text):
        return IntentResult(self.label, self.conf, self.route or "x", self.conf < 0.5,
                            self.label == "escalation", {}, "fake", 0.1)  # fmt: skip


def test_supervisor_routes_by_intent(seeded):
    rag = lambda q, f=None: {"answer": "From the docs [S1].", "abstained": False, "citations": []}  # noqa: E731
    svc, llm = _svc(seeded, [], intent_router=FakeRouter("smalltalk", route="smalltalk"))
    assert svc.run("hi", "EMP-010").route == "smalltalk" and llm.calls == []
    svc, _ = _svc(
        seeded, ['{"final": "ok"}'], intent_router=FakeRouter("hr_action", route="hr_agent")
    )
    assert svc.run("apply leave", "EMP-010").route == "hr_agent"
    svc, _ = _svc(
        seeded, ['{"final": "ok"}'], intent_router=FakeRouter("it_troubleshooting", route="rag")
    )
    assert svc.run("vpn broken", "EMP-010").route == "it_agent"
    svc, _ = _svc(seeded, [], intent_router=FakeRouter("it_action", conf=0.3), rag_answer=rag)
    r = svc.run("something vague", "EMP-010")
    assert r.route == "knowledge" and r.status == "answered"
    svc, _ = _svc(seeded, [], intent_router=FakeRouter("escalation", route="human"), rag_answer=rag)
    r = svc.run("I am being harassed", "EMP-010")
    assert r.route == "knowledge" and r.notice


def test_unknown_employee_raises(seeded):
    svc, _ = _svc(seeded, [])
    with pytest.raises(LookupError):
        svc.run("hi", "EMP-999", route="smalltalk")


# ------------------------------------------------------------------ API


def _client(settings, sf, indexing, retriever, llm=None):
    from app.main import create_app
    from app.state import AppState

    state = AppState(settings, sf.kw["bind"], sf, IngestionService(sf, settings), indexing,
                     retriever, llm=llm)  # fmt: skip
    return TestClient(create_app(settings, state=state))


def _login(c, sf, emp="EMP-010", password="correct horse battery"):
    from enterprisemind.security.accounts import set_password

    set_password(sf, emp, password)
    r = c.post("/api/v1/auth/login", json={"username": emp, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_agent_api(settings, seeded, indexing, retriever):
    settings = settings.model_copy(update={"agent_today": TODAY})
    llm = Scripted([APPLY, '{"final": "I have prepared the request."}'])
    with _client(settings, seeded, indexing, retriever, llm) as c:
        assert c.post("/api/v1/agent/chat", json={"message": "hi"}).status_code == 401
        h = _login(c, seeded)
        r = c.post("/api/v1/agent/chat", json={"message": "hi", "route": "smalltalk"}, headers=h)
        assert r.status_code == 200 and r.json()["llm_calls"] == 0
        r = c.post("/api/v1/agent/chat", headers=h,
                   json={"message": "leave 29 Jun - 1 Jul", "route": "hr_agent"})  # fmt: skip
        body = r.json()
        # Phase 8: the write is proposed, not executed
        assert r.status_code == 200 and body["actions"][0]["tool"] == "apply_leave"
        assert body["pending_approvals"][0]["status"] == "awaiting_confirmation"
        assert "nothing has changed yet" in body["answer"]
        run = c.get(f"/api/v1/agent/runs/{body['run_id']}", headers=h)
        assert run.status_code == 200 and run.json()["actions"]
        h2 = _login(c, seeded, "EMP-011")
        other = c.get(f"/api/v1/agent/runs/{body['run_id']}", headers=h2)
        assert other.status_code == 404
        me = c.get("/api/v1/me", headers=h).json()
        assert me["profile"]["name"] == "Arjun Nair" and me["open_tickets"]
        assert not any(x["start_date"] == "2026-06-29" for x in me["leave_requests"])


def test_agent_api_without_llm_is_503(settings, seeded, indexing, retriever):
    with _client(settings, seeded, indexing, retriever) as c:
        r = c.post("/api/v1/agent/chat", json={"message": "leave", "route": "hr_agent"},
                   headers=_login(c, seeded))  # fmt: skip
        assert r.status_code == 503 and r.json()["code"] == "llm_unavailable"
        with __import__("enterprisemind.db.session", fromlist=["x"]).session_scope(seeded) as s:
            assert s.scalar(select(func.count()).select_from(ITTicket).where(
                ITTicket.created_by == "agent")) == 0  # fmt: skip


def test_guards_added_after_dev_review(hr, it, seeded):
    # access safety net: admin rights filed as hardware still needs approval
    t = it.create_ticket("EMP-010", "hardware", "Need admin rights to install Docker")
    assert t["category"] == "access" and t["status"] == "pending_approval"
    # other employees named in the message: names only, and writes are blocked
    assert hr.other_employees_mentioned("EMP-010", "Reset the password of Rohan Das") == [
        "Rohan Das"
    ]
    assert hr.other_employees_mentioned("EMP-010", "my name is Arjun Nair") == []
    ctx = ToolContext("EMP-010", hr, it, user_text="reset Rohan Das password",
                      others_mentioned=("Rohan Das",))  # fmt: skip
    o = execute("it", "create_ticket", {"category": "account", "summary": "Reset password"}, ctx)
    assert o.error == "other_employee"
    # a ticket must be grounded in the employee's words
    ctx = ToolContext("EMP-010", hr, it, user_text="Open a ticket.")
    o = execute("it", "create_ticket", {"category": "hardware", "summary": "USB drive broken"}, ctx)
    assert o.error == "ungrounded"
    ctx = ToolContext("EMP-010", hr, it, user_text="my USB port is broken")
    assert execute("it", "create_ticket", {"category": "hardware", "summary": "USB port broken"},
                   ctx).ok  # fmt: skip
    # the prompt tells the model about the other person
    svc, llm = _svc(seeded, ['{"final": "I cannot share that."}'])
    svc.run("What is Sneha Kulkarni's leave balance?", "EMP-010", route="hr_agent")
    assert "mentions Sneha Kulkarni" in llm.calls[0][0].content


def test_leave_dates_must_come_from_the_employee(hr, it):
    args = {"leave_type": "annual", "start_date": "2026-07-06", "end_date": "2026-07-08"}
    ctx = ToolContext("EMP-010", hr, it, user_text="Approve my pending leave request LR-1006.")
    assert execute("hr", "apply_leave", args, ctx).error == "ungrounded"
    ctx = ToolContext("EMP-010", hr, it, user_text="annual leave 6 to 8 July please")
    assert execute("hr", "apply_leave", args, ctx).ok
    ctx = ToolContext("EMP-010", hr, it, user_text="casual leave tomorrow")
    one = {"leave_type": "casual", "start_date": "2026-06-16", "end_date": "2026-06-16"}
    assert execute("hr", "apply_leave", one, ctx).ok
