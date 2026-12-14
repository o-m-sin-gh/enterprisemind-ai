"""Lightweight request tracing.

One *trace* per API request (its id is the request id), holding a flat list of *spans*:
retrieval, reranking, intent, each LLM call and each agent tool call. Spans carry timings and
counts only, never message or document text, so traces are safe to keep and to show to an
operator.

Attribute names for LLM calls follow the OpenTelemetry GenAI semantic conventions
(``gen_ai.request.model``, ``gen_ai.usage.input_tokens`` ...), so the same data could be sent
to an OTel collector or Langfuse later without renaming anything.

With no active trace (scripts, tests, the MCP server) every call here is a cheap no-op.
"""

from __future__ import annotations

import contextvars
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

_current: contextvars.ContextVar[Trace | None] = contextvars.ContextVar("em_trace", default=None)
_parent: contextvars.ContextVar[str | None] = contextvars.ContextVar("em_span", default=None)

MAX_SPANS = 200  # a runaway loop cannot grow a trace without bound


@dataclass
class Span:
    id: str
    name: str
    parent_id: str | None
    start_ms: float  # offset from the trace start
    duration_ms: float = 0.0
    status: str = "ok"  # ok | error
    attrs: dict[str, Any] = field(default_factory=dict)

    def set(self, **attrs: Any) -> None:
        self.attrs.update({k: v for k, v in attrs.items() if v is not None})

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "parent_id": self.parent_id,
            "start_ms": round(self.start_ms, 2),
            "duration_ms": round(self.duration_ms, 2),
            "status": self.status,
            "attrs": self.attrs,
        }


@dataclass
class Trace:
    id: str
    t0: float = field(default_factory=time.perf_counter)
    spans: list[Span] = field(default_factory=list)
    attrs: dict[str, Any] = field(default_factory=dict)
    dropped: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def add(self, span: Span) -> bool:
        with self._lock:
            if len(self.spans) >= MAX_SPANS:
                self.dropped += 1
                return False
            self.spans.append(span)
            return True

    # ---- aggregates stored as columns, so dashboards need no JSON parsing
    def llm_totals(self) -> dict[str, Any]:
        calls = [s for s in self.spans if s.name == "llm.generate"]
        tin = [s.attrs.get("gen_ai.usage.input_tokens") for s in calls]
        tout = [s.attrs.get("gen_ai.usage.output_tokens") for s in calls]
        return {
            "llm_calls": len(calls),
            "llm_ms": round(sum(s.duration_ms for s in calls), 2),
            "input_tokens": sum(t for t in tin if isinstance(t, int)) if calls else 0,
            "output_tokens": sum(t for t in tout if isinstance(t, int)) if calls else 0,
            "tokens_unknown": any(not isinstance(t, int) for t in tin + tout),
        }

    def span_dicts(self) -> list[dict[str, Any]]:
        with self._lock:
            return [s.to_dict() for s in self.spans]


def current() -> Trace | None:
    return _current.get()


@contextmanager
def start_trace(trace_id: str | None = None) -> Iterator[Trace]:
    trace = Trace(trace_id or uuid.uuid4().hex)
    token = _current.set(trace)
    ptoken = _parent.set(None)
    try:
        yield trace
    finally:
        _parent.reset(ptoken)
        _current.reset(token)


def annotate(**attrs: Any) -> None:
    """Attach request-level attributes (route, status, abstained ...) to the current trace."""
    trace = _current.get()
    if trace is not None:
        trace.attrs.update({k: v for k, v in attrs.items() if v is not None})


class _NullSpan:
    def set(self, **attrs: Any) -> None:
        pass


NULL_SPAN = _NullSpan()


@contextmanager
def span(name: str, **attrs: Any) -> Iterator[Span | _NullSpan]:
    """Time a block. Exceptions mark the span as an error (type name only) and propagate."""
    trace = _current.get()
    if trace is None:
        yield NULL_SPAN
        return
    s = Span(uuid.uuid4().hex[:16], name, _parent.get(), (time.perf_counter() - trace.t0) * 1000)
    s.set(**attrs)
    recorded = trace.add(s)
    token = _parent.set(s.id) if recorded else None
    start = time.perf_counter()
    try:
        yield s
    except BaseException as exc:
        s.status = "error"
        s.attrs["error.type"] = type(exc).__name__
        raise
    finally:
        s.duration_ms = (time.perf_counter() - start) * 1000
        if token is not None:
            _parent.reset(token)


def traced_search(retriever, query: str, top_k: int, index_name=None, filters=None):
    """Run ``retriever.search`` inside a ``retrieval`` span: method, hit count and the
    retriever's own stage timings (embed, keyword, fusion, rerank ...). The query text is not
    recorded."""
    with span("retrieval", method=getattr(retriever, "method", None), top_k=top_k) as s:
        res = retriever.search(query, top_k, index_name, filters)
        s.set(
            method=res.method,
            hits=len(res.hits),
            top_score=round(res.hits[0].score, 4) if res.hits else None,
            **{f"stage.{k}": v for k, v in res.timings_ms.items()},
        )
        return res
