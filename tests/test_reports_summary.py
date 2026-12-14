"""Evaluation dashboard data (Phase 9): numbers are read from report files, never invented."""

import json
import shutil

from fastapi.testclient import TestClient

from enterprisemind.config import PROJECT_ROOT
from enterprisemind.evaluation.summary import FILES, build_summary

REPORTS = PROJECT_ROOT / "reports"


def test_summary_matches_the_committed_report_files():
    out = build_summary(REPORTS)
    assert out["missing"] == []
    raw = json.loads((REPORTS / FILES["retrieval"]).read_text("utf-8"))
    by_config = {m["config"]: m for m in out["retrieval"]["methods"]}
    for name, m in raw["results"].items():
        assert by_config[name]["recall@5"] == m["overall"]["recall@5"]
    assert out["sources"]["rag"] == f"reports/{FILES['rag']}"


def test_missing_reports_are_listed_not_filled_in(tmp_path):
    out = build_summary(tmp_path)
    assert sorted(out["missing"]) == sorted(f"reports/{r}" for r in FILES.values())
    for key in ("retrieval", "rag", "intent", "agents_dev", "mcp", "redteam"):
        assert key not in out
    (tmp_path / "rag").mkdir()
    (tmp_path / FILES["rag"]).write_text("{not json", "utf-8")  # unreadable counts as missing
    assert f"reports/{FILES['rag']}" in build_summary(tmp_path)["missing"]


def test_api_serves_summary_from_configured_dir(
    settings, session_factory, indexing, retriever, tmp_path
):
    from app.state import AppState
    from conftest import trusted_app

    reports = tmp_path / "published"
    (reports / "retrieval").mkdir(parents=True)
    shutil.copy(REPORTS / FILES["retrieval"], reports / FILES["retrieval"])
    settings.reports_dir = reports
    state = AppState(
        settings, session_factory.kw["bind"], session_factory, None, indexing, retriever
    )  # fmt: skip
    with TestClient(trusted_app(settings, state, role="employee")) as c:
        body = c.get("/api/v1/reports/summary").json()
    assert body["sources"] == {"retrieval": f"reports/{FILES['retrieval']}"}
    assert len(body["missing"]) == len(FILES) - 1


def test_summary_requires_login(settings, session_factory, indexing, retriever):
    from app.main import create_app
    from app.state import AppState

    state = AppState(
        settings, session_factory.kw["bind"], session_factory, None, indexing, retriever
    )  # fmt: skip
    with TestClient(create_app(settings, state)) as c:
        assert c.get("/api/v1/reports/summary").status_code == 401
