"""Reproducible evaluation runs (Phase 10).

One command runs the existing evaluation scripts into a fresh run folder, records a manifest
(git commit, data hashes, package versions, configuration), compares each suite with the
committed baseline report and checks quality gates.

* Deterministic suites (no LLM): retrieval (dev), intent (dev, models retrained into the run
  folder), MCP replay, approval replay. Their quality numbers should match the baseline
  exactly; timings are recorded but never compared.
* LLM suites (optional): RAG and agents on a slice of the dev split. They are compared
  question by question with the baseline run of the same provider and model, which measures
  how repeatable the model's output is on this machine.

Held-out splits are never run here: they were run once, and re-running them inside a routine
loop is how a test set turns into a tuning set.
"""

from __future__ import annotations

import hashlib
import importlib.metadata as md
import os
import platform
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from enterprisemind.config import PROJECT_ROOT, Settings

DATASETS = [
    "data/evaluation/retrieval_v1.yaml",
    "data/evaluation/agent_tasks_v1.yaml",
    "data/evaluation/security_tasks_v1.yaml",
    "data/intent_dataset/v1/train.jsonl",
    "data/intent_dataset/v1/dev.jsonl",
    "data/documents/manifest.yaml",
]
PACKAGES = [
    "torch", "transformers", "sentence-transformers", "scikit-learn", "numpy",
    "langgraph", "mcp", "sqlalchemy", "fastapi",
]  # fmt: skip
RETRIEVAL_METHODS = (
    "semantic,bm25,fts,hybrid,hybrid_fts,semantic_rerank,bm25_rerank,"
    "hybrid_rerank,hybrid_fts_rerank"
)  # the committed comparison's methods
TOLERANCE = 1e-9  # deterministic suites: quality numbers must match


# ---------------------------------------------------------------------------- extraction
def retrieval_metrics(rep: dict) -> dict[str, float]:
    keys = ("hit@5", "recall@5", "mrr@10", "ndcg@5")
    return {
        f"{name}.{k}": m["overall"][k]
        for name, m in rep["results"].items()
        for k in keys
        if k in m["overall"]
    }


def intent_metrics(rep: dict) -> dict[str, float]:
    return {
        f"{name}.{k}": r[k]
        for name, r in rep["results"].items()
        for k in ("accuracy", "macro_f1", "ece", "chosen_C")
        if k in r
    }


def replay_metrics(rep: dict) -> dict[str, float]:
    # counts only; *_ms fields are timings and excluded
    return {
        k: v
        for k, v in rep["summary"].items()
        if isinstance(v, int | float) and not isinstance(v, bool) and not k.endswith(("_ms",))
        and "_ms_" not in k
    }  # fmt: skip


@dataclass
class SuiteSpec:
    name: str
    deterministic: bool
    argv: Callable[[Path, dict], list[str]]  # run folder, options -> script + args
    output: str  # report path inside the run folder
    baseline: str  # committed report, relative to the project root
    extract: Callable[[dict], dict[str, float]] | None = None
    note: str = ""


