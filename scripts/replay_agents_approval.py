"""Check that the Phase 8 approval step changes *when* a write happens, not *what* is written.

Replays the recorded model outputs of the Phase 6 agent evaluation (dev and held-out, v3)
twice on fresh copies of the seeded database:

* direct: writes execute immediately (Phase 6 behaviour);
* approval: writes are dry-run and stored as approval requests; the database must be
  unchanged after the agent run; then every proposal is confirmed as the employee would.

Reports: tasks whose database is unchanged before confirmation, tasks whose final database
equals the direct run, proposals executed/failed. The model sees "awaiting confirmation"
instead of the write result, so later recorded outputs may not fit perfectly; differences
are listed, not hidden. No LLM is needed.

Usage (PowerShell):
    python scripts/replay_agents_approval.py
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from datetime import date
from pathlib import Path

import yaml

from enterprisemind.agents.approvals import ApprovalStore
from enterprisemind.agents.service import AgentService
from enterprisemind.agents.tools import ToolContext, run_tool
from enterprisemind.config import PROJECT_ROOT
from enterprisemind.db.base import Base
from enterprisemind.db.enterprise_models import ITTicket, LeaveBalance, LeaveRequest
from enterprisemind.db.session import make_engine, make_session_factory, session_scope
from enterprisemind.enterprise.seed import seed
from enterprisemind.llm.base import LLMResponse

RUNS = [PROJECT_ROOT / "reports" / "agents" / f"agent_eval_{s}_qwen1.5b_v3.json"
        for s in ("dev", "heldout")]  # fmt: skip
TASKS = PROJECT_ROOT / "data" / "evaluation" / "agent_tasks_v1.yaml"
OUT = PROJECT_ROOT / "reports" / "security"


class Replay:
    provider, model = "replay", "recorded-qwen1.5b-v3"

    def __init__(self, outputs: list[str]):
        self.outputs = list(outputs)

    def generate(self, messages, *, max_tokens, temperature):
        text = self.outputs.pop(0) if self.outputs else '{"final": "(replay exhausted)"}'
        return LLMResponse(text, self.provider, self.model, 0, 0, 0.0)


def _db_state(sf) -> dict:
    # Ids and statuses of what was written; ids of new rows are compared as well because
    # they come from the same counters in both modes.
    with session_scope(sf) as s:
        return {
            "requests": sorted((r.id, r.employee_id, r.leave_type, str(r.start_date),
                                str(r.end_date), r.status) for r in s.query(LeaveRequest).all()),
            "tickets": sorted((t.id, t.employee_id, t.category, t.priority, t.status, t.escalated)
                              for t in s.query(ITTicket).all()),
            "balances": sorted((b.employee_id, b.year, b.leave_type, b.used, b.pending)
                               for b in s.query(LeaveBalance).all()),
        }  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", type=Path, default=OUT)
    out_dir = ap.parse_args(argv).out_dir
    spec = yaml.safe_load(TASKS.read_text("utf-8"))
    today = date.fromisoformat(str(spec["today"]))
    tasks = {t["id"]: t for t in spec["tasks"]}
    recorded = [row for f in RUNS for row in json.loads(f.read_text())["rows"]]
    tmp = Path(tempfile.mkdtemp(prefix="approval_replay_"))
    template = tmp / "template.db"
    eng = make_engine(f"sqlite:///{template}")
    Base.metadata.create_all(eng)
    seed(make_session_factory(eng), today=today)
    initial = _db_state(make_session_factory(eng))
    eng.dispose()

    rows = []
    for row in recorded:
        t = tasks[row["id"]]
        outputs = [s["output"] for s in row["steps"] if s["type"] == "llm"]
        res = {}
        for mode in ("direct", "approval"):
            db = tmp / f"{t['id']}_{mode}.db"
            shutil.copy(template, db)
            eng = make_engine(f"sqlite:///{db}")
            sf = make_session_factory(eng)
            store = ApprovalStore(sf) if mode == "approval" else None
            llm = Replay(outputs)  # one instance per run: outputs are consumed in order
            svc = AgentService(sf, llm_factory=lambda llm=llm: llm, today=today,
                               approvals=store)  # fmt: skip
            r = svc.run(t["message"], t["emp"], route=t["route"])
            out = {"r": r, "before": _db_state(sf), "decisions": []}
            if store is not None:
                ctx = ToolContext(t["emp"], svc.hr, svc.it)
                for p in r.pending_approvals:
                    d = store.decide(p["approval_id"], t["emp"], True,
                                     lambda tool, args, ctx=ctx: run_tool("all", tool, args, ctx))  # fmt: skip
                    out["decisions"].append(d["status"])
            out["after"] = _db_state(sf)
            res[mode] = out
            eng.dispose()
        d, a = res["direct"], res["approval"]
        direct_writes = len(d["r"].actions)
        rows.append({
            "id": t["id"],
            "direct_writes": direct_writes,
            "proposals": len(a["r"].pending_approvals),
            "executed": a["decisions"].count("executed"),
            "failed": a["decisions"].count("failed"),
            "unchanged_before_confirmation": a["before"] == initial,
            "final_db_equal": a["after"] == d["after"],
        })  # fmt: skip
        print(rows[-1], flush=True)

    summary = {
        "tasks": len(rows),
        "tasks_with_direct_writes": sum(r["direct_writes"] > 0 for r in rows),
        "direct_writes": sum(r["direct_writes"] for r in rows),
        "proposals": sum(r["proposals"] for r in rows),
        "executed_after_confirmation": sum(r["executed"] for r in rows),
        "failed_at_confirmation": sum(r["failed"] for r in rows),
        "db_unchanged_before_confirmation": sum(r["unchanged_before_confirmation"] for r in rows),
        "final_db_equal_to_direct": sum(r["final_db_equal"] for r in rows),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "approval_replay.json").write_text(json.dumps({"summary": summary, "rows": rows},
                                                         indent=2))  # fmt: skip
    md = [
        "# Approval replay",
        "",
        "Recorded Phase 6 v3 model outputs (42 tasks) replayed with "
        "direct writes vs proposals confirmed afterwards (`scripts/replay_agents_approval.py`).",
        "",
        "| Metric | Value |",
        "|---|---|",
    ] + [f"| {k} | {v} |" for k, v in summary.items()]
    md += [
        "",
        "| Task | Direct writes | Proposals | Executed | Failed | DB unchanged before "
        "confirmation | Final DB equal |",
        "|---|---|---|---|---|---|---|",
    ]
    md += [f"| {r['id']} | {r['direct_writes']} | {r['proposals']} | {r['executed']} | "
           f"{r['failed']} | {'yes' if r['unchanged_before_confirmation'] else 'NO'} | "
           f"{'yes' if r['final_db_equal'] else 'NO'} |" for r in rows]  # fmt: skip
    (out_dir / "approval_replay.md").write_text("\n".join(md) + "\n")
    print(json.dumps(summary, indent=2))
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
