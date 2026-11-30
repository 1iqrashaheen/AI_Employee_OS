"""Local-disk file storage behind a small wrapper (so S3/R2 can replace it later).
Files get a generated name and are kept in a folder per company; the user's filename is never used."""
import os
import re
import uuid


class FileStore:
    def __init__(self, root: str):
        self.root = os.path.abspath(root)

    def _safe(self, part: str) -> str:
        return re.sub(r"[^A-Za-z0-9_-]", "_", part)[:64] or "default"

    def save(self, company_id: str, data: bytes, ext: str) -> str:
        rel = f"{self._safe(company_id)}/{uuid.uuid4().hex}{re.sub(r'[^a-z0-9.]', '', ext.lower())[:6]}"
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return rel

    def read(self, stored_name: str) -> bytes:
        with open(self._path(stored_name), "rb") as f:
            return f.read()

    def delete(self, stored_name: str) -> None:
        try:
            os.remove(self._path(stored_name))
        except FileNotFoundError:
            pass

    def exists(self, stored_name: str) -> bool:
        return os.path.exists(self._path(stored_name))

    def path(self, stored_name: str) -> str:
        return self._path(stored_name)

    def _path(self, stored_name: str) -> str:
        path = os.path.abspath(os.path.join(self.root, stored_name))
        if not path.startswith(self.root + os.sep):
            raise ValueError("path outside the storage folder")
        return path
