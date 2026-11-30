"""All Document Intelligence behaviour in one place, independent of web framework and database."""
import hashlib
import uuid
from datetime import datetime, timezone
from typing import Optional

from .chunking import chunk_pages
from .cleaning import clean_text
from .config import get_settings
from .errors import DocIntError
from .extract import extract, ocr_available
from .llm import get_llm
from .models import ChunkRec, Doc
from .qa import Answer, answer_question
from .repo import Repo
from .safety import ALLOWED, sanitize_filename, validate_upload
from .search import BM25Index, snippet
from .storage import FileStore
from .summarize import summarize


class DocumentService:
    def __init__(self, repo: Repo, store: Optional[FileStore] = None, llm="auto"):
        self.repo = repo
        self.store = store or FileStore(get_settings().storage_dir)
        self._llm = llm                      # "auto" = Gemini when configured; None = rules only; or any object with generate()

    @property
    def llm(self):
        return get_llm() if self._llm == "auto" else self._llm

    def _doc(self, company_id: str, doc_id: str) -> Doc:
        d = self.repo.get(company_id, doc_id)
        if d is None:
            raise DocIntError(404, "DOCUMENT_NOT_FOUND", "Document not found.")
        return d

    # ---- upload ----
    def upload(self, company_id: str, user_id: Optional[str], filename: Optional[str], data: bytes,
               title: Optional[str] = None) -> Doc:
        s = get_settings()
        v = validate_upload(filename, data)
        digest = hashlib.sha256(data).hexdigest()
        if self.repo.find_by_hash(company_id, digest):
            raise DocIntError(409, "DOCUMENT_DUPLICATE", "This exact file has already been uploaded.")
        ex = extract(data, v.file_type)
        pages = [(p.page, clean_text(p.text)) for p in ex.pages]
        pages = [(n, t) for n, t in pages if t]
        if not pages:
            raise DocIntError(422, "NO_TEXT_FOUND", "The document contains no readable text.")
        name = sanitize_filename(filename)
        doc_id = str(uuid.uuid4())
        doc_title = (title or "").strip()[:200] or name.rsplit(".", 1)[0][:200] or name
        chunks = [ChunkRec(doc_id, doc_title, c.index, c.page, c.text)
                  for c in chunk_pages(pages, s.chunk_size, s.chunk_overlap)]
        doc = Doc(id=doc_id, company_id=company_id, title=doc_title, filename=name, stored_name="",
                  file_type=v.file_type, size_bytes=len(data), sha256=digest, status="processed",
                  page_count=ex.page_count, char_count=sum(len(t) for _, t in pages), chunk_count=len(chunks),
                  extraction_method=ex.method, ocr_confidence=ex.ocr_confidence, warnings=list(ex.warnings),
                  pages=[{"page": n, "text": t} for n, t in pages], uploaded_by=user_id,
                  created_at=datetime.now(timezone.utc).isoformat())
        doc.stored_name = self.store.save(company_id, data, v.ext)
        try:
            self.repo.add(doc, chunks)
        except Exception:
            self.store.delete(doc.stored_name)
            raise
        return doc

    # ---- read ----
    def get(self, company_id: str, doc_id: str) -> Doc:
        return self._doc(company_id, doc_id)

    def list_documents(self, company_id: str, search: Optional[str] = None, status: Optional[str] = None,
                       page: int = 1, limit: int = 20) -> tuple:
        return self.repo.list(company_id, search, status, (page - 1) * limit, limit)

    def text(self, company_id: str, doc_id: str, page: Optional[int] = None) -> list:
        pages = self._doc(company_id, doc_id).pages
        if page is not None:
            pages = [p for p in pages if p["page"] == page]
            if not pages:
                raise DocIntError(404, "PAGE_NOT_FOUND", "That page does not exist in this document.")
        return pages

    def delete(self, company_id: str, doc_id: str) -> None:
        d = self._doc(company_id, doc_id)
        self.repo.delete(company_id, doc_id)
        self.store.delete(d.stored_name)

    # ---- intelligence ----
    def summary(self, company_id: str, doc_id: str, refresh: bool = False) -> dict:
        d = self._doc(company_id, doc_id)
        if d.summary and not refresh:
            return {"document_id": d.id, "summary": d.summary, "key_points": d.key_points,
                    "generated_by": d.summary_generated_by or "rules", "cached": True, "warnings": []}
        text = "\n\n".join(p["text"] for p in d.pages)
        sm = summarize(text, self.llm)
        self.repo.set_summary(company_id, doc_id, sm.summary, sm.key_points, sm.generated_by)
        return {"document_id": d.id, "summary": sm.summary, "key_points": sm.key_points,
                "generated_by": sm.generated_by, "cached": False, "warnings": sm.warnings}

    def _scope(self, company_id: str, document_ids: Optional[list]) -> Optional[list]:
        if document_ids:
            for i in document_ids:
                self._doc(company_id, i)                 # 404 for anything outside this company
            return list(document_ids)
        return None

    def ask(self, company_id: str, question: str, document_ids: Optional[list] = None) -> Answer:
        question = (question or "").strip()
        if not question:
            raise DocIntError(422, "EMPTY_QUESTION", "Please enter a question.")
        scope = self._scope(company_id, document_ids)
        return answer_question(question, self.repo.chunks(company_id, scope), self.llm)

    def search(self, company_id: str, query: str, document_id: Optional[str] = None, limit: int = 10) -> list:
        query = (query or "").strip()
        if not query:
            raise DocIntError(422, "EMPTY_QUERY", "Please enter something to search for.")
        scope = self._scope(company_id, [document_id] if document_id else None)
        chunks = self.repo.chunks(company_id, scope)
        return [{"document_id": h.chunk.document_id, "document_title": h.chunk.document_title,
                 "chunk_index": h.chunk.index, "page": h.chunk.page, "score": round(h.score, 3),
                 "snippet": snippet(h.chunk.text, query)} for h in BM25Index(chunks).search(query, limit)]

    def capabilities(self) -> dict:
        s = get_settings()
        llm = self.llm
        return {"ocr_available": bool(s.ocr_enabled and ocr_available()), "ocr_lang": s.ocr_lang,
                "llm": llm.name if llm else "rules", "llm_model": getattr(llm, "model", "") if llm else "",
                "supported_types": sorted(ALLOWED), "max_upload_mb": s.max_upload_mb, "max_pages": s.max_pages}
