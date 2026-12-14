"""Application container: one engine, session factory and ingestion service per app."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from enterprisemind.agents.approvals import ApprovalStore
from enterprisemind.agents.graph import Limits
from enterprisemind.agents.service import AgentService
from enterprisemind.agents.tools import ToolContext
from enterprisemind.config import Settings
from enterprisemind.db.session import make_engine, make_session_factory
from enterprisemind.embeddings.encoder import Encoder, SentenceTransformerEncoder
from enterprisemind.ingestion.pipeline import IngestionService
from enterprisemind.intent.router import IntentRouter
from enterprisemind.llm.base import LLMClient
from enterprisemind.llm.factory import make_llm
from enterprisemind.observability.llm import traced
from enterprisemind.observability.store import TraceStore
from enterprisemind.rag.service import RAGService
from enterprisemind.retrieval.hybrid import (
    CrossEncoderReranker,
    HybridRetriever,
    RerankedRetriever,
    Reranker,
)
from enterprisemind.retrieval.indexing import IndexingService
from enterprisemind.retrieval.keyword import BM25Retriever, PgFullTextRetriever
from enterprisemind.retrieval.semantic import SemanticRetriever
from enterprisemind.security.accounts import AccountService
from enterprisemind.security.audit import AuditLog
from enterprisemind.security.tokens import TokenService


@dataclass
class AppState:
    settings: Settings
    engine: Engine
    session_factory: sessionmaker[Session]
    ingestion: IngestionService
    indexing: IndexingService
    retriever: SemanticRetriever
    bm25: BM25Retriever | None = None
    fts: PgFullTextRetriever | None = None
    reranker: Reranker | None = None
    llm: LLMClient | None = None
    intent: IntentRouter | None = None
    _agents: AgentService | None = None
    _security: dict | None = None
    _traces: TraceStore | None = None

    # ------------------------------------------------------------------ security (P8)
    def _sec(self) -> dict:
        if self._security is None:
            st = self.settings
            secret = st.jwt_secret.get_secret_value() if st.jwt_secret else ""
            tokens = TokenService(secret, st.jwt_ttl_minutes)  # raises if missing or short
            audit = AuditLog(self.session_factory)
            self._security = {
                "tokens": tokens,
                "audit": audit,
                "accounts": AccountService(
                    self.session_factory, tokens, audit,
                    max_failures=st.login_max_failures, lockout_minutes=st.login_lockout_minutes,
                ),
                "approvals": ApprovalStore(self.session_factory, audit, st.approval_ttl_minutes),
            }  # fmt: skip
        return self._security

    @property
    def traces(self) -> TraceStore:
        if self._traces is None:
            self._traces = TraceStore(self.session_factory)
        return self._traces

    def check_security_config(self) -> None:
        """Fail at startup, not on the first request, when auth is not configured."""
        self._sec()

    @property
    def accounts(self) -> AccountService:
        return self._sec()["accounts"]

    @property
    def audit(self) -> AuditLog:
        return self._sec()["audit"]

    @property
    def approvals(self) -> ApprovalStore:
        return self._sec()["approvals"]

    def tool_context(self, employee_id: str) -> ToolContext:
        """For executing a confirmed approval: the real tools, no approval store."""
        svc = self.agents()
        return ToolContext(employee_id, svc.hr, svc.it)

    def __post_init__(self) -> None:
        if self.bm25 is None:
            self.bm25 = BM25Retriever(self.session_factory, self.indexing)
        if self.fts is None:
            self.fts = PgFullTextRetriever(self.session_factory, self.indexing)
        if self.reranker is None:
            # Lazy: the cross-encoder downloads/loads only on the first reranked query.
            self.reranker = CrossEncoderReranker(
                self.settings.reranker_model, device=self.settings.embedding_device
            )

    def get_intent(self) -> IntentRouter | None:
        """Loaded on first use from EM_INTENT_MODEL_DIR; None while no trained model exists."""
        # Re-checked while missing (one stat call), so a model trained after start-up, e.g. by
        # scripts/setup_demo.py, is picked up without restarting the API.
        if self.intent is None:
            path = self.settings.intent_model_dir
            if (path / "meta.json").exists():
                from enterprisemind.intent.models import load_model

                model = load_model(path, encoder=getattr(self.indexing, "encoder", None))
                st = self.settings
                self.intent = IntentRouter(
                    model,
                    st.intent_threshold,
                    st.intent_shortcircuit_threshold,
                    st.intent_escalation_floor,
                )
        return self.intent

    def agents(self) -> AgentService:
        """Supervisor graph + HR/IT agents. The LLM is resolved per call, so the service can
        be built (and smalltalk/decline answered) without a key."""
        if self._agents is None:
            st = self.settings
            self._agents = AgentService(
                self.session_factory,
                llm_factory=self.get_llm,
                rag_answer=self._rag_answer,
                search=self._search_snippets,
                intent_router=self.get_intent() if st.intent_routing else None,
                limits=Limits(
                    max_llm_calls=st.agent_max_llm_calls,
                    max_tool_calls=st.agent_max_tool_calls,
                    max_tokens=st.agent_max_tokens,
                ),
                today=st.agent_today,
                mcp_target=self._mcp_target if st.agent_tool_backend == "mcp" else None,
                approvals=self.approvals if st.agent_write_approval else None,
            )
        return self._agents

    def _mcp_target(self, employee_id: str):
        from enterprisemind.agents.mcp_client import stdio_params

        st = self.settings
        extra = {"EM_AGENT_TODAY": st.agent_today.isoformat()} if st.agent_today else {}
        extra["EM_MCP_WRITE_APPROVAL"] = "true" if st.agent_write_approval else "false"
        return stdio_params(employee_id, database_url=st.database_url, extra_env=extra)

    def _rag_answer(self, question: str, filters=None) -> dict:
        a = self.rag().ask(question, filters)
        return {
            "answer": a.answer,
            "abstained": a.abstained,
            "abstain_reason": a.abstain_reason,
            "llm": a.llm,
            "citations": [
                {
                    "id": c.sid,
                    "external_id": c.hit.external_id,
                    "title": c.hit.title,
                    "heading_path": c.hit.heading_path,
                }
                for c in a.citations
            ],
        }

    def _search_snippets(self, query: str, filters=None) -> list[dict]:
        from enterprisemind.retrieval.pipeline import snippets

        return snippets(self.default_retriever(), query, filters=filters)

    def get_llm(self) -> LLMClient:
        """Built on first use; raises LLMNotConfigured (-> HTTP 503) if no key/provider."""
        if self.llm is None:
            self.llm = make_llm(self.settings)
        self.llm = traced(self.llm)  # each call becomes an llm.generate span (Phase 10)
        return self.llm

    def rag(self) -> RAGService:
        st = self.settings
        return RAGService(
            self.default_retriever(),
            self.get_llm(),
            top_k=st.rag_top_k,
            context_tokens=st.rag_context_tokens,
            min_rerank_score=st.rag_min_rerank_score,
            require_citations=st.rag_require_citations,
            max_tokens=st.llm_max_tokens,
            temperature=st.llm_temperature,
        )

    def keyword(self, method: str | None = None):
        return self.fts if (method or self.settings.keyword_method) == "fts" else self.bm25

    def hybrid(
        self,
        keyword_method: str | None = None,
        rerank: bool = False,
        candidates: int | None = None,
    ):
        r = HybridRetriever(
            self.retriever,
            self.keyword(keyword_method),
            rrf_k=self.settings.rrf_k,
            candidates=candidates or self.settings.hybrid_candidates,
        )
        return RerankedRetriever(r, self.reranker, self.settings.rerank_depth) if rerank else r

    def default_retriever(self):
        """The configured retrieval pipeline (EM_RETRIEVAL_PIPELINE)."""
        p = self.settings.retrieval_pipeline
        if p.startswith("hybrid"):
            return self.hybrid(rerank=p.endswith("_rerank"))
        if p == "semantic_rerank":
            return RerankedRetriever(self.retriever, self.reranker, self.settings.rerank_depth)
        return self.retriever

    @classmethod
    def build(cls, settings: Settings, encoder: Encoder | None = None) -> AppState:
        engine = make_engine(settings.database_url)
        factory = make_session_factory(engine)
        # The model loads lazily on first use, so the API starts fast and /health works
        # even before the model has been downloaded.
        encoder = encoder or SentenceTransformerEncoder(
            settings.embedding_model, device=settings.embedding_device
        )
        indexing = IndexingService(factory, encoder)
        return cls(
            settings,
            engine,
            factory,
            IngestionService(factory, settings),
            indexing,
            SemanticRetriever(factory, indexing),
        )
