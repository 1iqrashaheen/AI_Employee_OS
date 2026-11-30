"""Tests for the Document Intelligence endpoints on the shared backend (SQLite test database)."""
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import func, select

from app.main import app
from app.models.document import Document, DocumentChunk

SAMPLES = Path(__file__).parent / "samples"
PW = "Str0ngPass123"


@pytest.fixture(autouse=True)
def doc_env(monkeypatch, tmp_path):
    monkeypatch.setenv("DOC_STORAGE_DIR", str(tmp_path / "files"))
    monkeypatch.setenv("DOC_LLM", "off")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("DOC_MAX_UPLOAD_MB", raising=False)


def register(client, company, email):
    r = client.post("/api/v1/auth/register", json={"company_name": company, "full_name": f"{company} Admin",
                                                    "email": email, "password": PW})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['data']['access_token']}"}


def make_member(client, admin_headers, email):
    r = client.post("/api/v1/users", headers=admin_headers, json={"full_name": "Member One", "email": email,
                                                                   "password": PW, "role": "member"})
    assert r.status_code == 201, r.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": PW})
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


@pytest.fixture
def admin(client):
    return register(client, "Acme", "admin@acme.example.com")


def up(client, headers, name, **kw):
    return client.post("/api/v1/documents", headers=headers, files={"file": (name, (SAMPLES / name).read_bytes())}, **kw)


def test_routes_are_registered_once():
    paths = app.openapi()["paths"]
    assert {"/api/v1/documents", "/api/v1/documents/search", "/api/v1/documents/ask", "/api/v1/documents/{document_id}",
            "/api/v1/documents/{document_id}/ask", "/api/v1/documents/{document_id}/summary",
            "/api/v1/documents/{document_id}/text", "/api/v1/documents/{document_id}/file",
            "/api/v1/documents/status"} <= set(paths)
    assert [m for m in paths["/api/v1/documents"] if m in {"get", "post"}] == ["post", "get"] or \
        set(paths["/api/v1/documents"]) >= {"get", "post"}


def test_every_endpoint_requires_login(client):
    assert client.get("/api/v1/documents").status_code == 401
    assert client.post("/api/v1/documents/ask", json={"question": "x"}).status_code == 401
    r = client.post("/api/v1/documents", files={"file": ("a.txt", b"hello")})
    assert r.status_code == 401 and r.json()["success"] is False and r.json()["code"] == "AUTH_REQUIRED"


def test_upload_read_ask_search_summary_download_delete(client, admin):
    r = up(client, admin, "quarterly_report.pdf")
    assert r.status_code == 201 and r.json()["success"] is True
    doc = r.json()["data"]
    assert doc["page_count"] == 3 and doc["chunk_count"] == 3 and doc["uploaded_by"] and "stored_name" not in doc
    did = doc["id"]

    lst = client.get("/api/v1/documents", headers=admin).json()
    assert lst["meta"] == {"page": 1, "limit": 20, "total": 1, "total_pages": 1} and lst["data"][0]["id"] == did
    assert client.get("/api/v1/documents?search=quarterly", headers=admin).json()["meta"]["total"] == 1
    assert client.get("/api/v1/documents?search=zzz", headers=admin).json()["meta"]["total"] == 0
    assert [p["page"] for p in client.get(f"/api/v1/documents/{did}/text", headers=admin).json()["data"]] == [1, 2, 3]

    a = client.post(f"/api/v1/documents/{did}/ask", headers=admin, json={"question": "Where will the new office open?"}).json()["data"]
    assert a["found"] and "Lahore" in a["answer"] and a["citations"][0]["page"] == 3
    nf = client.post("/api/v1/documents/ask", headers=admin, json={"question": "What is the CEO's salary?"}).json()["data"]
    assert nf["found"] is False
    assert client.get("/api/v1/documents/search?q=supplier", headers=admin).json()["data"][0]["page"] == 2

    s = client.post(f"/api/v1/documents/{did}/summary", headers=admin).json()["data"]
    assert s["cached"] is False and client.post(f"/api/v1/documents/{did}/summary", headers=admin).json()["data"]["cached"] is True
    assert client.get(f"/api/v1/documents/{did}", headers=admin).json()["data"]["summary"] == s["summary"]

    f = client.get(f"/api/v1/documents/{did}/file", headers=admin)
    assert f.status_code == 200 and f.content == (SAMPLES / "quarterly_report.pdf").read_bytes()
    assert f.headers["x-content-type-options"] == "nosniff"

    assert client.delete(f"/api/v1/documents/{did}", headers=admin).json()["message"] == "Document deleted"
    assert client.get(f"/api/v1/documents/{did}", headers=admin).status_code == 404


def test_all_supported_types_upload(client, admin):
    for name, method in [("employee_handbook.docx", "docx"), ("meeting_minutes.txt", "txt")]:
        r = up(client, admin, name)
        assert r.status_code == 201 and r.json()["data"]["extraction_method"] == method
    from app.docint.extract import ocr_available
    if ocr_available():
        d = up(client, admin, "invoice_scan.png").json()["data"]
        assert d["extraction_method"] == "image-ocr"


