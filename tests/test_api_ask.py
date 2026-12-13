from fastapi.testclient import TestClient

from enterprisemind.ingestion.chunker import ChunkingConfig
from enterprisemind.ingestion.pipeline import IngestionService
from enterprisemind.llm.base import LLMResponse

MD = b"# IT FAQ\n\n## Wi-Fi\n\nConnect to the Orbitra-Corp wireless network.\n"


class FakeLLM:
    provider, model = "fake", "fake-1"

    def generate(self, messages, *, max_tokens, temperature):
        return LLMResponse("Use the Orbitra-Corp network [S1].", "fake", "fake-1", 50, 8, 3.0)


def make_client(settings, session_factory, indexing, retriever, reranker, llm):
    from app.main import create_app
    from app.state import AppState

    state = AppState(
        settings, session_factory.kw["bind"], session_factory,
        IngestionService(session_factory, settings), indexing, retriever,
        reranker=reranker, llm=llm,
    )  # fmt: skip
    return TestClient(create_app(settings, state=state))


def test_ask_returns_grounded_answer_with_citations(
    settings, session_factory, indexing, retriever, reranker
):
    with make_client(settings, session_factory, indexing, retriever, reranker, FakeLLM()) as c:
        indexing.build("main", ChunkingConfig("structure", 64, 8), activate=True)
        c.post(
            "/api/v1/documents/upload", files={"file": ("faq.md", MD)}, data={"department": "it"}
        )
        r = c.post("/api/v1/ask", json={"question": "Which wireless network do I use?"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["abstained"] is False and body["citations"][0]["id"] == "S1"
        assert body["citations"][0]["heading_path"] == "IT FAQ > Wi-Fi"
        assert body["llm"]["model"] == "fake-1" and body["prompt_version"]
        assert "api_key" not in r.text.lower()


def test_ask_without_llm_is_503_and_validates(
    settings, session_factory, indexing, retriever, reranker
):
    settings = settings.model_copy(update={"llm_provider": "none"})
    with make_client(settings, session_factory, indexing, retriever, reranker, None) as c:
        r = c.post("/api/v1/ask", json={"question": "Which wireless network?"})
        assert r.status_code == 503 and r.json()["code"] == "llm_unavailable"
        assert c.post("/api/v1/ask", json={"question": "x"}).status_code == 422
