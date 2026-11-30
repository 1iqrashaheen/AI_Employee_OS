"""Standalone Document Intelligence API (port 8002 by default): SQLite + local files, no login.
Same URLs and response shapes as the shared backend, so the frontend can use either.
    uvicorn app.main:app --port 8002"""
import math
import os
import uuid
from typing import Annotated, Any, Optional

from fastapi import FastAPI, File, Form, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from docint.config import get_settings
from docint.errors import DocIntError
from docint.safety import CONTENT_TYPES
from docint.schemas import (AnswerOut, AskRequest, CapabilitiesOut, CitationOut, DocumentOut, PageOut, SearchHitOut,
                            SummaryOut, doc_out)
from docint.service import DocumentService
from docint.storage import FileStore

from .sqlite_repo import SqliteRepo

COMPANY = "default"                       # the standalone app has a single workspace and no login
API = "/api/v1"


def build_service() -> DocumentService:
    s = get_settings()
    return DocumentService(SqliteRepo(os.getenv("DOC_DB_PATH", "./storage/documents.db")), FileStore(s.storage_dir))


def ok(data: Any, message: str = "Success", meta: Optional[dict] = None, status: int = 200) -> JSONResponse:
    body = {"success": True, "message": message, "data": data}
    if meta is not None:
        body["meta"] = meta
    return JSONResponse(status_code=status, content=body)


def create_app(service: Optional[DocumentService] = None) -> FastAPI:
    app = FastAPI(title="Document Intelligence (standalone)", version="1.0.0")
    app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000").split(","),
                       allow_methods=["*"], allow_headers=["*"])
    holder = {"svc": service}

    def svc() -> DocumentService:
        if holder["svc"] is None:
            os.makedirs(os.path.dirname(os.getenv("DOC_DB_PATH", "./storage/documents.db")) or ".", exist_ok=True)
            holder["svc"] = build_service()
        return holder["svc"]

    @app.middleware("http")
    async def request_id(request: Request, call_next):
        request.state.request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        resp = await call_next(request)
        resp.headers["X-Request-ID"] = request.state.request_id
        return resp

    def err(request: Request, status: int, code: str, message: str, errors=None) -> JSONResponse:
        return JSONResponse(status_code=status, content={"success": False, "code": code, "message": message,
                                                         "errors": errors, "request_id": getattr(request.state, "request_id", None)})

    @app.exception_handler(DocIntError)
    async def _docint(request: Request, e: DocIntError):
        return err(request, e.status, e.code, e.message)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, e: RequestValidationError):
        return err(request, 422, "VALIDATION_ERROR", "Request validation failed.",
                   [{"field": ".".join(str(x) for x in i["loc"]), "message": i["msg"]} for i in e.errors()])

    @app.get(f"{API}/health")
    def health():
        return ok({"status": "ok"})

    @app.get(f"{API}/documents/status")
    def status():
        return ok(CapabilitiesOut(**svc().capabilities()).model_dump())

    @app.post(f"{API}/documents")
    async def upload(file: UploadFile = File(...), title: Annotated[Optional[str], Form(max_length=200)] = None):
        data = await file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)      # never read more than the limit + 1
        doc = svc().upload(COMPANY, None, file.filename, data, title)
        return ok(doc_out(doc).model_dump(), "Document uploaded and processed", status=201)

    @app.get(f"{API}/documents")
    def list_documents(page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=100),
                       search: Optional[str] = Query(None, max_length=100), status: Optional[str] = None):
        docs, total = svc().list_documents(COMPANY, search, status, page, limit)
        return ok([doc_out(d).model_dump() for d in docs], meta={"page": page, "limit": limit, "total": total,
                                                                  "total_pages": max(1, math.ceil(total / limit))})

    @app.get(f"{API}/documents/search")
    def search(q: str = Query(..., min_length=1, max_length=200), document_id: Optional[str] = None,
               limit: int = Query(10, ge=1, le=50)):
        return ok([SearchHitOut(**h).model_dump() for h in svc().search(COMPANY, q, document_id, limit)])

    @app.post(f"{API}/documents/ask")
    def ask_all(body: AskRequest):
        return _answer(body.question, svc().ask(COMPANY, body.question, body.document_ids))

    @app.get(f"{API}/documents/{{document_id}}")
    def get_document(document_id: str):
        return ok(doc_out(svc().get(COMPANY, document_id)).model_dump())

    @app.get(f"{API}/documents/{{document_id}}/text")
    def text(document_id: str, page: Optional[int] = Query(None, ge=1)):
        return ok([PageOut(**p).model_dump() for p in svc().text(COMPANY, document_id, page)])

    @app.get(f"{API}/documents/{{document_id}}/file")
    def download(document_id: str):
        d = svc().get(COMPANY, document_id)
        return FileResponse(svc().store.path(d.stored_name), media_type=CONTENT_TYPES[d.file_type], filename=d.filename,
                            headers={"X-Content-Type-Options": "nosniff"})

    @app.post(f"{API}/documents/{{document_id}}/summary")
    def summary(document_id: str, refresh: bool = False):
        return ok(SummaryOut(**svc().summary(COMPANY, document_id, refresh)).model_dump())

    @app.post(f"{API}/documents/{{document_id}}/ask")
    def ask_one(document_id: str, body: AskRequest):
        return _answer(body.question, svc().ask(COMPANY, body.question, [document_id]))

    @app.delete(f"{API}/documents/{{document_id}}")
    def delete(document_id: str):
        svc().delete(COMPANY, document_id)
        return ok(None, "Document deleted")

    def _answer(question: str, a):
        return ok(AnswerOut(question=question, answer=a.answer, found=a.found, generated_by=a.generated_by,
                            warnings=a.warnings, citations=[CitationOut(**c.__dict__) for c in a.citations]).model_dump())

    return app


app = create_app()
