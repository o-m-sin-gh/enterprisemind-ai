MD = b"# IT FAQ\n\n## Wi-Fi\n\nConnect to Orbitra-Corp.\n"


def upload(client, data=MD, name="faq.md", **form):
    form = {"department": "it", "access_level": "internal", **form}
    return client.post("/api/v1/documents/upload", files={"file": (name, data)}, data=form)


def test_health_and_ready(client):
    assert client.get("/health").json() == {"status": "ok"}
    r = client.get("/ready")
    assert r.status_code == 200 and r.json()["checks"]["schema"] == "ok"
    assert len(r.headers["x-request-id"]) >= 8


def test_request_id_is_propagated(client):
    r = client.get("/health", headers={"X-Request-ID": "abc12345-test"})
    assert r.headers["x-request-id"] == "abc12345-test"
    r = client.get("/health", headers={"X-Request-ID": "bad id with spaces"})
    assert r.headers["x-request-id"] != "bad id with spaces"


def test_upload_get_status_list_delete(client):
    r = upload(client, title="IT FAQ v1")
    assert r.status_code == 201, r.text
    body = r.json()
    doc_id = body["document_id"]
    assert body["status"] == "completed" and body["section_count"] == 1

    d = client.get(f"/api/v1/documents/{doc_id}", params={"include_sections": True}).json()
    assert d["title"] == "IT FAQ v1" and d["department"] == "it"
    assert d["sections"][0]["heading_path"] == "IT FAQ > Wi-Fi"
    assert client.get(f"/api/v1/documents/{doc_id}").json()["sections"] is None

    s = client.get(f"/api/v1/documents/{doc_id}/status").json()
    assert s["status"] == "completed" and s["latest_job"]["status"] == "completed"

    lst = client.get("/api/v1/documents", params={"department": "it"}).json()
    assert lst["total"] == 1 and lst["items"][0]["id"] == doc_id
    assert client.get("/api/v1/documents", params={"department": "hr"}).json()["total"] == 0
    assert client.get("/api/v1/documents", params={"q": "faq"}).json()["total"] == 1

    assert client.delete(f"/api/v1/documents/{doc_id}").status_code == 204
    assert client.get(f"/api/v1/documents/{doc_id}").status_code == 404


def test_duplicate_returns_200_with_existing_id(client):
    first = upload(client).json()
    r = upload(client, name="copy.md")
    assert r.status_code == 200 and r.json()["duplicate"] is True
    assert r.json()["document_id"] == first["document_id"]


def test_unsupported_type_415(client):
    r = upload(client, data=b"MZ", name="evil.exe")
    assert r.status_code == 415 and r.json()["code"] == "unsupported_type"
    assert "request_id" in r.json()


def test_renamed_binary_415(client):
    r = upload(client, data=b"\x89PNG....", name="report.pdf")
    assert r.status_code == 415 and r.json()["code"] == "content_type_mismatch"


def test_too_large_413(client):
    r = upload(client, data=b"a" * (1024 * 1024 + 1), name="big.txt")  # test limit is 1 MB
    assert r.status_code == 413 and r.json()["code"] == "file_too_large"


def test_invalid_access_level_422(client):
    r = upload(client, access_level="top-secret")
    assert r.status_code == 422 and r.json()["code"] == "invalid_request"


def test_failed_parse_is_visible_via_api(client):
    r = upload(client, data=b"%PDF-1.4 broken", name="broken.pdf")
    assert r.status_code == 201 and r.json()["status"] == "failed"
    doc_id = r.json()["document_id"]
    assert client.get("/api/v1/documents", params={"status": "failed"}).json()["total"] == 1
    assert client.get(f"/api/v1/documents/{doc_id}/status").json()["error"]


def test_unknown_document_404(client):
    r = client.get("/api/v1/documents/does-not-exist")
    assert r.status_code == 404 and r.json()["code"] == "not_found"
