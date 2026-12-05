import pytest
from fastapi.testclient import TestClient

from app.main import create_app

from .conftest import sample

API = "/api/v1"


@pytest.fixture
def client():
    return TestClient(create_app())


def upload(client, name, content_type="application/octet-stream", **kw):
    return client.post(f"{API}/documents", files={"file": (name, sample(name), content_type)}, **kw)


def test_full_flow(client):
    r = upload(client, "quarterly_report.pdf")
    assert r.status_code == 201 and r.json()["success"] is True
    doc = r.json()["data"]
    assert doc["page_count"] == 3 and doc["extraction_method"] == "pdf-text" and "stored_name" not in doc and "pages" not in doc
    did = doc["id"]

    listing = client.get(f"{API}/documents").json()
    assert listing["meta"] == {"page": 1, "limit": 20, "total": 1, "total_pages": 1} and listing["data"][0]["id"] == did
    assert client.get(f"{API}/documents/{did}").json()["data"]["title"] == "quarterly_report"
    pages = client.get(f"{API}/documents/{did}/text").json()["data"]
    assert [p["page"] for p in pages] == [1, 2, 3]
    assert len(client.get(f"{API}/documents/{did}/text?page=3").json()["data"]) == 1

    a = client.post(f"{API}/documents/{did}/ask", json={"question": "Where will the new office open?"}).json()["data"]
    assert a["found"] and "Lahore" in a["answer"] and a["citations"][0]["page"] == 3 and a["generated_by"] == "rules"
    nf = client.post(f"{API}/documents/ask", json={"question": "What is the CEO's salary?"}).json()["data"]
    assert nf["found"] is False and nf["citations"] == []

    hit = client.get(f"{API}/documents/search", params={"q": "supplier delay"}).json()["data"][0]
    assert hit["page"] == 2 and hit["document_id"] == did

    s1 = client.post(f"{API}/documents/{did}/summary").json()["data"]
    assert s1["cached"] is False and s1["summary"] and client.post(f"{API}/documents/{did}/summary").json()["data"]["cached"] is True
    assert client.get(f"{API}/documents/{did}").json()["data"]["summary"] == s1["summary"]

    f = client.get(f"{API}/documents/{did}/file")
    assert f.status_code == 200 and f.headers["content-type"] == "application/pdf" and f.content == sample("quarterly_report.pdf")
    assert f.headers["x-content-type-options"] == "nosniff" and "quarterly_report.pdf" in f.headers["content-disposition"]

    assert client.delete(f"{API}/documents/{did}").json()["message"] == "Document deleted"
    gone = client.get(f"{API}/documents/{did}")
    assert gone.status_code == 404 and gone.json()["code"] == "DOCUMENT_NOT_FOUND" and gone.json()["success"] is False


def test_error_responses_use_team_envelope(client):
    r = client.post(f"{API}/documents", files={"file": ("virus.exe", b"MZ", "application/octet-stream")},
                    headers={"X-Request-ID": "abc123"})
    body = r.json()
    assert r.status_code == 415 and body == {"success": False, "code": "UNSUPPORTED_FILE_TYPE", "message": body["message"],
                                             "errors": None, "request_id": "abc123"} and r.headers["x-request-id"] == "abc123"
    assert client.post(f"{API}/documents", files={"file": ("e.txt", b"", "text/plain")}).json()["code"] == "EMPTY_FILE"
    v = client.post(f"{API}/documents/ask", json={"question": ""})
    assert v.status_code == 422 and v.json()["code"] == "VALIDATION_ERROR" and v.json()["errors"][0]["field"].endswith("question")
    assert client.get(f"{API}/documents/search").status_code == 422


def test_duplicate_and_size_limit(client, monkeypatch):
    assert upload(client, "meeting_minutes.txt").status_code == 201
    dup = upload(client, "meeting_minutes.txt")
    assert dup.status_code == 409 and dup.json()["code"] == "DOCUMENT_DUPLICATE"
    monkeypatch.setenv("DOC_MAX_UPLOAD_MB", "1")
    big = client.post(f"{API}/documents", files={"file": ("big.txt", b"hello world " * 200000, "text/plain")})
    assert big.status_code == 413 and big.json()["code"] == "FILE_TOO_LARGE"


def test_scoped_questions_and_status(client):
    a = upload(client, "meeting_minutes.txt").json()["data"]["id"]
    b = upload(client, "quarterly_report.pdf").json()["data"]["id"]
    q = {"question": "When is the launch date?"}
    assert client.post(f"{API}/documents/{b}/ask", json=q).json()["data"]["found"] is False
    assert client.post(f"{API}/documents/ask", json={**q, "document_ids": [a]}).json()["data"]["found"] is True
    assert client.post(f"{API}/documents/ask", json={**q, "document_ids": ["nope"]}).status_code == 404
    st = client.get(f"{API}/documents/status").json()["data"]
    assert st["llm"] == "rules" and ".pdf" in st["supported_types"] and st["ocr_available"] in (True, False)
    assert client.get(f"{API}/documents", params={"search": "minutes"}).json()["meta"]["total"] == 1
    assert client.get(f"{API}/documents", params={"limit": 1, "page": 2}).json()["data"][0]["id"] in (a, b)


def test_scanned_files_through_the_api(client):
    from docint.extract import ocr_available
    if not ocr_available():
        pytest.skip("Tesseract is not installed")
    d = upload(client, "invoice_scan.png", "image/png").json()["data"]
    assert d["extraction_method"] == "image-ocr" and d["ocr_confidence"] > 80
    a = client.post(f"{API}/documents/{d['id']}/ask", json={"question": "What is the invoice number?"}).json()["data"]
    assert "INV-2041" in a["answer"]
