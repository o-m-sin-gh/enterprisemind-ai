"""End-to-end latency benchmark through the running API, with a per-stage breakdown taken
from the API's own request traces.

    $env:EM_DEMO_PASSWORD = "<demo password>"
    python scripts\\benchmark_api.py --tag local                     # all scenarios
    python scripts\\benchmark_api.py --scenarios search --concurrency 1,4 --requests 40

Scenarios (questions come from the dev split of the retrieval set, never held-out):
  search     POST /api/v1/search (default pipeline: hybrid + rerank), no LLM
  ask        POST /api/v1/ask (intent routing + RAG + LLM)
  agent_hr   POST /api/v1/agent/chat routed to the HR agent (read-only questions)
  smalltalk  POST /api/v1/agent/chat "hello" (intent short-circuit, no retrieval, no LLM)

The employee account runs the requests; the system-admin account reads the traces
(GET /api/v1/ops/traces/{request id}). Writes reports/ops/benchmark_<tag>.{json,md}.
Numbers describe this machine and configuration only.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import httpx

from enterprisemind.config import PROJECT_ROOT
from enterprisemind.evaluation.dataset import load_eval_dataset
from enterprisemind.observability.store import percentile

DATASET = PROJECT_ROOT / "data" / "evaluation" / "retrieval_v1.yaml"
OUT = PROJECT_ROOT / "reports" / "ops"
HR_QUESTIONS = [
    "How many annual leave days do I have left?",
    "What is the status of my leave requests?",
    "How many sick leave days do I have?",
]


def login(client: httpx.Client, user: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"username": user, "password": password})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def requests_for(scenario: str, n: int, questions: list[str]) -> list[tuple[str, dict]]:
    out = []
    for i in range(n):
        q = questions[i % len(questions)]
        if scenario == "search":
            out.append(("/api/v1/search", {"query": q, "top_k": 5}))
        elif scenario == "ask":
            out.append(("/api/v1/ask", {"question": q}))
        elif scenario == "agent_hr":
            out.append(("/api/v1/agent/chat",
                        {"message": HR_QUESTIONS[i % len(HR_QUESTIONS)], "route": "hr_agent"}))  # fmt: skip
        elif scenario == "smalltalk":
            out.append(("/api/v1/agent/chat", {"message": "hello"}))
    return out


def run_one(client, headers, path, body) -> dict:
    t0 = time.perf_counter()
    try:
        r = client.post(path, json=body, headers=headers)
        status, rid = r.status_code, r.headers.get("X-Request-ID")
    except httpx.HTTPError as exc:
        status, rid = None, None
        print(f"  request failed: {type(exc).__name__}", file=sys.stderr)
    return {"wall_ms": (time.perf_counter() - t0) * 1000, "status": status, "request_id": rid}


def dist(xs: list[float]) -> dict:
    return {
        "n": len(xs),
        "p50_ms": percentile(xs, 50),
        "p95_ms": percentile(xs, 95),
        "mean_ms": round(statistics.fmean(xs), 2) if xs else None,
        "max_ms": round(max(xs), 2) if xs else None,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--base-url", default=os.environ.get("EM_API_URL", "http://127.0.0.1:8000"))
    ap.add_argument("--user", default="EMP-010")
    ap.add_argument("--admin", default="EMP-120")
    ap.add_argument("--scenarios", default="smalltalk,search,ask,agent_hr")
    ap.add_argument("--requests", type=int, default=None, help="per scenario and concurrency")
    ap.add_argument("--concurrency", default="1")
    ap.add_argument("--warmup", type=int, default=2, help="untimed requests per scenario")
    ap.add_argument("--timeout", type=float, default=600)
    ap.add_argument("--tag", default="local")
    args = ap.parse_args(argv)
    password = os.environ.get("EM_DEMO_PASSWORD")
    if not password:
        ap.error("set EM_DEMO_PASSWORD (the demo accounts' password)")
    default_n = {"smalltalk": 20, "search": 30, "ask": 6, "agent_hr": 6}
    questions = [q.question for q in load_eval_dataset(DATASET).split("dev") if q.answerable]

    client = httpx.Client(base_url=args.base_url, timeout=args.timeout)
    user_h = login(client, args.user, password)
    admin_h = login(client, args.admin, password)
    report: dict = {
        "tag": args.tag,
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "base_url": args.base_url,
        "machine": {"platform": platform.platform(), "cpu_count": os.cpu_count()},
        "scenarios": {},
    }
    for scenario in args.scenarios.split(","):
        for conc in [int(c) for c in args.concurrency.split(",")]:
            n = args.requests or default_n[scenario]
            for path, body in requests_for(scenario, args.warmup, questions[::-1]):
                run_one(client, user_h, path, body)  # model loading, caches, connections
            reqs = requests_for(scenario, n, questions)
            t0 = time.perf_counter()
            with ThreadPoolExecutor(max_workers=conc) as pool:
                rows = list(pool.map(lambda pb: run_one(client, user_h, *pb), reqs))
            elapsed = time.perf_counter() - t0
            ok = [r for r in rows if r["status"] == 200]
            stages: dict[str, list[float]] = defaultdict(list)
            server, tokens_in, tokens_out, llm_calls, outcomes = [], [], [], [], defaultdict(int)
            for r in ok:
                t = client.get(f"/api/v1/ops/traces/{r['request_id']}", headers=admin_h)
                if t.status_code != 200:
                    continue
                tr = t.json()
                server.append(tr["total_ms"])
                llm_calls.append(tr["llm_calls"])
                if tr["llm_calls"] and not tr["tokens_unknown"]:
                    tokens_in.append(tr["input_tokens"])
                    tokens_out.append(tr["output_tokens"])
                if tr["route"] or tr["outcome"]:
                    outcomes[f"{tr['route']}:{tr['outcome']}"] += 1
                per: dict[str, float] = defaultdict(float)
                for s in tr["spans"]:
                    if s["parent_id"] is None or s["name"] in ("rerank",):
                        per[s["name"]] += s["duration_ms"]
                for k, v in per.items():
                    stages[k].append(v)
            key = f"{scenario}@c{conc}"
            report["scenarios"][key] = {
                "scenario": scenario,
                "concurrency": conc,
                "requests": n,
                "ok": len(ok),
                "errors": {
                    str(r["status"]): sum(x["status"] == r["status"] for x in rows)
                    for r in rows
                    if r["status"] != 200
                },  # fmt: skip
                "throughput_rps": round(len(ok) / elapsed, 3) if elapsed else None,
                "client_wall": dist([r["wall_ms"] for r in ok]),
                "server_total": dist(server),
                "stages": {k: dist(v) for k, v in sorted(stages.items())},
                "llm_calls_mean": round(statistics.fmean(llm_calls), 2) if llm_calls else 0,
                "tokens_in_mean": round(statistics.fmean(tokens_in), 1) if tokens_in else None,
                "tokens_out_mean": round(statistics.fmean(tokens_out), 1) if tokens_out else None,
                "outcomes": dict(outcomes),
            }
            s = report["scenarios"][key]
            print(f"{key:16} ok={s['ok']}/{n} p50={s['client_wall']['p50_ms']} ms "
                  f"p95={s['client_wall']['p95_ms']} ms rps={s['throughput_rps']}", flush=True)  # fmt: skip

    OUT.mkdir(parents=True, exist_ok=True)
    name = f"benchmark_{args.tag}"
    (OUT / f"{name}.json").write_text(json.dumps(report, indent=2), "utf-8")
    (OUT / f"{name}.md").write_text(_markdown(report), "utf-8")
    print(f"report: {OUT / (name + '.md')}")
    return 0


def _ms(v) -> str:
    return "–" if v is None else (f"{v / 1000:.1f} s" if v >= 1000 else f"{v:.0f} ms")


def _markdown(r: dict) -> str:
    lines = [
        f"# API latency benchmark: {r['tag']}",
        "",
        f"Run {r['run_at']} against {r['base_url']} on {r['machine']['platform']} "
        f"({r['machine']['cpu_count']} CPUs). Client wall time includes HTTP; server total comes "
        "from the request trace. Numbers describe this machine and configuration only.",
        "",
        "| Scenario | Conc. | OK | Client p50 | Client p95 | Server p50 | Req/s | LLM calls | Tokens in/out (mean) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]  # fmt: skip
    for s in r["scenarios"].values():
        tok = (f"{s['tokens_in_mean']} / {s['tokens_out_mean']}"
               if s["tokens_in_mean"] is not None else "–")  # fmt: skip
        lines.append(
            f"| {s['scenario']} | {s['concurrency']} | {s['ok']}/{s['requests']} | "
            f"{_ms(s['client_wall']['p50_ms'])} | {_ms(s['client_wall']['p95_ms'])} | "
            f"{_ms(s['server_total']['p50_ms'])} | {s['throughput_rps']} | {s['llm_calls_mean']} | {tok} |"
        )
    lines += ["", "## Where the time goes (server spans, p50 / p95)", ""]
    for key, s in r["scenarios"].items():
        parts = [f"{k} {_ms(v['p50_ms'])} / {_ms(v['p95_ms'])}" for k, v in s["stages"].items()]
        lines.append(f"- **{key}**: " + ("; ".join(parts) or "no spans") +
                     (f". Outcomes: {s['outcomes']}" if s["outcomes"] else ""))  # fmt: skip
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
