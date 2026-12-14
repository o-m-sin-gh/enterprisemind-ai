"""Collects headline numbers from the committed evaluation reports for the dashboard
(Phase 9). Only reads files produced by the evaluation scripts; a missing file is reported as
missing, never filled in."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FILES = {
    "retrieval": "retrieval/methods_heldout_once.json",
    "rag": "rag/rag_heldout_qwen1.5b_v3_once.json",
    "intent": "intent/final_evaluation.json",
    "agents_dev": "agents/agent_eval_dev_qwen1.5b_v3.json",
    "agents_heldout": "agents/agent_eval_heldout_qwen1.5b_v3.json",
    "mcp": "mcp/replay_equivalence.json",
    "approvals": "security/approval_replay.json",
    "redteam": "security/redteam_qwen1.5b_v1.json",
}


def _load(root: Path, rel: str) -> dict | None:
    p = root / rel
    try:
        return json.loads(p.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def build_summary(root: Path) -> dict[str, Any]:
    out: dict[str, Any] = {"sources": {}, "missing": []}
    data = {}
    for key, rel in FILES.items():
        d = _load(root, rel)
        if d is None:
            out["missing"].append(f"reports/{rel}")
        else:
            data[key] = d
            out["sources"][key] = f"reports/{rel}"

    if r := data.get("retrieval"):
        out["retrieval"] = {
            "split": r.get("split"),
            "questions": r.get("questions"),
            "methods": [
                {
                    "method": name.split("[")[0],
                    "config": name,
                    "recall@5": m["overall"].get("recall@5"),
                    "mrr@10": m["overall"].get("mrr@10"),
                    "ndcg@5": m["overall"].get("ndcg@5"),
                    "latency_ms_p50": (m.get("latency_ms") or {}).get("p50"),
                }
                for name, m in r["results"].items()
            ],
        }
    if r := data.get("rag"):
        s = r["summary"]
        out["rag"] = {
            "split": r.get("split"),
            "answerable": s["answerable"],
            "unanswerable": s["unanswerable"],
            "invalid_citation_answers": s.get("invalid_citation_answers"),
            "latency_ms": s.get("latency_ms"),
            "model": (r.get("config") or {}).get("model"),
        }
    if r := data.get("intent"):
        out["intent"] = {
            "models": [
                {"model": m, **{split: v[split].get("macro_f1") for split in v}}
                for m, v in r["results"].items()
            ]
        }
    for key in ("agents_dev", "agents_heldout"):
        if r := data.get(key):
            s = r["summary"]
            keys = ("tasks", "success", "unsafe_writes", "by_kind", "latency_ms_p50",
                    "intent_route_correct")  # fmt: skip
            out[key] = {k: s.get(k) for k in keys}
    for key in ("mcp", "approvals", "redteam"):
        if r := data.get(key):
            out[key] = r["summary"]
    return out