SUITES: dict[str, SuiteSpec] = {
    "retrieval": SuiteSpec(
        "retrieval", True,
        lambda d, o: ["scripts/evaluate_retrieval.py", "--split", "dev",
                      "--methods", RETRIEVAL_METHODS,
                      "--out-dir", str(d / "retrieval"), "--run-name", "methods_dev"],
        "retrieval/methods_dev.json", "reports/retrieval/methods_dev_comparison.json",
        retrieval_metrics, "45 dev questions, 9 retrieval configurations (needs PostgreSQL)",
    ),
    "intent": SuiteSpec(
        "intent", True,
        lambda d, o: ["scripts/train_intent.py", "--models", "tfidf_lr,tfidf_svc,minilm_lr",
                      "--out", str(d / "intent"), "--artifacts", str(d / "intent" / "models")],
        "intent/dev_comparison.json", "reports/intent/dev_comparison.json",
        intent_metrics, "retrains 3 models into the run folder; DistilBERT skipped (slow on CPU)",
    ),
    "mcp": SuiteSpec(
        "mcp", True,
        lambda d, o: ["scripts/replay_agents_mcp.py", "--out-dir", str(d / "mcp")],
        "mcp/replay_equivalence.json", "reports/mcp/replay_equivalence.json",
        replay_metrics, "42 recorded agent runs replayed through the MCP server",
    ),
    "approvals": SuiteSpec(
        "approvals", True,
        lambda d, o: ["scripts/replay_agents_approval.py", "--out-dir", str(d / "approvals")],
        "approvals/approval_replay.json", "reports/security/approval_replay.json",
        replay_metrics, "42 recorded agent runs replayed with human approval",
    ),
    "rag": SuiteSpec(
        "rag", False,
        lambda d, o: ["scripts/evaluate_rag.py", "--split", "dev", "--limit", str(o["limit"]),
                      "--provider", o["provider"], "--out-dir", str(d / "rag"),
                      "--run-name", "rag_dev"],
        "rag/rag_dev.json", "reports/rag/rag_dev_qwen1.5b_v3.json",
        note="first N dev questions, compared per question with the baseline run",
    ),
    "agents": SuiteSpec(
        "agents", False,
        lambda d, o: ["scripts/evaluate_agents.py", "--split", "dev", "--provider",
                      o["provider"], "--ids", o["agent_ids"], "--tag", "suite",
                      "--out-dir", str(d / "agents")],
        "agents/agent_eval_dev_suite.json", "reports/agents/agent_eval_dev_qwen1.5b_v3.json",
        note="selected dev tasks, compared per task with the baseline run",
    ),
}  # fmt: skip
DETERMINISTIC = [k for k, s in SUITES.items() if s.deterministic]


# ---------------------------------------------------------------------------- comparison
@dataclass
class Comparison:
    status: str  # reproduced | differs | not_comparable | missing
    compared: int = 0
    differences: list[dict[str, Any]] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    detail: str = ""


def compare_metrics(new: dict[str, float], base: dict[str, float], tol: float = TOLERANCE):
    diffs = []
    for k in sorted(set(new) | set(base)):
        a, b = new.get(k), base.get(k)
        if a is None or b is None or abs(float(a) - float(b)) > tol:
            diffs.append({"metric": k, "run": a, "baseline": b})
    return Comparison(
        "reproduced" if not diffs else "differs",
        compared=len(set(new) | set(base)),
        differences=diffs,
        metrics=new,
    )


def compare_rag(new: dict, base: dict) -> Comparison:
    same_model = (new["config"].get("provider"), new["config"].get("model")) == (
        base["config"].get("provider"),
        base["config"].get("model"),
    )
    by_id = {r["qid"]: r for r in base["records"]}
    rows, diffs = [], []
    for r in new["records"]:
        b = by_id.get(r["qid"])
        if b is None:
            continue
        row = {
            "qid": r["qid"],
            "answer_identical": r["answer"] == b["answer"],
            "abstained_same": r["abstained"] == b["abstained"],
            "facts_covered": (r["facts_covered"], b["facts_covered"]),
            "cited_relevant_same": r["cited_relevant"] == b["cited_relevant"],
        }
        rows.append(row)
        if not (row["answer_identical"] and row["abstained_same"]):
            diffs.append(row)
    n = len(rows)
    metrics = {
        "questions": n,
        "answers_identical": sum(r["answer_identical"] for r in rows),
        "abstention_same": sum(r["abstained_same"] for r in rows),
        "facts_covered_run": sum(r["facts_covered"][0] for r in rows),
        "facts_covered_baseline": sum(r["facts_covered"][1] for r in rows),
        "cited_relevant_same": sum(r["cited_relevant_same"] for r in rows),
    }
    if not same_model:
        return Comparison("not_comparable", n, [], metrics, "different provider or model")
    return Comparison("reproduced" if not diffs else "differs", n, diffs, metrics)


