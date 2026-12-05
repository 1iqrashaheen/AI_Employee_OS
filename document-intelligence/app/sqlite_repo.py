"""SQLite storage for the standalone app (no PostgreSQL needed). Implements docint.repo.Repo."""
import json
import sqlite3
import threading
from typing import Optional

from docint.models import ChunkRec, Doc

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
  id TEXT PRIMARY KEY, company_id TEXT NOT NULL, title TEXT, filename TEXT, stored_name TEXT, file_type TEXT,
  size_bytes INTEGER, sha256 TEXT, status TEXT, page_count INTEGER, char_count INTEGER, chunk_count INTEGER,
  extraction_method TEXT, ocr_confidence REAL, warnings TEXT, pages TEXT, summary TEXT, key_points TEXT,
  summary_generated_by TEXT, uploaded_by TEXT, created_at TEXT);
CREATE INDEX IF NOT EXISTS ix_documents_company ON documents(company_id);
CREATE TABLE IF NOT EXISTS chunks (
  id INTEGER PRIMARY KEY AUTOINCREMENT, document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  company_id TEXT NOT NULL, chunk_index INTEGER, page INTEGER, text TEXT);
CREATE INDEX IF NOT EXISTS ix_chunks_company ON chunks(company_id, document_id);
"""
JSON_COLS = ("warnings", "pages", "key_points")


class SqliteRepo:
    def __init__(self, path: str):
        self.path, self._lock = path, threading.Lock()
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self):
        c = sqlite3.connect(self.path, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        return c

    @staticmethod
    def _doc(r) -> Doc:
        d = dict(r)
        for k in JSON_COLS:
            d[k] = json.loads(d[k]) if d[k] else []
        return Doc(**d)

    def add(self, doc: Doc, chunks: list) -> None:
        d = dict(doc.__dict__)
        for k in JSON_COLS:
            d[k] = json.dumps(d[k])
        cols = ",".join(d)
        with self._lock, self._conn() as c:
            c.execute(f"INSERT INTO documents ({cols}) VALUES ({','.join('?' * len(d))})", list(d.values()))
            c.executemany("INSERT INTO chunks (document_id, company_id, chunk_index, page, text) VALUES (?,?,?,?,?)",
                          [(doc.id, doc.company_id, ch.index, ch.page, ch.text) for ch in chunks])

    def get(self, company_id: str, doc_id: str) -> Optional[Doc]:
        with self._conn() as c:
            r = c.execute("SELECT * FROM documents WHERE id=? AND company_id=?", (doc_id, company_id)).fetchone()
        return self._doc(r) if r else None

    def list(self, company_id, search, status, offset, limit):
        where, args = "company_id=?", [company_id]
        if status:
            where += " AND status=?"; args.append(status)
        if search:
            where += " AND (lower(title) LIKE ? OR lower(filename) LIKE ?)"; args += [f"%{search.lower()}%"] * 2
        with self._conn() as c:
            total = c.execute(f"SELECT COUNT(*) FROM documents WHERE {where}", args).fetchone()[0]
            rows = c.execute(f"SELECT * FROM documents WHERE {where} ORDER BY created_at DESC LIMIT ? OFFSET ?",
                             args + [limit, offset]).fetchall()
        return [self._doc(r) for r in rows], total

    def delete(self, company_id: str, doc_id: str) -> bool:
        with self._lock, self._conn() as c:
            return c.execute("DELETE FROM documents WHERE id=? AND company_id=?", (doc_id, company_id)).rowcount > 0

    def chunks(self, company_id: str, doc_ids: Optional[list]) -> list:
        q = ("SELECT c.document_id, d.title, c.chunk_index, c.page, c.text FROM chunks c "
             "JOIN documents d ON d.id=c.document_id WHERE c.company_id=?")
        args = [company_id]
        if doc_ids is not None:
            q += f" AND c.document_id IN ({','.join('?' * len(doc_ids))})"; args += list(doc_ids)
        with self._conn() as c:
            rows = c.execute(q + " ORDER BY c.document_id, c.chunk_index", args).fetchall()
        return [ChunkRec(r[0], r[1], r[2], r[3], r[4]) for r in rows]

    def set_summary(self, company_id, doc_id, summary, key_points, generated_by) -> None:
        with self._lock, self._conn() as c:
            c.execute("UPDATE documents SET summary=?, key_points=?, summary_generated_by=? WHERE id=? AND company_id=?",
                      (summary, json.dumps(key_points), generated_by, doc_id, company_id))

    def find_by_hash(self, company_id: str, sha256: str) -> Optional[Doc]:
        with self._conn() as c:
            r = c.execute("SELECT * FROM documents WHERE company_id=? AND sha256=?", (company_id, sha256)).fetchone()
        return self._doc(r) if r else None
