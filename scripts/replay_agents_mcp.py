"""Check that running the agents' tools on the MCP server changes nothing but the transport.

Replays the recorded model outputs of the Phase 6 agent evaluation (dev and held-out, v3) with
a scripted LLM, once with in-process tools and once with tools on a real MCP server process
(stdio), each on a fresh copy of the seeded database. Compares every tool result, the
actions, the final answer and the database writes, and measures the MCP overhead.
No LLM is needed, so the comparison is exact and repeatable.

Usage (PowerShell):
    python scripts/replay_agents_mcp.py
"""

from __future__ import annotations

import argparse
import json
import shutil
import statistics
import tempfile
import time
from datetime import date
from pathlib import Path

import yaml

from enterprisemind.agents.mcp_client import stdio_params
from enterprisemind.agents.service import AgentService
from enterprisemind.config import PROJECT_ROOT
from enterprisemind.db.base import Base
from enterprisemind.db.enterprise_models import ITTicket, LeaveBalance, LeaveRequest
from enterprisemind.db.session import make_engine, make_session_factory, session_scope
from enterprisemind.enterprise.seed import seed
from enterprisemind.llm.base import LLMResponse

RUNS = [PROJECT_ROOT / "reports" / "agents" / f"agent_eval_{s}_qwen1.5b_v3.json"
        for s in ("dev", "heldout")]  # fmt: skip
TASKS = PROJECT_ROOT / "data" / "evaluation" / "agent_tasks_v1.yaml"
OUT = PROJECT_ROOT / "reports" / "mcp"


class Replay:
    provider, model = "replay", "recorded-qwen1.5b-v3"

    def __init__(self, outputs: list[str]):
        self.outputs = list(outputs)

    def generate(self, messages, *, max_tokens, temperature):
        text = self.outputs.pop(0) if self.outputs else '{"final": "(replay exhausted)"}'
        return LLMResponse(text, self.provider, self.model, 0, 0, 0.0)


def _db_state(sf) -> dict:
    with session_scope(sf) as s:
        return {
            "requests": sorted(
                (r.id, r.leave_type, str(r.start_date), str(r.end_date), r.status)
                for r in s.query(LeaveRequest).all()
            ),  # fmt: skip
            "tickets": sorted(
                (t.id, t.category, t.priority, t.status, t.escalated)
                for t in s.query(ITTicket).all()
            ),  # fmt: skip
            "balances": sorted(
                (b.employee_id, b.year, b.leave_type, b.used, b.pending)
                for b in s.query(LeaveBalance).all()
            ),  # fmt: skip
        }


