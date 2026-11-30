"""Glue between the Document Intelligence core (app/docint) and the shared database."""
import math
import os
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import delete, select, func
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR
from app.db.query import contains
from app.docint.models import ChunkRec, Doc
from app.docint.service import DocumentService
from app.docint.storage import FileStore
from app.models.document import Document, DocumentChunk

try:                                              # the team reads GEMINI_API_KEY from .env (see crm_ai_service)
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
except Exception:                                 # pragma: no cover
    pass


def _uuid(value) -> Optional[uuid.UUID]:
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except (ValueError, TypeError):
        return None


def _to_doc(row: Document, with_pages: bool) -> Doc:
    return Doc(
        id=str(row.id), company_id=str(row.company_id), title=row.title, filename=row.filename,
        stored_name=row.stored_name, file_type=row.file_type, size_bytes=row.size_bytes, sha256=row.sha256,
        status=row.status, page_count=row.page_count, char_count=row.char_count, chunk_count=row.chunk_count,
        extraction_method=row.extraction_method, ocr_confidence=row.ocr_confidence, warnings=list(row.warnings or []),
        pages=list(row.pages or []) if with_pages else [], summary=row.summary, key_points=list(row.key_points or []),
        summary_generated_by=row.summary_generated_by,
        uploaded_by=str(row.uploaded_by) if row.uploaded_by else None,
        created_at=row.created_at.isoformat() if row.created_at else "")


class SqlRepo:
    """docint.repo.Repo on SQLAlchemy. Every query filters by company_id; an id from another company is 'not found'."""

    def __init__(self, db: Session):
        self.db = db

    def _row(self, company_id: str, doc_id: str) -> Optional[Document]:
        cid, did = _uuid(company_id), _uuid(doc_id)
        if cid is None or did is None:
            return None
        return self.db.scalar(select(Document).where(Document.id == did, Document.company_id == cid))

    def add(self, doc: Doc, chunks: list) -> None:
        cid, did = _uuid(doc.company_id), _uuid(doc.id)
        row = Document(
            id=did, company_id=cid, uploaded_by=_uuid(doc.uploaded_by), title=doc.title, filename=doc.filename,
            stored_name=doc.stored_name, file_type=doc.file_type, size_bytes=doc.size_bytes, sha256=doc.sha256,
            status=doc.status, page_count=doc.page_count, char_count=doc.char_count, chunk_count=doc.chunk_count,
            extraction_method=doc.extraction_method, ocr_confidence=doc.ocr_confidence, warnings=doc.warnings,
            pages=doc.pages, summary=doc.summary, key_points=doc.key_points, summary_generated_by=doc.summary_generated_by,
            created_at=datetime.fromisoformat(doc.created_at))
        self.db.add(row)
        self.db.add_all(DocumentChunk(document_id=did, company_id=cid, chunk_index=c.index, page_number=c.page, text=c.text)
                        for c in chunks)
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def get(self, company_id, doc_id):
        row = self._row(company_id, doc_id)
        return _to_doc(row, True) if row else None

    def list(self, company_id, search, status, offset, limit):
        cid = _uuid(company_id)
        where = [Document.company_id == cid]
        if status:
            where.append(Document.status == status)
        if search and search.strip():
            where.append(contains(Document.title, search) | contains(Document.filename, search))
        total = self.db.scalar(select(func.count()).select_from(Document).where(*where)) or 0
        rows = self.db.scalars(select(Document).where(*where).order_by(Document.created_at.desc(), Document.id)
                               .limit(limit).offset(offset))
        return [_to_doc(r, False) for r in rows], total

    def delete(self, company_id, doc_id):
        row = self._row(company_id, doc_id)
        if row is None:
            return False
        self.db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == row.id))   # explicit: works without FK pragma
        self.db.delete(row)
        self.db.commit()
        return True

    def chunks(self, company_id, doc_ids):
        stmt = (select(DocumentChunk.document_id, Document.title, DocumentChunk.chunk_index, DocumentChunk.page_number,
                       DocumentChunk.text)
                .join(Document, Document.id == DocumentChunk.document_id)
                .where(DocumentChunk.company_id == _uuid(company_id))
                .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index))
        if doc_ids is not None:
            stmt = stmt.where(DocumentChunk.document_id.in_([_uuid(i) for i in doc_ids if _uuid(i)]))
        return [ChunkRec(str(r[0]), r[1], r[2], r[3], r[4]) for r in self.db.execute(stmt)]

    def set_summary(self, company_id, doc_id, summary, key_points, generated_by):
        row = self._row(company_id, doc_id)
        if row is not None:
            row.summary, row.key_points, row.summary_generated_by = summary, key_points, generated_by
            self.db.commit()

    def find_by_hash(self, company_id, sha256):
        row = self.db.scalar(select(Document).where(Document.company_id == _uuid(company_id), Document.sha256 == sha256))
        return _to_doc(row, False) if row else None


def get_service(db: Session) -> DocumentService:
    root = os.getenv("DOC_STORAGE_DIR") or str(BASE_DIR / "storage" / "documents")
    return DocumentService(SqlRepo(db), FileStore(root))
