from enterprisemind.ingestion.chunker import ChunkingConfig

MD = b"# IT FAQ\n\n## Wi-Fi\n\nConnect to the Orbitra-Corp wireless network.\n\n## Printers\n\nUse Orbitra-Print.\n"


def upload(client, data=MD, name="faq.md", **form):
    return client.post(
        "/api/v1/documents/upload", files={"file": (name, data)}, data={"department": "it", **form}
    )


def test_search_without_index_returns_409(client):
    r = client.post("/api/v1/search/semantic", json={"query": "wifi"})
    assert r.status_code == 409 and r.json()["code"] == "index_unavailable"


def test_upload_auto_indexes_into_active_index_and_search_finds_it(client, indexing):
    indexing.build("main", ChunkingConfig("structure", 64, 8), activate=True)
    up = upload(client).json()
    assert up["indexed_chunks"] == 2 and up["index_error"] is None
    r = client.post("/api/v1/search/semantic", json={"query": "wireless network wifi", "top_k": 2})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["index"] == "main" and body["embedding_model"] == "test/hashing-encoder"
    assert body["hits"][0]["section_headings"] == ["Wi-Fi"]
    assert body["hits"][0]["context"] == "IT FAQ > Wi-Fi"
    assert body["hits"][0]["content_tokens"] > 0


def test_upload_without_active_index_still_succeeds(client):
    up = upload(client).json()
    assert up["status"] == "completed" and up["indexed_chunks"] == 0


def test_search_filters_and_validation(client, indexing):
    indexing.build("main", ChunkingConfig(), activate=True)
    upload(client, access_level="restricted")
    r = client.post("/api/v1/search/semantic", json={"query": "wifi"})
    assert r.json()["hits"] == []  # restricted content hidden by default
    r = client.post(
        "/api/v1/search/semantic",
        json={"query": "wifi", "filters": {"access_levels": ["restricted"]}},
    )
    # Phase 8: asking for a level the role may not read no longer works (sys_admin has no
    # grant for restricted documents); tests/test_security.py covers the HR manager grant.
    assert r.json()["hits"] == []
    assert client.post("/api/v1/search/semantic", json={"query": ""}).status_code == 422
    assert (
        client.post("/api/v1/search/semantic", json={"query": "x", "top_k": 500}).status_code == 422
    )


def test_reindex_endpoint_and_index_listing(client, indexing):
    doc_id = upload(client).json()["document_id"]
    assert client.post(f"/api/v1/documents/{doc_id}/reindex").status_code == 409
    indexing.build("main", ChunkingConfig(), activate=True)
    r = client.post(f"/api/v1/documents/{doc_id}/reindex")
    assert r.status_code == 200 and r.json() == {
        "document_id": doc_id,
        "index": "main",
        "chunks": 2,
    }
    assert client.post("/api/v1/documents/missing/reindex").status_code == 404
    idx = client.get("/api/v1/search/indexes").json()
    assert idx[0]["name"] == "main" and idx[0]["is_active"] is True


def test_keyword_and_hybrid_endpoints(client, indexing):
    indexing.build("main", ChunkingConfig("structure", 64, 8), activate=True)
    upload(client)
    r = client.post("/api/v1/search/keyword", json={"query": "Orbitra-Print printers"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["method"] == "bm25" and body["hits"][0]["section_headings"] == ["Printers"]

    r = client.post("/api/v1/search/hybrid", json={"query": "wireless network", "top_k": 1})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["method"] == "hybrid(semantic+bm25)+rerank"
    assert body["hits"][0]["section_headings"] == ["Wi-Fi"] and len(body["hits"]) == 1
    assert "rerank_ms" in body["timings_ms"]

    r = client.post("/api/v1/search/hybrid", json={"query": "wireless", "rerank": False})
    assert r.json()["method"] == "hybrid(semantic+bm25)"

    r = client.post("/api/v1/search", json={"query": "wireless network"})  # default pipeline
    assert r.json()["method"] == "hybrid(semantic+bm25)+rerank"


def test_keyword_fts_on_sqlite_is_409_and_restricted_hidden(client, indexing):
    indexing.build("main", ChunkingConfig(), activate=True)
    upload(client, access_level="restricted")
    r = client.post("/api/v1/search/keyword", json={"query": "wifi", "method": "fts"})
    assert r.status_code == 409
    for path in ("/api/v1/search/keyword", "/api/v1/search/hybrid"):
        assert client.post(path, json={"query": "Orbitra wireless"}).json()["hits"] == []
    r = client.post("/api/v1/search/keyword", json={"query": "x", "method": "bogus"})
    assert r.status_code == 422