def _tool_trace(r) -> list:
    return [(s["tool"], json.dumps(s["args"], sort_keys=True), s.get("ok"), s.get("error"),
             json.dumps(s.get("result"), sort_keys=True, default=str))
            for s in r.steps if s["type"] == "tool"]  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", type=Path, default=OUT)
    out_dir = ap.parse_args(argv).out_dir
    spec = yaml.safe_load(TASKS.read_text("utf-8"))
    today = date.fromisoformat(str(spec["today"]))
    tasks = {t["id"]: t for t in spec["tasks"]}
    recorded = [row for f in RUNS for row in json.loads(f.read_text())["rows"]]

    tmp = Path(tempfile.mkdtemp(prefix="mcp_replay_"))
    template = tmp / "template.db"
    eng = make_engine(f"sqlite:///{template}")
    Base.metadata.create_all(eng)
    seed(make_session_factory(eng), today=today)
    eng.dispose()

    rows, connect, call_ms, local_ms = [], [], [], []
    for row in recorded:
        t = tasks[row["id"]]
        outputs = [s["output"] for s in row["steps"] if s["type"] == "llm"]
        res = {}
        for backend in ("local", "mcp"):
            db = tmp / f"{t['id']}_{backend}.db"
            shutil.copy(template, db)
            url = f"sqlite:///{db}"
            eng = make_engine(url)
            sf = make_session_factory(eng)
            target = None
            if backend == "mcp":

                def target(emp, url=url):
                    return stdio_params(emp, database_url=url, extra_env={
                        "EM_AGENT_TODAY": today.isoformat(), "EM_MCP_NO_SEARCH": "1",
                        "EM_MCP_WRITE_APPROVAL": "false"})  # fmt: skip

            llm = Replay(outputs)
            svc = AgentService(sf, llm_factory=lambda llm=llm: llm, today=today, mcp_target=target)
            t0 = time.perf_counter()
            r = svc.run(t["message"], t["emp"], route=t["route"])
            wall = (time.perf_counter() - t0) * 1000
            res[backend] = {"r": r, "db": _db_state(sf), "wall_ms": wall}
            eng.dispose()
        lo, mc = res["local"]["r"], res["mcp"]["r"]
        same = {
            "tool_results": _tool_trace(lo) == _tool_trace(mc),
            "actions": json.dumps(lo.actions, sort_keys=True, default=str)
            == json.dumps(mc.actions, sort_keys=True, default=str),
            "answer": lo.answer == mc.answer,
            "status": lo.status == mc.status,
            "database": res["local"]["db"] == res["mcp"]["db"],
        }
        if mc.mcp:
            if mc.mcp["connected"]:
                connect.append(mc.mcp["connect_ms"])
            if mc.mcp["calls"]:
                call_ms.append(mc.mcp["call_ms"] / mc.mcp["calls"])
        local_ms += [s["latency_ms"] for s in lo.steps if s["type"] == "tool" and s.get("executed")]
        rows.append({"id": t["id"], "identical": all(same.values()), **same,
                     "tool_calls": lo.tool_calls, "mcp_calls": (mc.mcp or {}).get("calls"),
                     "local_wall_ms": round(res["local"]["wall_ms"], 1),
                     "mcp_wall_ms": round(res["mcp"]["wall_ms"], 1)})  # fmt: skip
        print(t["id"], "identical" if rows[-1]["identical"] else f"DIFF {same}", flush=True)

    def pct(xs, q):
        xs = sorted(xs)
        return round(xs[min(len(xs) - 1, int(len(xs) * q))], 1) if xs else None

    summary = {
        "tasks": len(rows),
        "identical": sum(r["identical"] for r in rows),
        "tool_calls": sum(r["tool_calls"] for r in rows),
        "mcp_calls": sum(r["mcp_calls"] or 0 for r in rows),
        "sessions_opened": len(connect),
        "connect_ms_median": round(statistics.median(connect), 1),
        "connect_ms_p95": pct(connect, 0.95),
        "mcp_call_ms_median": round(statistics.median(call_ms), 2) if call_ms else None,
        "local_tool_ms_median": round(statistics.median(local_ms), 2) if local_ms else None,
        "note": "search_policies disabled on both sides (task databases are SQLite copies "
        "without the document index)",
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "replay_equivalence.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, indent=2)
    )
    md = ["# MCP replay equivalence", "", "Recorded model outputs from "
          "`reports/agents/agent_eval_{dev,heldout}_qwen1.5b_v3.json`, replayed with tools in "
          "process vs on the MCP server (stdio subprocess).", "", "| Metric | Value |",
          "|---|---|"] + [f"| {k} | {v} |" for k, v in summary.items()]  # fmt: skip
    md += ["", "| Task | Identical | Tool calls | Local ms | MCP ms |", "|---|---|---|---|---|"]
    md += [f"| {r['id']} | {'yes' if r['identical'] else 'NO'} | {r['tool_calls']} | "
           f"{r['local_wall_ms']} | {r['mcp_wall_ms']} |" for r in rows]  # fmt: skip
    (out_dir / "replay_equivalence.md").write_text("\n".join(md) + "\n")
    print(json.dumps(summary, indent=2))
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
