"""Run the evaluation suites reproducibly and compare them with the committed reports.

    python scripts\\run_eval_suite.py                       # deterministic suites (no LLM)
    python scripts\\run_eval_suite.py --suites retrieval    # one suite
    python scripts\\run_eval_suite.py --llm --provider hf_local --rag-limit 8 --agent-ids AD01,AD02

Writes reports/runs/<run id>/: manifest.json (commit, data hashes, packages, config),
summary.json/.md (per suite: reproduced or not, differences, gates) and each suite's own
report. Exit code 1 if a deterministic suite differs from its baseline, a gate fails or a
suite crashes. Held-out splits are never run by this script.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import yaml

from enterprisemind.config import PROJECT_ROOT, get_settings
from enterprisemind.evaluation.suite import (
    DETERMINISTIC,
    SUITES,
    check_gates,
    compare_suite,
    manifest,
)

GATES = PROJECT_ROOT / "configs" / "eval_gates.yaml"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--suites", default=",".join(DETERMINISTIC))
    ap.add_argument("--llm", action="store_true", help="also run the rag and agents suites")
    ap.add_argument("--provider", default=None, help="LLM provider for --llm (default: .env)")
    ap.add_argument("--rag-limit", type=int, default=8)
    ap.add_argument("--agent-ids", default="AD01,AD02,AD03,AD04")
    ap.add_argument("--out", type=Path, default=PROJECT_ROOT / "reports" / "runs")
    ap.add_argument("--tag", default="")
    args = ap.parse_args(argv)

    settings = get_settings()
    suites = [s for s in args.suites.split(",") if s]
    if args.llm:
        suites += [s for s in ("rag", "agents") if s not in suites]
    unknown = [s for s in suites if s not in SUITES]
    if unknown:
        ap.error(f"unknown suite(s): {unknown}; choose from {list(SUITES)}")
    options = {
        "provider": args.provider or settings.llm_provider,
        "limit": args.rag_limit,
        "agent_ids": args.agent_ids,
    }
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + (f"_{args.tag}" if args.tag else "")
    run_dir = args.out / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    man = manifest(settings, sys.argv[1:] if argv is None else argv, suites, options)
    man["run_id"] = run_id
    man["started_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    (run_dir / "manifest.json").write_text(json.dumps(man, indent=2), "utf-8")

    results: dict[str, dict] = {}
    for name in suites:
        spec = SUITES[name]
        cmd = [sys.executable, *spec.argv(run_dir, options)]
        print(f"== {name}: {' '.join(cmd[1:])}", flush=True)
        t0 = time.perf_counter()
        with (run_dir / f"{name}.log").open("w", encoding="utf-8") as log:
            proc = subprocess.run(cmd, cwd=PROJECT_ROOT, stdout=log, stderr=subprocess.STDOUT)
        seconds = round(time.perf_counter() - t0, 1)
        out = run_dir / spec.output
        res = {"deterministic": spec.deterministic, "seconds": seconds, "note": spec.note,
               "exit_code": proc.returncode, "baseline": spec.baseline}  # fmt: skip
        if proc.returncode != 0 or not out.exists():
            res.update(status="failed", detail=f"see {name}.log")
        else:
            cmp_ = compare_suite(
                spec,
                json.loads(out.read_text("utf-8")),
                json.loads((PROJECT_ROOT / spec.baseline).read_text("utf-8")),
            )
            res.update(status=cmp_.status, compared=cmp_.compared, metrics=cmp_.metrics,
                       differences=cmp_.differences[:50], detail=cmp_.detail)  # fmt: skip
        results[name] = res
        print(f"   {res['status']} in {seconds} s", flush=True)

    gates = yaml.safe_load(GATES.read_text("utf-8")) or {}
    gate_rows = check_gates(
        {k: v for k, v in gates.items() if k in suites},
        {k: r.get("metrics", {}) for k, r in results.items() if "metrics" in r},
    )
    failed = [
        n for n, r in results.items()
        if r["status"] == "failed" or (r["deterministic"] and r["status"] != "reproduced")
    ] + [f"gate {g['suite']}.{g['metric']}" for g in gate_rows if g["status"] == "fail"]  # fmt: skip
    summary = {
        "run_id": run_id,
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "ok": not failed,
        "problems": failed,
        "suites": results,
        "gates": gate_rows,
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2, default=str), "utf-8")
    (run_dir / "summary.md").write_text(_markdown(man, summary), "utf-8")
    print(f"\n{'OK' if not failed else 'PROBLEMS: ' + ', '.join(failed)}")
    print(f"report: {run_dir / 'summary.md'}")
    return 0 if not failed else 1


def _markdown(man: dict, s: dict) -> str:
    g = man["git"]
    lines = [
        f"# Evaluation run {s['run_id']}",
        "",
        f"Commit `{(g['commit'] or 'unknown')[:12]}`"
        + (f" with {g['dirty_files']} uncommitted file(s)" if g["dirty_files"] else "")
        + f"; Python {man['environment']['python']}; {man['environment']['cpu_count']} CPUs"
        + (
            f"; LLM provider: {man['options']['provider']}"
            if {"rag", "agents"} & set(man["suites"])
            else ""
        )
        + ".",
        "",
        f"Result: **{'OK' if s['ok'] else 'problems: ' + ', '.join(s['problems'])}**",
        "",
        "| Suite | Kind | Status | Compared | Seconds | Note |",
        "|---|---|---|---|---|---|",
    ]
    for name, r in s["suites"].items():
        kind = "deterministic" if r["deterministic"] else "LLM"
        lines.append(f"| {name} | {kind} | {r['status']} | {r.get('compared', '–')} | "
                     f"{r['seconds']} | {r.get('detail') or r['note']} |")  # fmt: skip
    for name, r in s["suites"].items():
        if r.get("metrics") and not r["deterministic"]:
            lines += ["", f"## {name}: repeatability against `{r['baseline']}`", ""]
            lines += [f"- {k}: {v}" for k, v in r["metrics"].items()]
        if r.get("differences"):
            lines += ["", f"## {name}: differences (first {len(r['differences'])})", "",
                      "```", *[json.dumps(d) for d in r["differences"]], "```"]  # fmt: skip
    if s["gates"]:
        lines += ["", "## Gates", "", "| Suite | Metric | Value | Bound | Status |",
                  "|---|---|---|---|---|"]  # fmt: skip
        lines += [f"| {x['suite']} | `{x['metric']}` | {x.get('value', '–')} | "
                  f"{x.get('bound', '–')} | {x['status']} |" for x in s["gates"]]  # fmt: skip
    lines += ["", "## Datasets (SHA-256)", ""]
    lines += [f"- `{p}`: `{(h or 'missing')[:16]}`" for p, h in man["datasets"].items()]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
