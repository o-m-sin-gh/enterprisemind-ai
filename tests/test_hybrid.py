"""Keyword, hybrid and reranked retrieval on SQLite (HashingEncoder + a fake reranker).

These check plumbing, invariants and access control, not retrieval quality.
"""

import pytest

from enterprisemind.db.models import AccessLevel
from enterprisemind.ingestion.chunker import ChunkingConfig
from enterprisemind.ingestion.pipeline import DocumentMetadataIn
from enterprisemind.retrieval.base import SearchFilters, SearchHit
from enterprisemind.retrieval.hybrid import HybridRetriever, RerankedRetriever, rrf_fuse
from enterprisemind.retrieval.indexing import IndexError_
from enterprisemind.retrieval.keyword import BM25Retriever, PgFullTextRetriever

ALL = SearchFilters(access_levels=frozenset(a.value for a in AccessLevel))

DOCS = {
    "it.md": (
        b"# IT Support\n\n## Priorities\n\nP1 incidents get a first response within 15 minutes."
        b"\n\n## Hours\n\nThe service desk is open 24x7 for urgent issues.\n",
        DocumentMetadataIn(department="it", external_id="DOC-IT-001"),
    ),
    "vpn.md": (
        b"# VPN Guide\n\n## Error 809\n\nSwitch to SSL mode when VPN-809 appears.\n",
        DocumentMetadataIn(department="it", external_id="DOC-IT-002"),
    ),
    "leave.md": (
        b"# Leave Policy\n\n## Annual Leave\n\nEmployees get 18 days of annual leave.\n",
        DocumentMetadataIn(department="hr", external_id="DOC-HR-002"),
    ),
    "pay.md": (
        b"# Pay Bands\n\n## Bands\n\nP1 grade annual pay bands are confidential.\n",
        DocumentMetadataIn(
            department="hr", access_level=AccessLevel.RESTRICTED, external_id="DOC-HR-008"
        ),
    ),
}


@pytest.fixture
def built(service, indexing):
    for name, (data, meta) in DOCS.items():
        service.ingest_bytes(data, name, meta)
    indexing.build("s", ChunkingConfig("structure", 64, 8), activate=True)


@pytest.fixture
def bm25(session_factory, indexing):
    return BM25Retriever(session_factory, indexing)


def _hit(cid: str, rank: int) -> SearchHit:
    return SearchHit(rank, 0.0, cid, "d", None, "t", "it", "internal", None, [], None, None, "", "")


def test_rrf_fuse_rewards_agreement_and_is_deterministic():
    a = [_hit("x", 1), _hit("y", 2), _hit("z", 3)]
    b = [_hit("y", 1), _hit("w", 2)]
    fused = rrf_fuse([a, b], k=60)
    ids = [h.chunk_id for h, _ in fused]
    assert ids[0] == "y"  # ranked by both lists
    assert set(ids) == {"x", "y", "z", "w"}
    assert fused[0][1] == pytest.approx(1 / 62 + 1 / 61)
    # x (rank 1 in a) and w (rank 2 in b): 1/61 > 1/62
    assert ids.index("x") < ids.index("w")
    assert rrf_fuse([a, b]) == fused


def test_bm25_finds_exact_identifiers(built, bm25):
    res = bm25.search("VPN-809", 3)
    assert res.method == "bm25"
    assert res.hits[0].external_id == "DOC-IT-002"
    res = bm25.search("P1 first response", 3)
    assert res.hits[0].section_headings == ["Priorities"]


def test_bm25_respects_access_filters_and_returns_only_matches(built, bm25):
    employee = bm25.search("P1 annual pay bands", 10)
    assert employee.hits and all(h.access_level != "restricted" for h in employee.hits)
    admin = bm25.search("P1 annual pay bands", 10, filters=ALL)
    assert any(h.external_id == "DOC-HR-008" for h in admin.hits)
    assert bm25.search("zzzz qqqq", 5).hits == []  # no term overlap, no results
    assert bm25.search("how is the", 5).hits == []  # only stop words


def test_bm25_cache_rebuilds_after_reindex(built, bm25, service, indexing):
    assert bm25.search("kubernetes", 5).hits == []
    doc = service.ingest_bytes(
        b"# Platform\n\n## Clusters\n\nKubernetes clusters run in two regions.\n",
        "k8s.md",
        DocumentMetadataIn(department="it"),
    )
    indexing.index_document(doc.document_id)
    assert bm25.search("kubernetes", 5).hits[0].section_headings == ["Clusters"]


def test_hybrid_contains_both_methods_candidates_and_keeps_filters(built, retriever, bm25):
    hybrid = HybridRetriever(retriever, bm25, rrf_k=60, candidates=10)
    res = hybrid.search("VPN-809 error", 5)
    assert res.method == "hybrid(semantic+bm25)"
    assert [h.rank for h in res.hits] == list(range(1, len(res.hits) + 1))
    assert res.hits[0].external_id == "DOC-IT-002"
    assert {"semantic_ms", "keyword_ms", "total_ms"} <= set(res.timings_ms)
    assert all(h.access_level != "restricted" for h in hybrid.search("P1 pay bands", 10).hits)


def test_reranker_reorders_without_adding_chunks(built, retriever, bm25, reranker):
    base = HybridRetriever(retriever, bm25, candidates=10)
    rr = RerankedRetriever(base, reranker, depth=10)
    q = "service desk open urgent issues"
    before = {h.chunk_id for h in base.search(q, 10).hits}
    res = rr.search(q, 3)
    assert res.method == "hybrid(semantic+bm25)+rerank"
    assert res.hits[0].section_headings == ["Hours"]
    assert {h.chunk_id for h in res.hits} <= before
    assert res.hits[0].score >= res.hits[-1].score
    assert "rerank_ms" in res.timings_ms


def test_fts_requires_postgres(built, session_factory, indexing):
    with pytest.raises(IndexError_):
        PgFullTextRetriever(session_factory, indexing).search("vpn", 3)
