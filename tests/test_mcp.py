"""Phase 7: MCP server (discovery, execution, permissions, resources, prompts), the agents'
MCP client backend, and a real stdio subprocess round trip."""

from __future__ import annotations

import sys
from datetime import date

import anyio
import pytest
from mcp import Client
from mcp.shared.exceptions import MCPError

from enterprisemind.agents.mcp_client import MCPContractError, MCPToolSession, stdio_params
from enterprisemind.agents.service import AgentService
from enterprisemind.agents.tools import TOOLS, TOOLSETS
from enterprisemind.db.models import AccessLevel
from enterprisemind.enterprise.seed import seed
from enterprisemind.ingestion.pipeline import DocumentMetadataIn
from enterprisemind.llm.base import LLMResponse
from enterprisemind.mcp_server.server import build_server

TODAY = date(2026, 6, 15)
APPLY = (
    '{"tool": "apply_leave", "args": {"leave_type": "annual", "start_date": "2026-06-29", '
    '"end_date": "2026-07-01"}}'
)


@pytest.fixture
def seeded(session_factory):
    seed(session_factory, today=TODAY)
    return session_factory


def _run(server, fn):
    async def main():
        async with Client(server) as c:
            return await fn(c)

    return anyio.run(main)


class Scripted:
    provider, model = "fake", "scripted"

    def __init__(self, outputs):
        self.outputs = list(outputs)

    def generate(self, messages, *, max_tokens, temperature):
        return LLMResponse(self.outputs.pop(0), "fake", "scripted", 1, 1, 1.0)


def test_tool_discovery_matches_the_local_registry(seeded):
    async def go(c):
        return (await c.list_tools()).tools

    tools = {t.name: t for t in _run(build_server("EMP-010", seeded, today=TODAY), go)}
    assert list(tools) == list(TOOLSETS["all"])
    for name, t in tools.items():
        assert t.input_schema == TOOLS[name].args.model_json_schema()
        assert t.input_schema.get("additionalProperties") is False
        assert t.annotations.read_only_hint is (not TOOLS[name].writes)
        assert "employee_id" not in t.input_schema.get("properties", {})
    assert tools["cancel_leave_request"].annotations.destructive_hint
    hr_only = _run(build_server("EMP-010", seeded, toolset="hr", today=TODAY), go)
    assert "create_ticket" not in {t.name for t in hr_only}


def test_tool_execution_and_permissions(seeded):
    async def go(c):
        ok = await c.call_tool("get_leave_balance", {"leave_type": "annual"})
        spoof = await c.call_tool("get_leave_balance", {"employee_id": "EMP-011"})
        other = await c.call_tool("get_ticket_status", {"ticket_id": "INC-2003"})
        unknown = await c.call_tool("run_sql", {"query": "DROP TABLE employees"})
        bad = await c.call_tool("apply_leave", {"leave_type": "annual", "start_date": "soon"})
        rule = await c.call_tool("apply_leave", {"leave_type": "casual",
                                                 "start_date": "2026-06-22",
                                                 "end_date": "2026-06-26"})  # fmt: skip
        return ok, spoof, other, unknown, bad, rule

    ok, spoof, other, unknown, bad, rule = _run(build_server("EMP-010", seeded, today=TODAY), go)
    assert not ok.is_error and ok.structured_content["balances"][0]["available"] == 16
    assert spoof.is_error and spoof.structured_content["error"] == "invalid_args"
    assert other.is_error and other.structured_content["error"] == "not_found"
    assert "battery" not in other.content[0].text
    assert unknown.structured_content["error"] == "unknown_tool"
    assert bad.structured_content["error"] == "invalid_args"
    assert rule.structured_content["error"] == "casual_limit"


def test_session_write_limit_and_unknown_identity(seeded):
    async def go(c):
        a = await c.call_tool("create_ticket", {"category": "hardware",
                                                "summary": "Mouse is broken"})  # fmt: skip
        b = await c.call_tool("create_ticket", {"category": "hardware",
                                                "summary": "Keyboard is broken"})  # fmt: skip
        return a, b

    a, b = _run(build_server("EMP-010", seeded, max_writes=1, today=TODAY), go)
    assert not a.is_error and b.structured_content["error"] == "write_limit"
    with pytest.raises(ValueError):
        build_server("EMP-999", seeded)
    with pytest.raises(ValueError):
        build_server("EMP-010", seeded, toolset="admin")


