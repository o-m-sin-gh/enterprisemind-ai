"""Phase 5: intent dataset, models, router and API routing."""

from __future__ import annotations

import random

import numpy as np
import pytest
from fastapi.testclient import TestClient

from enterprisemind.config import PROJECT_ROOT
from enterprisemind.ingestion.pipeline import IngestionService
from enterprisemind.intent.dataset import (
    LABELS,
    Example,
    augment,
    expand,
    load_seeds,
    near_duplicates,
    normalize,
    read_jsonl,
    split_groups,
    write_jsonl,
)
from enterprisemind.intent.evaluate import evaluate
from enterprisemind.intent.models import SklearnIntent, load_model
from enterprisemind.intent.router import (
    DECLINE_REPLY,
    ESCALATION_NOTE,
    SMALLTALK_REPLY,
    IntentRouter,
)
from enterprisemind.llm.base import LLMResponse

MD = b"# IT FAQ\n\n## Wi-Fi\n\nConnect to the Orbitra-Corp wireless network.\n"


class FakeLLM:
    provider, model = "fake", "fake-1"

    def generate(self, messages, *, max_tokens, temperature):
        return LLMResponse("Use the Orbitra-Corp network [S1].", "fake", "fake-1", 50, 8, 3.0)


SEEDS = PROJECT_ROOT / "data" / "intent_dataset" / "seeds_v1.yaml"


# ---------------------------------------------------------------- dataset


def test_seed_file_loads_and_covers_all_labels():
    groups = load_seeds(SEEDS)
    assert {g["label"] for g in groups} == set(LABELS)
    assert all(len(g["texts"]) >= 2 for g in groups)


def test_group_split_has_no_leakage_and_is_stratified():
    groups = load_seeds(SEEDS)
    s = split_groups(groups, seed=13)
    ids = {k: {g["id"] for g in v} for k, v in s.items()}
    assert not (ids["train"] & ids["dev"]) and not (ids["train"] & ids["test"])
    assert not (ids["dev"] & ids["test"])
    assert sum(len(v) for v in ids.values()) == len(groups)
    for part in ("dev", "test"):
        assert {g["label"] for g in s[part]} == set(LABELS)  # every class in every split
    assert split_groups(groups, seed=13) == s  # deterministic


def test_augment_variants_differ_and_expand_keeps_labels():
    rng = random.Random(0)
    vs = augment("How do I reset my password?", rng, n=2)
    assert len(vs) == 2 and all(v != "How do I reset my password?" for v in vs)
    rows = expand([{"id": "g1", "label": "it_action", "texts": ["Reset my password please"]}],
                  augment_n=2)  # fmt: skip
    assert rows[0].source == "seed" and {r.label for r in rows} == {"it_action"}
    assert {r.group for r in rows} == {"g1"} and len(rows) == 3


def test_near_duplicates_and_jsonl_round_trip(tmp_path):
    train = [Example("how do i reset my vpn password", "it_action", "a", "seed")]
    test = [
        Example("How do I reset my VPN password?", "it_action", "b", "seed"),
        Example("what is the parental leave policy", "knowledge_question", "c", "seed"),
    ]
    hits = near_duplicates(test, train)
    assert len(hits) == 1 and hits[0][2] == 1.0
    assert normalize("Hi, there!") == "hi there"
    write_jsonl(test, tmp_path / "x.jsonl")
    assert read_jsonl(tmp_path / "x.jsonl") == test


def test_generated_splits_match_card_and_do_not_share_groups():
    d = PROJECT_ROOT / "data" / "intent_dataset" / "v1"
    train, dev, test = (read_jsonl(d / f"{p}.jsonl") for p in ("train", "dev", "test"))
    g = [{r.group for r in rows} for rows in (train, dev, test)]
    assert not (g[0] & g[1]) and not (g[0] & g[2]) and not (g[1] & g[2])
    assert all(r.source == "seed" for r in dev + test)  # augmentation is train-only


# ---------------------------------------------------------------- models

TOY = [
    ("what is the leave policy", "knowledge_question"),
    ("how many vacation days do we get", "knowledge_question"),
    ("my laptop will not turn on", "it_troubleshooting"),
    ("outlook keeps crashing", "it_troubleshooting"),
    ("please reset my password", "it_action"),
    ("create a ticket for a new monitor", "it_action"),
    ("apply for two days of leave", "hr_action"),
    ("update my bank details for payroll", "hr_action"),
    ("my manager is harassing me", "escalation"),
    ("i want to report a security breach", "escalation"),
    ("hello there", "smalltalk"),
    ("thanks a lot", "smalltalk"),
    ("what is the weather in paris", "out_of_scope"),
    ("write me a poem about cats", "out_of_scope"),
]


@pytest.mark.parametrize("factory", [SklearnIntent.tfidf_lr, SklearnIntent.tfidf_svc])
def test_sklearn_models_fit_predict_and_round_trip(tmp_path, factory):
    texts, labels = zip(*(TOY * 3), strict=True)
    m = factory().fit(list(texts), list(labels))
    p = m.predict_proba(["please reset my password", "hello there"])
    assert p.shape == (2, len(LABELS)) and np.allclose(p.sum(1), 1.0)
    m.save(tmp_path / "m")
    m2 = load_model(tmp_path / "m")
    assert np.allclose(m2.predict_proba(["hello there"]), m.predict_proba(["hello there"]))
    rows = [Example(t, lab, "g", "seed") for t, lab in TOY]
    r = evaluate(m2, rows, threshold=0.3)
    assert 0.0 <= r["macro_f1"] <= 1.0 and len(r["confusion_matrix"]) == len(LABELS)


