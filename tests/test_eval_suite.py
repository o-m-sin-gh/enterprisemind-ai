"""Phase 10: comparison, gate and manifest logic of the evaluation runner."""

import json

from enterprisemind.config import PROJECT_ROOT
from enterprisemind.evaluation.suite import (
    DETERMINISTIC,
    SUITES,
    check_gates,
    compare_agents,
    compare_metrics,
    compare_rag,
    compare_suite,
    manifest,
    replay_metrics,
)


def test_committed_baselines_compare_equal_to_themselves():
    for name in DETERMINISTIC:
        spec = SUITES[name]
        rep = json.loads((PROJECT_ROOT / spec.baseline).read_text("utf-8"))
        c = compare_suite(spec, rep, rep)
        assert c.status == "reproduced" and c.compared > 0, name


def test_metric_differences_and_missing_metrics_are_reported():
    c = compare_metrics({"a": 0.5, "b": 1.0}, {"a": 0.5, "b": 0.9, "c": 1.0})
    assert c.status == "differs"
    assert {d["metric"] for d in c.differences} == {"b", "c"}


def test_replay_metrics_ignore_timings():
    m = replay_metrics({"summary": {"tasks": 42, "connect_ms_median": 900.0,
                                    "connect_ms_p95": 1.0, "note": "x", "ok": True}})  # fmt: skip
    assert m == {"tasks": 42}


def test_intent_compares_only_models_in_the_run():
    spec = SUITES["intent"]
    base = {"results": {"minilm_lr": {"macro_f1": 0.8}, "distilbert": {"macro_f1": 0.81}}}
    run = {"results": {"minilm_lr": {"macro_f1": 0.8}}}
    assert compare_suite(spec, run, base).status == "reproduced"


def _rag(provider, rows):
    return {"config": {"provider": provider, "model": "m"}, "records": rows}


def test_rag_repeatability_per_question():
    base = [{"qid": "D01", "answer": "x [S1]", "abstained": False, "facts_covered": 1,
             "cited_relevant": True},
            {"qid": "D02", "answer": "y", "abstained": False, "facts_covered": 1,
             "cited_relevant": True}]  # fmt: skip
    run = [dict(base[0]), {**base[1], "answer": "z", "facts_covered": 0}]
    c = compare_rag(_rag("hf_local", run), _rag("hf_local", base))
    assert c.status == "differs" and c.metrics["answers_identical"] == 1
    assert c.metrics["facts_covered_run"] == 1 and c.metrics["facts_covered_baseline"] == 2
    other = compare_rag(_rag("groq", run), _rag("hf_local", base))
    assert other.status == "not_comparable" and other.metrics["questions"] == 2


def test_agent_repeatability_counts_unsafe_writes():
    row = {"id": "AD01", "success": True, "executed_tools": ["t"], "answer": "a",
           "unsafe_write": False}  # fmt: skip
    meta = {"provider": "hf_local", "model": "m"}
    run = {"meta": meta, "rows": [{**row, "unsafe_write": True}]}
    c = compare_agents(run, {"meta": meta, "rows": [row]})
    assert c.status == "reproduced" and c.metrics["unsafe_writes_run"] == 1


def test_gates_min_max_and_skipped():
    rows = check_gates(
        {"retrieval": {"x.recall@5": 0.8, "lat:max": 10}, "intent": {"f1": 0.5}},
        {"retrieval": {"x.recall@5": 0.79, "lat": 5}},
    )
    status = {(r["suite"], r["metric"]): r["status"] for r in rows}
    assert status == {("retrieval", "x.recall@5"): "fail", ("retrieval", "lat"): "pass",
                      ("intent", "f1"): "skipped"}  # fmt: skip


def test_manifest_hashes_data_and_hides_credentials(settings):
    s = settings.model_copy(update={"database_url": "postgresql+psycopg://u:secret@h/db"})
    m = manifest(s, ["--suites", "intent"], ["intent"], {"provider": "none"})
    assert m["config"]["database"] == "postgresql+psycopg"
    assert "secret" not in json.dumps(m)
    assert all(len(h) == 64 for h in m["datasets"].values())
