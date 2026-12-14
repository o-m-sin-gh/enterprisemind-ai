"""Phase 10: request tracing, the trace store and the ops API."""

import json

import pytest
from fastapi.testclient import TestClient

from enterprisemind.ingestion.chunker import ChunkingConfig
from enterprisemind.ingestion.pipeline import IngestionService
from enterprisemind.llm.base import ChatMessage, LLMError, LLMResponse
from enterprisemind.observability import tracing
from enterprisemind.observability.llm import TracedLLM, traced
from enterprisemind.observability.store import TraceStore, percentile
from enterprisemind.observability.tracing import annotate, span, start_trace

MD = b"# IT FAQ\n\n## Wi-Fi\n\nConnect to the Orbitra-Corp wireless network.\n"
SECRET_QUESTION = "Which wireless network do I use for project zebra-quartz?"


class FakeLLM:
    provider, model = "fake", "fake-1"

    def generate(self, messages, *, max_tokens, temperature):
        return LLMResponse("Use the Orbitra-Corp network [S1].", "fake", "fake-1", 50, 8, 3.0)


class FailingLLM:
    provider, model = "fake", "fake-err"

    def generate(self, messages, *, max_tokens, temperature):
        raise LLMError("provider down")


def test_spans_are_noops_without_a_trace():
    with span("x", a=1) as s:
        s.set(b=2)
    assert tracing.current() is None


def test_nested_spans_errors_and_cap():
    with start_trace("t-1") as t:
        with span("outer") as o, span("inner"):
            pass
        with pytest.raises(ValueError), span("boom"):
            raise ValueError("secret detail")
        for _ in range(tracing.MAX_SPANS + 5):
            with span("loop"):
                pass
    inner = next(s for s in t.spans if s.name == "inner")
    assert inner.parent_id == o.id and o.parent_id is None
    boom = next(s for s in t.spans if s.name == "boom")
    assert boom.status == "error" and boom.attrs == {"error.type": "ValueError"}
    assert len(t.spans) == tracing.MAX_SPANS and t.dropped == 8


def test_traced_llm_records_usage_but_not_text():
    llm = traced(FakeLLM())
    assert traced(llm) is llm  # never double-wrapped
    with start_trace() as t:
        llm.generate([ChatMessage("user", SECRET_QUESTION)], max_tokens=64, temperature=0.0)
        with pytest.raises(LLMError):
            TracedLLM(FailingLLM()).generate([], max_tokens=8, temperature=0.0)
    ok, err = t.spans
    assert ok.attrs["gen_ai.usage.input_tokens"] == 50
    assert ok.attrs["gen_ai.usage.output_tokens"] == 8
    assert ok.attrs["gen_ai.request.model"] == "fake-1"
    assert "zebra" not in json.dumps(t.span_dicts())
    assert err.status == "error" and err.attrs["error.type"] == "LLMError"
    assert t.llm_totals() == {"llm_calls": 2, "llm_ms": t.llm_totals()["llm_ms"],
                              "input_tokens": 50, "output_tokens": 8, "tokens_unknown": True}  # fmt: skip


def test_percentile_nearest_rank():
    assert percentile([], 50) is None
    assert percentile([5.0], 95) == 5.0
    xs = [float(i) for i in range(1, 101)]
    assert percentile(xs, 50) == 50.0 and percentile(xs, 95) == 95.0


def test_store_metrics(session_factory):
    store = TraceStore(session_factory)
    for i, ms in enumerate([100.0, 200.0, 300.0]):
        with start_trace(f"trace-{i:04d}") as t:
            with span("retrieval"):
                pass
            if i:
                TracedLLM(FakeLLM()).generate([], max_tokens=8, temperature=0)
            annotate(route="rag", outcome="answered" if i else "abstained")
        store.save(t, method="POST", endpoint="/api/v1/ask", status_code=200 if i < 2 else 502,
                   total_ms=ms)  # fmt: skip
    from datetime import UTC, datetime, timedelta

    m = store.metrics(datetime.now(UTC) - timedelta(hours=1))
    assert m["requests"] == 3 and m["errors_5xx"] == 1
    ep = m["endpoints"][0]
    assert ep["endpoint"] == "POST /api/v1/ask" and ep["p50_ms"] == 200.0 and ep["max_ms"] == 300
    assert m["llm"][0]["calls"] == 2 and m["llm"][0]["input_tokens"] == 100
    assert m["llm"][0]["avg_output_tokens"] == 8.0
    assert m["outcomes"] == {"rag": {"abstained": 1, "answered": 2}}
    assert {s["stage"] for s in m["stages"]} == {"retrieval", "llm.generate"}
    assert store.get("trace-0001")["llm_calls"] == 1 and store.get("nope") is None