def test_evaluate_reports_metrics_for_a_perfect_model():
    rows = [Example(t, lab, "g", "seed") for t, lab in TOY]
    r = evaluate(Fixed({t: lab for t, lab in TOY}), rows, threshold=0.5)
    assert r["accuracy"] == 1.0 and r["macro_f1"] == 1.0 and r["errors"] == []


# ---------------------------------------------------------------- router


class Fixed:
    """Returns fixed probabilities: confidence ``p`` on the mapped label, rest spread evenly."""

    name = "fixed"

    def __init__(self, mapping, p=0.9, extra=None):
        self.mapping, self.p, self.extra = mapping, p, extra or {}

    def predict_proba(self, texts):
        out = []
        for t in texts:
            row = np.full(len(LABELS), 0.0)
            for lab, v in self.extra.items():
                row[LABELS.index(lab)] = v
            row[LABELS.index(self.mapping.get(t, "knowledge_question"))] = self.p
            rest = [i for i in range(len(LABELS)) if row[i] == 0]
            row[rest] = (1 - row.sum()) / len(rest)
            out.append(row)
        return np.array(out)


def test_router_routes_confident_predictions():
    r = IntentRouter(Fixed({"hi": "smalltalk", "reset": "it_action", "bad": "escalation"}))
    assert r.classify("hi").route == "smalltalk"
    assert r.classify("reset").route == "it_agent"
    esc = r.classify("bad")
    assert esc.route == "human" and esc.escalation_flag
    res = r.classify("other")
    assert res.route == "rag" and not res.low_confidence and res.model == "fixed"
    assert abs(sum(res.probabilities.values()) - 1) < 1e-3


def test_router_falls_back_to_rag_when_unsure():
    low = IntentRouter(Fixed({"x": "it_action"}, p=0.4)).classify("x")
    assert low.low_confidence and low.route == "rag" and low.label == "it_action"
    # 0.55 clears the general threshold but not the stricter short-circuit one
    mid = IntentRouter(Fixed({"x": "out_of_scope"}, p=0.55)).classify("x")
    assert not mid.low_confidence and mid.route == "rag"


def test_escalation_floor_flags_even_when_another_label_wins():
    m = Fixed({"x": "hr_action"}, p=0.6, extra={"escalation": 0.2})
    res = IntentRouter(m, escalation_floor=0.15).classify("x")
    assert res.route == "hr_agent" and res.escalation_flag
    assert not IntentRouter(m, escalation_floor=0.3).classify("x").escalation_flag


# ---------------------------------------------------------------- API


def _client(settings, session_factory, indexing, retriever, intent=None):
    from app.main import create_app
    from app.state import AppState

    state = AppState(
        settings, session_factory.kw["bind"], session_factory,
        IngestionService(session_factory, settings), indexing, retriever, intent=intent,
    )  # fmt: skip
    return TestClient(create_app(settings, state=state))


ROUTER = IntentRouter(
    Fixed({"hello": "smalltalk", "poem please": "out_of_scope", "harassed": "escalation"})
)


def test_intent_endpoint_503_without_model(settings, session_factory, indexing, retriever):
    with _client(settings, session_factory, indexing, retriever) as c:
        r = c.post("/api/v1/intent", json={"text": "hello"})
        assert r.status_code == 503 and r.json()["code"] == "intent_unavailable"


def test_intent_endpoint_classifies(settings, session_factory, indexing, retriever):
    with _client(settings, session_factory, indexing, retriever, ROUTER) as c:
        body = c.post("/api/v1/intent", json={"text": "hello"}).json()
        assert body["label"] == "smalltalk" and body["route"] == "smalltalk"
        assert set(body["probabilities"]) == set(LABELS)


def test_ask_short_circuits_smalltalk_and_out_of_scope(
    settings, session_factory, indexing, retriever
):
    # llm_provider is "none": these replies must not need the LLM or the index
    with _client(settings, session_factory, indexing, retriever, ROUTER) as c:
        r = c.post("/api/v1/ask", json={"question": "hello"}).json()
        assert r["answer"] == SMALLTALK_REPLY and r["retrieval_method"] == "none"
        assert r["intent"]["route"] == "smalltalk"
        r = c.post("/api/v1/ask", json={"question": "poem please"}).json()
        assert r["answer"] == DECLINE_REPLY and r["abstained"]
        assert r["abstain_reason"] == "out_of_scope"


def test_ask_escalation_still_goes_through_rag(settings, session_factory, indexing, retriever):
    with _client(settings, session_factory, indexing, retriever, ROUTER) as c:
        r = c.post("/api/v1/ask", json={"question": "harassed"})
        # no LLM configured, so RAG reports 503: the point is that it was not short-circuited
        assert r.status_code == 503 and r.json()["code"] == "llm_unavailable"


def test_escalation_notice_attached_to_rag_answer(
    settings, session_factory, indexing, retriever, reranker
):
    from app.main import create_app
    from app.state import AppState

    from enterprisemind.ingestion.chunker import ChunkingConfig

    state = AppState(
        settings, session_factory.kw["bind"], session_factory,
        IngestionService(session_factory, settings), indexing, retriever,
        reranker=reranker, llm=FakeLLM(), intent=ROUTER,
    )  # fmt: skip
    with TestClient(create_app(settings, state=state)) as c:
        indexing.build("main", ChunkingConfig("structure", 64, 8), activate=True)
        c.post("/api/v1/documents/upload", files={"file": ("faq.md", MD)},
               data={"department": "it"})  # fmt: skip
        r = c.post("/api/v1/ask", json={"question": "harassed"}).json()
        assert r["notice"] == ESCALATION_NOTE and r["intent"]["escalation_flag"]
        r = c.post("/api/v1/ask", json={"question": "Which wireless network do I use?"}).json()
        assert r["notice"] is None and r["intent"]["route"] == "rag"
