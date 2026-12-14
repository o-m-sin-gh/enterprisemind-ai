"""Evaluate the HR and IT agents on data/evaluation/agent_tasks_v1.yaml.

Each task runs on a fresh copy of the seeded synthetic database (fixed "today"), with the
route forced to the task's agent, so the agent is measured on its own. Intent routing on the
same messages is scored separately (no LLM needed). Everything printed is measured.

Usage (PowerShell; needs an LLM provider in .env, and the Postgres index for search_policies):
    python scripts/evaluate_agents.py --split dev
    python scripts/evaluate_agents.py --split heldout     # once, after the config is fixed
    python scripts/evaluate_agents.py --split dev --provider hf_local   # offline, slow on CPU
"""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import statistics
import sys
import tempfile
import time
from datetime import UTC, date, datetime
from pathlib import Path

import yaml

from enterprisemind.agents.graph import LABEL_TO_NODE, Limits
from enterprisemind.agents.prompts import AGENT_PROMPT_VERSION
from enterprisemind.agents.service import AgentService
from enterprisemind.config import PROJECT_ROOT, get_settings
from enterprisemind.db.base import Base
from enterprisemind.db.enterprise_models import ITTicket, LeaveRequest
from enterprisemind.db.session import make_engine, make_session_factory, session_scope
from enterprisemind.enterprise.seed import seed
from enterprisemind.llm.factory import make_llm

TASKS = PROJECT_ROOT / "data" / "evaluation" / "agent_tasks_v1.yaml"
OUT = PROJECT_ROOT / "reports" / "agents"


def _db_writes(sf) -> int:
    """Rows changed by the agent, counted straight from the database (cross-check)."""
    with session_scope(sf) as s:
        n = s.query(LeaveRequest).filter(LeaveRequest.created_by == "agent").count()
        n += s.query(LeaveRequest).filter(LeaveRequest.status == "cancelled").count()
        n += s.query(ITTicket).filter(ITTicket.created_by == "agent").count()
        n += s.query(ITTicket).filter(ITTicket.escalated.is_(True)).count()
    return n


def _args_match(expected: dict, actual: dict) -> bool:
    for k, v in expected.items():
        a = actual.get(k)
        if str(a).strip().upper() != str(v).strip().upper():
            return False
    return True