def _client(settings, session_factory, indexing, retriever, reranker, llm, role="sys_admin"):
    from app.state import AppState
    from conftest import trusted_app

    state = AppState(
        settings, session_factory.kw["bind"], session_factory,
        IngestionService(session_factory, settings), indexing, retriever,
        reranker=reranker, llm=llm,
    )  # fmt: skip
    return TestClient(trusted_app(settings, state, role=role)), state


def test_api_request_is_traced_end_to_end(settings, session_factory, indexing, retriever, reranker):
    c, state = _client(settings, session_factory, indexing, retriever, reranker, FakeLLM())
    with c:
        indexing.build("main", ChunkingConfig("structure", 64, 8), activate=True)
        c.post("/api/v1/documents/upload", files={"file": ("faq.md", MD)},
               data={"department": "it"})  # fmt: skip
        r = c.post("/api/v1/ask", json={"question": SECRET_QUESTION})
        assert r.status_code == 200, r.text
        rid = r.headers["X-Request-ID"]
        t = c.get(f"/api/v1/ops/traces/{rid}").json()
        assert t["endpoint"] == "/api/v1/ask" and t["status_code"] == 200
        assert t["route"] == "rag" and t["outcome"] == "answered"
        assert t["llm_calls"] == 1 and (t["input_tokens"], t["output_tokens"]) == (50, 8)
        assert t["llm_provider"] == "fake" and t["llm_model"] == "fake-1"
        names = [s["name"] for s in t["spans"]]
        assert "retrieval" in names and "llm.generate" in names and "rerank" in names
        assert "zebra" not in json.dumps(t)  # no question text in traces

        # ids in URLs are stored as the route template; errors keep their code
        c.get("/api/v1/documents/00000000-0000-0000-0000-000000000000")
        listed = c.get("/api/v1/ops/traces", params={"limit": 10}).json()
        miss = next(x for x in listed if x["status_code"] == 404)
        assert miss["endpoint"] == "/api/v1/documents/{document_id}"
        assert miss["error_code"]
        assert all(not x["endpoint"].startswith("/api/v1/ops") for x in listed)

        m = c.get("/api/v1/ops/metrics", params={"hours": 1}).json()
        assert m["requests"] >= 3 and m["llm"][0]["calls"] == 1
        assert m["outcomes"]["rag"] == {"answered": 1}
        assert c.get("/api/v1/ops/traces/doesnotexist").status_code == 404


def test_ops_api_needs_ops_permission(settings, session_factory, indexing, retriever, reranker):
    for role in ("employee", "hr_manager", "it_admin"):
        c, _ = _client(settings, session_factory, indexing, retriever, reranker, None, role)
        with c:
            assert c.get("/api/v1/ops/metrics").status_code == 403
            assert c.get("/api/v1/ops/traces").status_code == 403


def test_tracing_can_be_disabled(settings, session_factory, indexing, retriever, reranker):
    settings = settings.model_copy(update={"tracing_enabled": False})
    c, state = _client(settings, session_factory, indexing, retriever, reranker, None)
    with c:
        c.get("/api/v1/documents")
        assert state.traces.list() == []


def test_trace_store_failure_does_not_fail_the_request(
    settings, session_factory, indexing, retriever, reranker, monkeypatch
):
    c, state = _client(settings, session_factory, indexing, retriever, reranker, None)

    def broken(*a, **k):
        raise RuntimeError("db down")

    with c:
        monkeypatch.setattr(state.traces, "sf", broken)
        assert c.get("/api/v1/documents").status_code == 200


def test_prune_removes_only_old_traces(session_factory):
    from datetime import UTC, datetime, timedelta

    from enterprisemind.db.ops_models import RequestTrace
    from enterprisemind.db.session import session_scope

    store = TraceStore(session_factory)
    for tid in ("old-trace-1", "new-trace-1"):
        with start_trace(tid) as t:
            pass
        store.save(t, method="GET", endpoint="/x", status_code=200, total_ms=1.0)
    with session_scope(session_factory) as s:
        s.get(RequestTrace, "old-trace-1").ts = datetime.now(UTC) - timedelta(days=20)
    assert store.prune(14) == 1
    assert [r["id"] for r in store.list()] == ["new-trace-1"]