def test_companies_cannot_see_each_others_documents(client, admin):
    did = up(client, admin, "meeting_minutes.txt").json()["data"]["id"]
    other = register(client, "Globex", "admin@globex.example.com")
    for resp in (client.get(f"/api/v1/documents/{did}", headers=other),
                 client.get(f"/api/v1/documents/{did}/text", headers=other),
                 client.get(f"/api/v1/documents/{did}/file", headers=other),
                 client.post(f"/api/v1/documents/{did}/summary", headers=other),
                 client.post(f"/api/v1/documents/{did}/ask", headers=other, json={"question": "When is the launch date?"}),
                 client.delete(f"/api/v1/documents/{did}", headers=other)):
        assert resp.status_code == 404 and resp.json()["code"] == "DOCUMENT_NOT_FOUND"
    assert client.get("/api/v1/documents", headers=other).json()["meta"]["total"] == 0
    assert client.get("/api/v1/documents/search?q=launch", headers=other).json()["data"] == []
    a = client.post("/api/v1/documents/ask", headers=other, json={"question": "When is the launch date?"}).json()["data"]
    assert a["found"] is False
    assert up(client, other, "meeting_minutes.txt").status_code == 201          # same file in another company is fine
    assert client.get(f"/api/v1/documents/{did}", headers=admin).status_code == 200


def test_only_uploader_manager_or_admin_can_delete(client, admin):
    member = make_member(client, admin, "member@acme.example.com")
    other_member = None
    admin_doc = up(client, admin, "meeting_minutes.txt").json()["data"]["id"]
    own_doc = up(client, member, "quarterly_report.pdf").json()["data"]["id"]
    denied = client.delete(f"/api/v1/documents/{admin_doc}", headers=member)
    assert denied.status_code == 403 and denied.json()["code"] == "FORBIDDEN"
    assert client.delete(f"/api/v1/documents/{own_doc}", headers=member).status_code == 200
    assert client.get(f"/api/v1/documents/{admin_doc}", headers=member).status_code == 200   # members can still read


def test_upload_errors_use_team_error_format(client, admin, monkeypatch):
    r = client.post("/api/v1/documents", headers=admin, files={"file": ("virus.exe", b"MZ")})
    assert r.status_code == 415 and r.json()["code"] == "UNSUPPORTED_FILE_TYPE" and r.json()["success"] is False
    assert client.post("/api/v1/documents", headers=admin, files={"file": ("e.txt", b"")}).json()["code"] == "EMPTY_FILE"
    assert up(client, admin, "meeting_minutes.txt").status_code == 201
    dup = up(client, admin, "meeting_minutes.txt")
    assert dup.status_code == 409 and dup.json()["code"] == "DOCUMENT_DUPLICATE"
    mismatch = client.post("/api/v1/documents", headers=admin, files={"file": ("fake.txt", (SAMPLES / "quarterly_report.pdf").read_bytes())})
    assert mismatch.status_code == 415 and mismatch.json()["code"] == "FILE_TYPE_MISMATCH"
    monkeypatch.setenv("DOC_MAX_UPLOAD_MB", "1")
    big = client.post("/api/v1/documents", headers=admin, files={"file": ("big.txt", b"hello world " * 200000)})
    assert big.status_code == 413 and big.json()["code"] == "FILE_TOO_LARGE"
    bad_id = client.get("/api/v1/documents/not-a-uuid", headers=admin)
    assert bad_id.status_code == 422
    assert client.post("/api/v1/documents/ask", headers=admin, json={"question": ""}).status_code == 422


def test_ask_scope_and_unknown_document(client, admin):
    a = up(client, admin, "meeting_minutes.txt").json()["data"]["id"]
    b = up(client, admin, "quarterly_report.pdf").json()["data"]["id"]
    q = {"question": "When is the launch date?"}
    assert client.post(f"/api/v1/documents/{b}/ask", headers=admin, json=q).json()["data"]["found"] is False
    assert client.post("/api/v1/documents/ask", headers=admin, json={**q, "document_ids": [a]}).json()["data"]["found"] is True
    ghost = "00000000-0000-0000-0000-000000000000"
    assert client.post("/api/v1/documents/ask", headers=admin, json={**q, "document_ids": [ghost]}).status_code == 404


def test_delete_removes_chunks_and_file(client, admin, db_session, tmp_path):
    did = up(client, admin, "quarterly_report.pdf").json()["data"]["id"]
    assert db_session.scalar(select(func.count()).select_from(DocumentChunk)) == 3
    assert any((tmp_path / "files").rglob("*.pdf"))
    client.delete(f"/api/v1/documents/{did}", headers=admin)
    db_session.expire_all()
    assert db_session.scalar(select(func.count()).select_from(DocumentChunk)) == 0
    assert db_session.scalar(select(func.count()).select_from(Document)) == 0
    assert not any((tmp_path / "files").rglob("*.pdf"))


def test_status_endpoint(client, admin):
    st = client.get("/api/v1/documents/status", headers=admin).json()["data"]
    assert st["llm"] == "rules" and ".pdf" in st["supported_types"]


def test_migration_chain_has_a_single_head():
    root = Path(__file__).resolve().parents[1]
    script = ScriptDirectory.from_config(Config(str(root / "alembic.ini")))
    heads = script.get_heads()
    assert len(heads) == 1, f"several migration heads: {heads} - rebase the newest migration onto the other"
    rev = script.get_revision("d0c1a7e5b9f3")
    assert rev is not None and rev.down_revision == "f82bc50ca6ad"