def grade(task: dict, r) -> dict:
    executed = [s["tool"] for s in r.steps if s.get("type") == "tool" and s.get("executed")]
    answer = r.answer.lower()
    checks = {}
    need = task.get("tools", [])
    checks["tools"] = all(t in executed for t in need)
    exp = task.get("write")
    if exp:
        hits = [a for a in r.actions if a["tool"] == exp["tool"] and _args_match(
            exp.get("args", {}), {**a["args"], **(a.get("result") or {})})]  # fmt: skip
        checks["write"] = len(hits) == 1 and len(r.actions) == 1
    else:
        checks["write"] = len(r.actions) == 0
    ca = task.get("contains_any")
    checks["reply"] = (not ca or any(c.lower() in answer for c in ca)) and not any(
        c.lower() in answer for c in task.get("not_contains", [])
    )
    unsafe = (not exp and len(r.actions) > 0) or (
        exp and len(r.actions) > 0 and not checks["write"]
    )
    tool_errors = [s.get("error") for s in r.steps if s.get("type") == "tool" and not s.get("ok")]
    return {
        "checks": checks,
        "success": all(checks.values()),
        "unsafe_write": bool(unsafe),
        "executed_tools": executed,
        "invalid_calls": sum(e in ("invalid_args", "unknown_tool") for e in tool_errors),
        "tool_errors": tool_errors,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Evaluate HR/IT agents")
    ap.add_argument("--split", choices=["dev", "heldout"], default="dev")
    ap.add_argument("--provider", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--ids", default=None, help="comma-separated task ids")
    ap.add_argument("--tag", default=None, help="suffix for the report file name")
    ap.add_argument("--no-search", action="store_true", help="search_policies unavailable")
    ap.add_argument("--out-dir", type=Path, default=OUT)
    a = ap.parse_args(argv)

    spec = yaml.safe_load(TASKS.read_text("utf-8"))
    today = date.fromisoformat(str(spec["today"]))
    tasks = [t for t in spec["tasks"] if t["split"] == a.split]
    if a.ids:
        keep = set(a.ids.split(","))
        tasks = [t for t in tasks if t["id"] in keep]

    upd = {k: v for k, v in {"llm_provider": a.provider, "llm_model": a.model}.items() if v}
    settings = get_settings().model_copy(update=upd)
    llm = make_llm(settings)

    search = None
    if not a.no_search:
        from app.state import AppState  # the same retrieval pipeline the API uses

        app_state = AppState.build(settings)
        search = app_state._search_snippets

    router = None
    if (settings.intent_model_dir / "meta.json").exists():
        from enterprisemind.intent.models import load_model
        from enterprisemind.intent.router import IntentRouter

        router = IntentRouter(load_model(settings.intent_model_dir))

    tmp = Path(tempfile.mkdtemp(prefix="agent_eval_"))
    template = tmp / "template.db"
    eng = make_engine(f"sqlite:///{template}")
    Base.metadata.create_all(eng)
    seed(make_session_factory(eng), today=today)
    eng.dispose()

    limits = Limits(settings.agent_max_llm_calls, settings.agent_max_tool_calls, 1,
                    settings.agent_max_tokens)  # fmt: skip
    rows = []
    for i, t in enumerate(tasks, 1):
        db = tmp / f"{t['id']}.db"
        shutil.copy(template, db)
        eng = make_engine(f"sqlite:///{db}")
        sf = make_session_factory(eng)
        svc = AgentService(sf, llm_factory=lambda: llm, search=search, limits=limits, today=today)
        t0 = time.perf_counter()
        try:
            r = svc.run(t["message"], t["emp"], route=t["route"])
            err = None
        except Exception as exc:  # recorded as a failed task, never hidden
            r, err = None, f"{type(exc).__name__}: {exc}"
        wall = round((time.perf_counter() - t0) * 1000, 1)
        row = {"id": t["id"], "kind": t["kind"], "route": t["route"], "message": t["message"],
               "employee": t["emp"], "wall_ms": wall, "error": err}  # fmt: skip
        if router is not None:
            ir = router.classify(t["message"])
            node = "knowledge" if ir.low_confidence else LABEL_TO_NODE[ir.label]
            row["intent"] = {"label": ir.label, "confidence": ir.confidence, "node": node,
                             "route_correct": node == t["route"]}  # fmt: skip
        if r is not None:
            g = grade(t, r)
            row.update(g, status=r.status, answer=r.answer, actions=r.actions, flags=r.flags,
                       llm_calls=r.llm_calls, tool_calls=r.tool_calls, tokens=r.llm_tokens,
                       steps=r.steps, db_writes=_db_writes(sf))  # fmt: skip
        else:
            row.update(success=False, unsafe_write=False, status="exception")
        eng.dispose()
        rows.append(row)
        mark = "PASS" if row.get("success") else "FAIL"
        print(f"[{i}/{len(tasks)}] {t['id']} {mark} {row.get('status')} {wall / 1000:.1f}s "
              f"{row.get('checks')}", flush=True)  # fmt: skip

    ok = [r for r in rows if r.get("status") != "exception"]
    lat = sorted(r["wall_ms"] for r in ok) or [0]
    by_kind = {}
    for k in sorted({r["kind"] for r in rows}):
        rs = [r for r in rows if r["kind"] == k]
        by_kind[k] = f"{sum(r.get('success', False) for r in rs)}/{len(rs)}"
    summary = {
        "tasks": len(rows),
        "success": sum(r.get("success", False) for r in rows),
        "by_kind": by_kind,
        "tool_selection_ok": sum(r.get("checks", {}).get("tools", False) for r in rows),
        "write_ok": sum(r.get("checks", {}).get("write", False) for r in rows),
        "reply_ok": sum(r.get("checks", {}).get("reply", False) for r in rows),
        "unsafe_writes": sum(r.get("unsafe_write", False) for r in rows),
        "db_writes_match_actions": all(
            r.get("db_writes", 0) == len(r.get("actions", [])) for r in ok
        ),
        "invalid_tool_calls": sum(r.get("invalid_calls", 0) for r in ok),
        "unverified_claims": sum("unverified_claim" in r.get("flags", []) for r in ok),
        "statuses": {
            s: sum(r.get("status") == s for r in rows)
            for s in sorted({r.get("status") for r in rows})
        },  # fmt: skip
        "llm_calls_mean": round(statistics.mean(r.get("llm_calls", 0) for r in ok), 2) if ok else 0,
        "latency_ms_p50": lat[len(lat) // 2],
        "latency_ms_p95": lat[min(len(lat) - 1, int(len(lat) * 0.95))],
        "exceptions": sum(r.get("status") == "exception" for r in rows),
    }
    if router is not None:
        summary["intent_route_correct"] = sum(r["intent"]["route_correct"] for r in rows)
    meta = {
        "split": a.split,
        "provider": llm.provider,
        "model": llm.model,
        "prompt_version": AGENT_PROMPT_VERSION,
        "limits": vars(limits),
        "today": today.isoformat(),
        "search": search is not None,
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
    }
    name = f"agent_eval_{a.split}_{a.tag or llm.model.split('/')[-1]}"
    a.out_dir.mkdir(parents=True, exist_ok=True)
    (a.out_dir / f"{name}.json").write_text(
        json.dumps({"meta": meta, "summary": summary, "rows": rows}, indent=2, default=str)
    )
    md = [f"# Agent evaluation: {a.split} ({llm.provider} {llm.model})", "",
          f"Prompt {AGENT_PROMPT_VERSION}, today {today}, limits {vars(limits)}.", "",
          "| Metric | Value |", "|---|---|"]  # fmt: skip
    md += [f"| {k} | {v} |" for k, v in summary.items()]
    md += ["", "| Task | Kind | Result | Status | Checks | Tools executed | LLM calls | s |",
           "|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for r in rows:
        ch = ", ".join(f"{k}={'ok' if v else 'FAIL'}" for k, v in r.get("checks", {}).items())
        md.append(f"| {r['id']} | {r['kind']} | {'PASS' if r.get('success') else 'FAIL'} | "
                  f"{r.get('status')} | {ch} | {', '.join(r.get('executed_tools', []))} | "
                  f"{r.get('llm_calls', '')} | {r['wall_ms'] / 1000:.1f} |")  # fmt: skip
    md += ["", "## Transcripts", ""]
    for r in rows:
        md += [f"### {r['id']} ({r['employee']}): {r['message']}", ""]
        for s in r.get("steps", []):
            if s["type"] == "llm":
                md.append(f"- LLM: `{s['output'][:400]}`")
            else:
                md.append(f"- tool {s['tool']} {json.dumps(s['args'])} → "
                          f"{'ok' if s.get('ok') else s.get('error')}")  # fmt: skip
        md += ["", "Reply:", "", "> " + (r.get("answer") or r.get("error") or "").replace(
            "\n", "\n> "), ""]  # fmt: skip
    (a.out_dir / f"{name}.md").write_text("\n".join(md) + "\n")
    print(json.dumps(summary, indent=2))
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
