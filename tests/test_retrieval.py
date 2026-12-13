"""Indexing + semantic search on SQLite with the deterministic HashingEncoder.

The hashing encoder only captures word overlap, so these tests check plumbing, filters and
invariants, never retrieval quality (that is what scripts/evaluate_retrieval.py measures).
"""

import pytest
from sqlalchemy import func, select

from enterprisemind.db.models import AccessLevel, DocumentChunk, RetrievalIndex
from enterprisemind.embeddings.encoder import HashingEncoder
from enterprisemind.ingestion.chunker import ChunkingConfig
from enterprisemind.ingestion.pipeline import DocumentMetadataIn
from enterprisemind.retrieval.indexing import IndexError_, IndexingService
from enterprisemind.retrieval.semantic import SearchFilters

ALL = frozenset(a.value for a in AccessLevel)

DOCS = {
    "leave.md": (
        b"# Leave Policy\n\n## Annual Leave\n\nEmployees get 18 days of annual leave.\n\n"
        b"## Sick Leave\n\nTwelve sick days per year.\n",
        DocumentMetadataIn(department="hr", external_id="DOC-HR-002"),
    ),
    "leave_old.md": (
        b"# Old Leave Policy\n\n## Annual Leave\n\nEmployees got 15 days of annual leave.\n",
        DocumentMetadataIn(
            department="hr", external_id="DOC-HR-003", lifecycle_status="superseded"
        ),
    ),
    "pay.md": (
        b"# Compensation Bands\n\n## Ranges\n\nBand 4 annual pay is 18 to 30 lakh.\n",
        DocumentMetadataIn(
            department="hr", access_level=AccessLevel.RESTRICTED, external_id="DOC-HR-008"
        ),
    ),
    "vpn.md": (
        b"# VPN Guide\n\n## Error 809\n\nSwitch the VPN to SSL mode when error 809 appears.\n",
        DocumentMetadataIn(department="it", external_id="DOC-IT-002"),
    ),
}


@pytest.fixture
def corpus(service):
    return {
        name: service.ingest_bytes(data, name, meta).document_id
        for name, (data, meta) in DOCS.items()
    }


@pytest.fixture
def built(corpus, indexing):
    indexing.build("s", ChunkingConfig("structure", 64, 8), activate=True)
    return corpus


def test_build_creates_ready_active_index(built, session_factory):
    with session_factory() as s:
        idx = s.scalar(select(RetrievalIndex))
        assert idx.status == "ready" and idx.is_active
        assert idx.document_count == 4 and idx.chunk_count == 5
        assert idx.embedding_model == "test/hashing-encoder" and idx.dimension == 64
        chunk = s.scalar(select(DocumentChunk).limit(1))
        assert chunk.embedding.shape == (64,)


def test_search_ranks_matching_section_first(built, retriever):
    res = retriever.search("VPN error 809 SSL", top_k=3, filters=SearchFilters(access_levels=ALL))
    top = res.hits[0]
    assert top.external_id == "DOC-IT-002" and top.section_headings == ["Error 809"]
    assert top.rank == 1 and -1.0 <= top.score <= 1.0
    assert [h.score for h in res.hits] == sorted((h.score for h in res.hits), reverse=True)
    assert set(res.timings_ms) == {"embed_ms", "search_ms", "total_ms"}


def test_restricted_documents_excluded_by_default(built, retriever):
    default = retriever.search("band 4 annual pay lakh", top_k=10)
    assert all(h.access_level in {"public", "internal"} for h in default.hits)
    admin = retriever.search(
        "band 4 annual pay lakh", top_k=10, filters=SearchFilters(access_levels=ALL)
    )
    assert admin.hits[0].external_id == "DOC-HR-008"


def test_superseded_versions_excluded_unless_requested(built, retriever):
    q = "how many days of annual leave"
    assert "DOC-HR-003" not in {h.external_id for h in retriever.search(q, 10).hits}
    with_old = retriever.search(q, 10, filters=SearchFilters(include_superseded=True))
    assert "DOC-HR-003" in {h.external_id for h in with_old.hits}


def test_department_and_document_filters(built, retriever):
    it_only = retriever.search("leave", 10, filters=SearchFilters(departments=frozenset({"IT"})))
    assert {h.department for h in it_only.hits} == {"it"}
    one = retriever.search(
        "leave", 10, filters=SearchFilters(document_ids=frozenset({"DOC-HR-002"}))
    )
    assert {h.external_id for h in one.hits} == {"DOC-HR-002"}


def test_reindex_is_idempotent(built, indexing, session_factory):
    doc_id = built["leave.md"]
    with session_factory() as s:
        before = s.scalar(select(func.count()).select_from(DocumentChunk))
    assert indexing.index_document(doc_id) == 2
    assert indexing.index_document(doc_id) == 2
    with session_factory() as s:
        assert s.scalar(select(func.count()).select_from(DocumentChunk)) == before


def test_incompatible_encoder_is_rejected(built, session_factory):
    other = IndexingService(session_factory, HashingEncoder(dimension=32, model_id="other/model"))
    from enterprisemind.retrieval.semantic import SemanticRetriever

    with pytest.raises(IndexError_, match="Build a new index"):
        SemanticRetriever(session_factory, other).search("leave")


def test_only_one_index_active(built, indexing, session_factory):
    indexing.build("f", ChunkingConfig("fixed", 32, 4), activate=True)
    with session_factory() as s:
        active = s.scalars(select(RetrievalIndex).where(RetrievalIndex.is_active.is_(True))).all()
        assert [i.name for i in active] == ["f"]


def test_duplicate_index_name_and_unknown_index(built, indexing, retriever):
    with pytest.raises(IndexError_):
        indexing.create_index("s", ChunkingConfig())
    with pytest.raises(IndexError_):
        retriever.search("x", index_name="nope")


def test_no_active_index(corpus, retriever):
    with pytest.raises(IndexError_, match="No active index"):
        retriever.search("leave")


def test_deleting_document_removes_its_chunks(built, service, session_factory):
    service.delete_document(built["vpn.md"])
    with session_factory() as s:
        assert s.scalar(select(func.count()).select_from(DocumentChunk)) == 4


def test_failed_document_cannot_be_indexed(service, indexing):
    indexing.build("s", ChunkingConfig(), activate=True)
    bad = service.ingest_bytes(b"%PDF-1.4 broken", "bad.pdf")
    with pytest.raises(IndexError_):
        indexing.index_document(bad.document_id)
