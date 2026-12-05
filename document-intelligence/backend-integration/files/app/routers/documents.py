"""Document Intelligence endpoints. All paths are under /api/v1/documents.
Every endpoint needs a logged-in user and only ever sees documents of the user's own company."""
import math
import uuid
from typing import Annotated, Optional

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import FileResponse

from app.core.exceptions import (AppException, BadRequestError, ConflictError, NotFoundError, PermissionDeniedError,
                                 UnprocessableError)
from app.dependencies.auth import CurrentUser
from app.dependencies.db import DbSession
from app.docint.config import get_settings
from app.docint.errors import DocIntError
from app.docint.safety import CONTENT_TYPES
from app.docint.schemas import (AnswerOut, AskRequest, CapabilitiesOut, CitationOut, DocumentOut, PageOut, SearchHitOut,
                                SummaryOut, doc_out)
from app.routers.responses import error_responses
from app.schemas.common import ApiResponse, PageMeta, PaginatedResponse
from app.services.document_service import get_service

router = APIRouter(prefix="/documents", tags=["Documents"])


class PayloadTooLargeError(AppException):
    status_code, code, message = 413, "PAYLOAD_TOO_LARGE", "The file is too large"


class UnsupportedMediaTypeError(AppException):
    status_code, code, message = 415, "UNSUPPORTED_MEDIA_TYPE", "Unsupported file type"


_ERRORS = {400: BadRequestError, 404: NotFoundError, 409: ConflictError, 413: PayloadTooLargeError,
           415: UnsupportedMediaTypeError, 422: UnprocessableError}


def call(fn, *args, **kwargs):
    """Runs a core function and turns its DocIntError into the team's standard error response."""
    try:
        return fn(*args, **kwargs)
    except DocIntError as e:
        raise _ERRORS.get(e.status, BadRequestError)(e.message, code=e.code) from None


def _answer(question: str, a) -> AnswerOut:
    return AnswerOut(question=question, answer=a.answer, found=a.found, generated_by=a.generated_by, warnings=a.warnings,
                     citations=[CitationOut(**c.__dict__) for c in a.citations])


@router.get("/status", response_model=ApiResponse[CapabilitiesOut], summary="What this server can do (OCR, AI)",
            responses=error_responses(401))
def status(actor: CurrentUser, db: DbSession):
    return ApiResponse[CapabilitiesOut](data=CapabilitiesOut(**get_service(db).capabilities()))


@router.post("", response_model=ApiResponse[DocumentOut], status_code=201, summary="Upload and process a document",
             responses={**error_responses(400, 401, 409, 422), 413: {"description": "File too large"},
                        415: {"description": "Unsupported or mismatching file type"}})
def upload_document(actor: CurrentUser, db: DbSession, file: Annotated[UploadFile, File()],
                    title: Annotated[Optional[str], Form(max_length=200)] = None):
    data = file.file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)     # never read more than the limit + 1 byte
    doc = call(get_service(db).upload, str(actor.company_id), str(actor.id), file.filename, data, title)
    return ApiResponse[DocumentOut](message="Document uploaded and processed", data=doc_out(doc))


@router.get("", response_model=PaginatedResponse[DocumentOut], summary="List documents",
            responses=error_responses(401, 422))
def list_documents(actor: CurrentUser, db: DbSession, page: Annotated[int, Query(ge=1)] = 1,
                   limit: Annotated[int, Query(ge=1, le=100)] = 20,
                   search: Annotated[Optional[str], Query(max_length=100, description="Matches title or file name")] = None,
                   status: Optional[str] = None):
    docs, total = get_service(db).list_documents(str(actor.company_id), search, status, page, limit)
    return PaginatedResponse[DocumentOut](data=[doc_out(d) for d in docs], meta=PageMeta(
        page=page, limit=limit, total=total, total_pages=math.ceil(total / limit)))


@router.get("/search", response_model=ApiResponse[list[SearchHitOut]], summary="Search inside all documents",
            responses=error_responses(401, 404, 422))
def search_documents(actor: CurrentUser, db: DbSession, q: Annotated[str, Query(min_length=1, max_length=200)],
                     document_id: Optional[uuid.UUID] = None, limit: Annotated[int, Query(ge=1, le=50)] = 10):
    hits = call(get_service(db).search, str(actor.company_id), q, str(document_id) if document_id else None, limit)
    return ApiResponse[list[SearchHitOut]](data=[SearchHitOut(**h) for h in hits])


@router.post("/ask", response_model=ApiResponse[AnswerOut], summary="Ask a question about your documents",
             responses=error_responses(401, 404, 422))
def ask_documents(payload: AskRequest, actor: CurrentUser, db: DbSession):
    a = call(get_service(db).ask, str(actor.company_id), payload.question, payload.document_ids)
    return ApiResponse[AnswerOut](data=_answer(payload.question, a))


@router.get("/{document_id}", response_model=ApiResponse[DocumentOut], summary="Get one document",
            responses=error_responses(401, 404, 422))
def get_document(document_id: uuid.UUID, actor: CurrentUser, db: DbSession):
    return ApiResponse[DocumentOut](data=doc_out(call(get_service(db).get, str(actor.company_id), str(document_id))))


@router.get("/{document_id}/text", response_model=ApiResponse[list[PageOut]], summary="Extracted text, page by page",
            responses=error_responses(401, 404, 422))
def document_text(document_id: uuid.UUID, actor: CurrentUser, db: DbSession,
                  page: Annotated[Optional[int], Query(ge=1)] = None):
    pages = call(get_service(db).text, str(actor.company_id), str(document_id), page)
    return ApiResponse[list[PageOut]](data=[PageOut(**p) for p in pages])


@router.get("/{document_id}/file", summary="Download the original file", responses=error_responses(401, 404, 422))
def download_document(document_id: uuid.UUID, actor: CurrentUser, db: DbSession):
    svc = get_service(db)
    d = call(svc.get, str(actor.company_id), str(document_id))
    return FileResponse(svc.store.path(d.stored_name), media_type=CONTENT_TYPES[d.file_type], filename=d.filename,
                        headers={"X-Content-Type-Options": "nosniff"})


@router.post("/{document_id}/summary", response_model=ApiResponse[SummaryOut], summary="Summary and key points",
             responses=error_responses(401, 404, 422))
def summarize_document(document_id: uuid.UUID, actor: CurrentUser, db: DbSession, refresh: bool = False):
    return ApiResponse[SummaryOut](data=SummaryOut(**call(get_service(db).summary, str(actor.company_id), str(document_id), refresh)))


@router.post("/{document_id}/ask", response_model=ApiResponse[AnswerOut], summary="Ask a question about one document",
             responses=error_responses(401, 404, 422))
def ask_document(document_id: uuid.UUID, payload: AskRequest, actor: CurrentUser, db: DbSession):
    a = call(get_service(db).ask, str(actor.company_id), payload.question, [str(document_id)])
    return ApiResponse[AnswerOut](data=_answer(payload.question, a))


@router.delete("/{document_id}", response_model=ApiResponse[None], summary="Delete a document (uploader, manager or admin)",
               responses=error_responses(401, 403, 404, 422))
def delete_document(document_id: uuid.UUID, actor: CurrentUser, db: DbSession):
    svc = get_service(db)
    d = call(svc.get, str(actor.company_id), str(document_id))
    if actor.role not in ("admin", "manager") and d.uploaded_by != str(actor.id):
        raise PermissionDeniedError("Only the uploader, a manager or an admin can delete this document.")
    call(svc.delete, str(actor.company_id), str(document_id))
    return ApiResponse[None](message="Document deleted")
