"""Persist traces and compute operational metrics from them."""

from __future__ import annotations

import logging
import math
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select

from enterprisemind.db.ops_models import RequestTrace
from enterprisemind.db.session import session_scope
from enterprisemind.observability.tracing import Trace

logger = logging.getLogger("enterprisemind.ops")

SUMMARY_COLUMNS = (
    "id", "ts", "method", "endpoint", "status_code", "employee_id", "role", "total_ms",
    "llm_calls", "llm_ms", "input_tokens", "output_tokens", "tokens_unknown", "llm_provider",
    "llm_model", "route", "outcome", "error_code",
)  # fmt: skip


def percentile(values: list[float], q: float) -> float | None:
    """Nearest-rank percentile (q in 0..100); None for no data."""
    if not values:
        return None
    xs = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(xs)))
    return round(xs[rank - 1], 2)


def _dist(values: list[float]) -> dict[str, Any]:
    return {
        "count": len(values),
        "p50_ms": percentile(values, 50),
        "p95_ms": percentile(values, 95),
        "max_ms": round(max(values), 2) if values else None,
    }


class TraceStore:
    def __init__(self, session_factory):
        self.sf = session_factory

    def save(
        self,
        trace: Trace,
        *,
        method: str,
        endpoint: str,
        status_code: int,
        total_ms: float,
        employee_id: str | None = None,
        role: str | None = None,
    ) -> None:
        """Never raises: losing a trace must not fail the user's request."""
        llm = trace.llm_totals()
        first = next((s for s in trace.spans if s.name == "llm.generate"), None)
        attrs = dict(trace.attrs)
        if trace.dropped:
            attrs["spans_dropped"] = trace.dropped
        try:
            with session_scope(self.sf) as s:
                s.add(
                    RequestTrace(
                        id=trace.id,
                        method=method,
                        endpoint=endpoint[:128],
                        status_code=status_code,
                        employee_id=employee_id,
                        role=role,
                        total_ms=round(total_ms, 2),
                        llm_provider=first.attrs.get("gen_ai.provider.name") if first else None,
                        llm_model=first.attrs.get("gen_ai.request.model") if first else None,
                        route=_str(attrs.pop("route", None), 32),
                        outcome=_str(attrs.pop("outcome", None), 32),
                        error_code=_str(attrs.pop("error_code", None), 48),
                        attrs=attrs,
                        spans=trace.span_dicts(),
                        **llm,
                    )
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("trace not stored", extra={"fields": {"error": type(exc).__name__}})

    # ------------------------------------------------------------------ reading
    def list(
        self,
        *,
        limit: int = 50,
        since: datetime | None = None,
        endpoint: str | None = None,
        only_errors: bool = False,
    ) -> list[dict[str, Any]]:
        with session_scope(self.sf) as s:
            q = select(RequestTrace).order_by(RequestTrace.ts.desc()).limit(limit)
            if since is not None:
                q = q.where(RequestTrace.ts >= since)
            if endpoint:
                q = q.where(RequestTrace.endpoint == endpoint)
            if only_errors:
                q = q.where(RequestTrace.status_code >= 500)
            return [{c: getattr(r, c) for c in SUMMARY_COLUMNS} for r in s.scalars(q)]

    def get(self, trace_id: str) -> dict[str, Any] | None:
        with session_scope(self.sf) as s:
            r = s.get(RequestTrace, trace_id)
            if r is None:
                return None
            return {
                **{c: getattr(r, c) for c in SUMMARY_COLUMNS},
                "attrs": r.attrs,
                "spans": r.spans,
            }

    def prune(self, older_than_days: int) -> int:
        cutoff = datetime.now(UTC) - timedelta(days=older_than_days)
        with session_scope(self.sf) as s:
            return s.execute(delete(RequestTrace).where(RequestTrace.ts < cutoff)).rowcount or 0

    # ------------------------------------------------------------------ metrics
    def metrics(self, since: datetime) -> dict[str, Any]:
        """Aggregates over traces since ``since``. Computed in Python: fine for a demo-sized
        table; a production system would pre-aggregate or use a metrics backend."""
        with session_scope(self.sf) as s:
            rows = list(s.scalars(select(RequestTrace).where(RequestTrace.ts >= since)))
            data = [({c: getattr(r, c) for c in SUMMARY_COLUMNS}, r.spans or []) for r in rows]

        by_endpoint: dict[str, list[dict]] = defaultdict(list)
        for row, _ in data:
            by_endpoint[f"{row['method']} {row['endpoint']}"].append(row)
        endpoints = []
        for name, rs in sorted(by_endpoint.items(), key=lambda kv: -len(kv[1])):
            endpoints.append(
                {
                    "endpoint": name,
                    **_dist([r["total_ms"] for r in rs]),
                    "errors_5xx": sum(r["status_code"] >= 500 for r in rs),
                    "client_errors_4xx": sum(400 <= r["status_code"] < 500 for r in rs),
                }
            )

        stages: dict[str, list[float]] = defaultdict(list)
        stage_errors: Counter[str] = Counter()
        llm_models: dict[tuple, dict[str, Any]] = {}
        for _, spans in data:
            for sp in spans:
                stages[sp["name"]].append(sp["duration_ms"])
                if sp.get("status") == "error":
                    stage_errors[sp["name"]] += 1
                if sp["name"] == "llm.generate":
                    a = sp.get("attrs", {})
                    key = (a.get("gen_ai.provider.name"), a.get("gen_ai.request.model"))
                    m = llm_models.setdefault(
                        key, {"calls": 0, "errors": 0, "input_tokens": 0, "output_tokens": 0,
                              "calls_without_usage": 0, "_ms": []},
                    )  # fmt: skip
                    m["calls"] += 1
                    m["_ms"].append(sp["duration_ms"])
                    if sp.get("status") == "error":
                        m["errors"] += 1
                    tin = a.get("gen_ai.usage.input_tokens")
                    tout = a.get("gen_ai.usage.output_tokens")
                    if isinstance(tin, int) and isinstance(tout, int):
                        m["input_tokens"] += tin
                        m["output_tokens"] += tout
                    elif sp.get("status") != "error":
                        m["calls_without_usage"] += 1
        llm = []
        for (provider, model), m in llm_models.items():
            ms = m.pop("_ms")
            with_usage = m["calls"] - m["errors"] - m["calls_without_usage"]
            llm.append(
                {
                    "provider": provider,
                    "model": model,
                    **m,
                    "avg_input_tokens": round(m["input_tokens"] / with_usage, 1)
                    if with_usage
                    else None,
                    "avg_output_tokens": round(m["output_tokens"] / with_usage, 1)
                    if with_usage
                    else None,
                    "latency": _dist(ms),
                }
            )

        outcomes: dict[str, Counter[str]] = defaultdict(Counter)
        for row, _ in data:
            if row["route"] or row["outcome"]:
                outcomes[row["route"] or "unknown"][row["outcome"] or "unknown"] += 1

        n = len(data)
        return {
            "since": since.isoformat(),
            "requests": n,
            "errors_5xx": sum(r["status_code"] >= 500 for r, _ in data),
            "error_rate_5xx": round(sum(r["status_code"] >= 500 for r, _ in data) / n, 4)
            if n
            else None,
            "endpoints": endpoints,
            "stages": [
                {"stage": k, **_dist(v), "errors": stage_errors[k]}
                for k, v in sorted(stages.items(), key=lambda kv: -sum(kv[1]))
            ],
            "llm": llm,
            "outcomes": {route: dict(c) for route, c in sorted(outcomes.items())},
            "hourly": _hourly(data),
        }


def _hourly(data) -> list[dict[str, Any]]:
    buckets: dict[str, list[float]] = defaultdict(list)
    tokens: Counter[str] = Counter()
    for row, _ in data:
        ts = row["ts"]
        if ts.tzinfo is None:  # SQLite returns naive datetimes
            ts = ts.replace(tzinfo=UTC)
        key = ts.astimezone(UTC).strftime("%Y-%m-%dT%H:00Z")
        buckets[key].append(row["total_ms"])
        tokens[key] += row["input_tokens"] + row["output_tokens"]
    return [
        {"hour": k, "requests": len(v), "p95_ms": percentile(v, 95), "tokens": tokens[k]}
        for k, v in sorted(buckets.items())
    ]


def _str(v: Any, n: int) -> str | None:
    return None if v is None else str(v)[:n]