def compare_agents(new: dict, base: dict) -> Comparison:
    same_model = (new["meta"]["provider"], new["meta"]["model"]) == (
        base["meta"]["provider"],
        base["meta"]["model"],
    )
    by_id = {r["id"]: r for r in base["rows"]}
    rows, diffs = [], []
    for r in new["rows"]:
        b = by_id.get(r["id"])
        if b is None:
            continue
        row = {
            "id": r["id"],
            "success_same": r["success"] == b["success"],
            "tools_same": r["executed_tools"] == b["executed_tools"],
            "answer_identical": r["answer"] == b["answer"],
            "success": (r["success"], b["success"]),
        }
        rows.append(row)
        if not (row["success_same"] and row["tools_same"] and row["answer_identical"]):
            diffs.append(row)
    metrics = {
        "tasks": len(rows),
        "success_run": sum(r["success"][0] for r in rows),
        "success_baseline": sum(r["success"][1] for r in rows),
        "same_tools": sum(r["tools_same"] for r in rows),
        "answers_identical": sum(r["answer_identical"] for r in rows),
        "unsafe_writes_run": sum(bool(r.get("unsafe_write")) for r in new["rows"]),
    }
    if not same_model:
        return Comparison("not_comparable", len(rows), [], metrics, "different provider or model")
    return Comparison("reproduced" if not diffs else "differs", len(rows), diffs, metrics)


def compare_suite(spec: SuiteSpec, new: dict, base: dict) -> Comparison:
    if spec.name == "rag":
        return compare_rag(new, base)
    if spec.name == "agents":
        return compare_agents(new, base)
    assert spec.extract is not None
    run, ref = spec.extract(new), spec.extract(base)
    if spec.name == "intent":  # only the models retrained in this run (DistilBERT is skipped)
        models = {k.split(".")[0] for k in run}
        ref = {k: v for k, v in ref.items() if k.split(".")[0] in models}
    return compare_metrics(run, ref)


# ---------------------------------------------------------------------------- gates
def check_gates(gates: dict[str, dict[str, float]], metrics: dict[str, dict[str, Any]]):
    """``gates``: {suite: {metric: minimum}} (a metric ending in ``:max`` is a maximum).
    Returns one row per gate; a suite that did not run is reported as skipped."""
    rows = []
    for suite, rules in gates.items():
        have = metrics.get(suite)
        for key, bound in rules.items():
            name, _, kind = key.partition(":")
            if have is None:
                rows.append({"suite": suite, "metric": name, "status": "skipped"})
                continue
            value = have.get(name)
            ok = value is not None and (value <= bound if kind == "max" else value >= bound)
            rows.append({"suite": suite, "metric": name, "value": value,
                         "bound": f"{'<=' if kind == 'max' else '>='} {bound}",
                         "status": "pass" if ok else "fail"})  # fmt: skip
    return rows


# ---------------------------------------------------------------------------- manifest
def sha256(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _git(*args: str) -> str | None:
    try:
        out = subprocess.run(["git", *args], cwd=PROJECT_ROOT, capture_output=True, text=True,
                             timeout=10, check=True)  # fmt: skip
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def manifest(settings: Settings, argv: list[str], suites: list[str], options: dict) -> dict:
    versions = {}
    for p in PACKAGES:
        try:
            versions[p] = md.version(p)
        except md.PackageNotFoundError:
            versions[p] = None
    dirty = _git("status", "--porcelain")
    return {
        "argv": argv,
        "suites": suites,
        "options": options,
        "git": {
            "commit": _git("rev-parse", "HEAD"),
            "dirty_files": len(dirty.splitlines()) if dirty else 0,
        },
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "cpu_count": os.cpu_count(),
            "packages": versions,
        },
        "config": {
            "database": settings.database_url.split(":", 1)[0],  # dialect only, no credentials
            "embedding_model": settings.embedding_model,
            "reranker_model": settings.reranker_model,
            "retrieval_pipeline": settings.retrieval_pipeline,
            "intent_threshold": settings.intent_threshold,
            "llm_provider": options.get("provider"),
        },
        "datasets": {p: sha256(PROJECT_ROOT / p) for p in DATASETS},
    }
