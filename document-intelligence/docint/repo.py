"""Storage interface used by the service. Every method is scoped by company_id (tenant isolation).
MemoryRepo is for tests; app/sqlite_repo.py serves the standalone app; the shared-backend pack uses SQLAlchemy."""
from dataclasses import replace
from typing import Optional, Protocol

from .models import ChunkRec, Doc


class Repo(Protocol):
    def add(self, doc: Doc, chunks: list) -> None: ...
    def get(self, company_id: str, doc_id: str) -> Optional[Doc]: ...
    def list(self, company_id: str, search: Optional[str], status: Optional[str], offset: int, limit: int) -> tuple: ...
    def delete(self, company_id: str, doc_id: str) -> bool: ...
    def chunks(self, company_id: str, doc_ids: Optional[list]) -> list: ...
    def set_summary(self, company_id: str, doc_id: str, summary: str, key_points: list, generated_by: str) -> None: ...
    def find_by_hash(self, company_id: str, sha256: str) -> Optional[Doc]: ...


class MemoryRepo:
    def __init__(self):
        self.docs: dict[str, Doc] = {}
        self.chunk_rows: dict[str, list] = {}

    def add(self, doc, chunks):
        self.docs[doc.id] = doc
        self.chunk_rows[doc.id] = list(chunks)

    def get(self, company_id, doc_id):
        d = self.docs.get(doc_id)
        return replace(d) if d and d.company_id == company_id else None

    def list(self, company_id, search, status, offset, limit):
        rows = [d for d in self.docs.values() if d.company_id == company_id
                and (not status or d.status == status)
                and (not search or search.lower() in d.title.lower() or search.lower() in d.filename.lower())]
        rows.sort(key=lambda d: d.created_at, reverse=True)
        return [replace(d) for d in rows[offset:offset + limit]], len(rows)

    def delete(self, company_id, doc_id):
        if self.get(company_id, doc_id) is None:
            return False
        del self.docs[doc_id]
        self.chunk_rows.pop(doc_id, None)
        return True

    def chunks(self, company_id, doc_ids):
        out = []
        for d in self.docs.values():
            if d.company_id == company_id and (doc_ids is None or d.id in doc_ids):
                out.extend(self.chunk_rows.get(d.id, []))
        return out

    def set_summary(self, company_id, doc_id, summary, key_points, generated_by):
        d = self.docs[doc_id]
        d.summary, d.key_points, d.summary_generated_by = summary, key_points, generated_by

    def find_by_hash(self, company_id, sha256):
        return next((replace(d) for d in self.docs.values() if d.company_id == company_id and d.sha256 == sha256), None)