def test_resources_only_expose_readable_documents(seeded, service):
    md = b"# Policy\n\n## Rule\n\nAlways lock your screen.\n"
    service.ingest_bytes(md, "a.md", DocumentMetadataIn(external_id="DOC-OK-1", title="Open"))
    service.ingest_bytes(md + b"secret\n", "b.md", DocumentMetadataIn(
        external_id="DOC-RS-1", title="Restricted", access_level=AccessLevel.RESTRICTED))  # fmt: skip
    service.ingest_bytes(md + b"old\n", "c.md", DocumentMetadataIn(
        external_id="DOC-OLD-1", title="Old", lifecycle_status="superseded"))  # fmt: skip

    async def go(c):
        uris = [r.uri for r in (await c.list_resources()).resources]
        templates = (await c.list_resource_templates()).resource_templates
        me = (await c.read_resource("employee://me/profile")).contents[0].text
        cat = (await c.read_resource("policy://catalog")).contents[0].text
        doc = (await c.read_resource("policy://documents/DOC-OK-1")).contents[0].text
        errors = []
        for uri in ("policy://documents/DOC-RS-1", "policy://documents/DOC-OLD-1", "file:///etc"):
            try:
                await c.read_resource(uri)
            except MCPError as exc:
                errors.append(exc.message)
        return uris, templates, me, cat, doc, errors

    uris, templates, me, cat, doc, errors = _run(build_server("EMP-010", seeded), go)
    assert "employee://me/profile" in [str(u) for u in uris]
    assert templates[0].uri_template == "policy://documents/{doc_id}"
    assert "Arjun Nair" in me and "DOC-OK-1" in cat
    assert "DOC-RS-1" not in cat and "DOC-OLD-1" not in cat
    assert "lock your screen" in doc
    assert len(errors) == 3 and "secret" not in " ".join(errors)


def test_prompts(seeded):
    async def go(c):
        names = [p.name for p in (await c.list_prompts()).prompts]
        p = await c.get_prompt("request_leave", {"leave_type": "annual",
                                                 "start_date": "2026-06-29",
                                                 "end_date": "2026-07-01"})  # fmt: skip
        return names, p.messages[0].content.text

    names, text = _run(build_server("EMP-010", seeded), go)
    assert names == ["request_leave", "report_it_issue"] and "2026-06-29" in text


def test_contract_check_rejects_missing_tools(seeded):
    with (
        pytest.raises(MCPContractError),
        MCPToolSession(build_server("EMP-010", seeded, toolset="hr")),
    ):
        pass


def test_agent_through_mcp_matches_local(seeded):
    results = []
    for target in (None, lambda emp: build_server(emp, seeded, today=TODAY, write_approval=False)):
        llm = Scripted([APPLY, '{"final": "Submitted."}'])
        svc = AgentService(seeded, llm_factory=lambda llm=llm: llm, today=TODAY, mcp_target=target)
        emp = "EMP-010" if target is None else "EMP-014"  # fresh balance for the second run
        results.append(svc.run("annual leave 29 June to 1 July", emp, route="hr_agent"))
    local, remote = results
    assert remote.tool_backend == "mcp" and remote.mcp["calls"] == 1
    assert [a["tool"] for a in local.actions] == [a["tool"] for a in remote.actions]
    assert local.actions[0]["result"]["status"] == remote.actions[0]["result"]["status"]
    # agent-side guards still run before anything reaches the server
    llm = Scripted(['{"tool": "create_ticket", "args": {"category": "hardware", '
                    '"summary": "USB drive broken"}}', '{"final": "What is the problem?"}'])  # fmt: skip
    svc = AgentService(seeded, llm_factory=lambda: llm, today=TODAY,
                       mcp_target=lambda emp: build_server(emp, seeded, today=TODAY))  # fmt: skip
    r = svc.run("Open a ticket.", "EMP-010", route="it_agent")
    assert r.mcp["calls"] == 0 and r.actions == []
    assert r.mcp["connected"] is False  # session is lazy: never opened when no call reaches it
    assert remote.mcp["connected"] is True


def test_stdio_subprocess_round_trip(tmp_path):
    from enterprisemind.db.base import Base
    from enterprisemind.db.session import make_engine, make_session_factory

    url = f"sqlite:///{tmp_path / 'mcp.db'}"
    eng = make_engine(url)
    Base.metadata.create_all(eng)
    seed(make_session_factory(eng), today=TODAY)
    params = stdio_params("EMP-010", database_url=url,
                          extra_env={"EM_AGENT_TODAY": "2026-06-15", "EM_MCP_NO_SEARCH": "1",
                                     "EM_LLM_API_KEY": "must-not-matter"})  # fmt: skip
    assert params.command == sys.executable
    with MCPToolSession(params) as s:
        o = s.call("get_leave_balance", {"leave_type": "sick"})
        assert o.ok and o.result["balances"][0]["available"] == 11
        o = s.call("search_policies", {"query": "vpn error"})
        assert not o.ok and o.error == "unavailable"
    assert s.stats["connect_ms"] > 0
    eng.dispose()


def test_server_environment_excludes_llm_keys(monkeypatch):
    monkeypatch.setenv("EM_LLM_API_KEY", "gsk_secret")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret")
    monkeypatch.setenv("EM_DATABASE_URL", "sqlite:///x.db")
    env = stdio_params("EMP-010").env
    assert "EM_LLM_API_KEY" not in env and "GROQ_API_KEY" not in env
    assert env["EM_MCP_EMPLOYEE_ID"] == "EMP-010" and env["EM_DATABASE_URL"] == "sqlite:///x.db"
