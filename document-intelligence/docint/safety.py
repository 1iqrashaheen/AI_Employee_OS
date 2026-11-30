"""Upload safety: allowed types only, checked by file signature (not just the extension), size limit,
no empty/corrupt files, and the user's filename is never used on disk."""
import io
import os
import re
import zipfile
from dataclasses import dataclass

from .config import get_settings
from .errors import DocIntError

ALLOWED = {".txt": "txt", ".docx": "docx", ".pdf": "pdf", ".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg"}
CONTENT_TYPES = {"txt": "text/plain", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                 "pdf": "application/pdf", "png": "image/png", "jpeg": "image/jpeg"}
MAX_UNZIPPED = 100 * 1024 * 1024        # guards against zip bombs inside .docx


@dataclass
class Validated:
    file_type: str
    ext: str
    content_type: str


def sanitize_filename(name: str | None) -> str:
    base = os.path.basename((name or "").replace("\\", "/"))
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip()
    return (base[-120:] if base else "document")


def detect_type(data: bytes) -> str | None:
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                    raise DocIntError(422, "FILE_CORRUPT", "The file expands to an unreasonable size.")
                return "docx" if "word/document.xml" in z.namelist() else None
        except zipfile.BadZipFile:
            return None
    head = data[:8192]
    if b"\x00" not in head:
        try:
            head.decode("utf-8")
            return "txt"
        except UnicodeDecodeError:
            printable = sum(1 for b in head if b in (9, 10, 13) or 32 <= b < 127 or b >= 160)
            if head and printable / len(head) > 0.95:
                return "txt"          # legacy single-byte encodings (cp1252 / latin-1)
    return None


def validate_upload(filename: str | None, data: bytes) -> Validated:
    s = get_settings()
    ext = os.path.splitext(sanitize_filename(filename))[1].lower()
    if ext not in ALLOWED:
        raise DocIntError(415, "UNSUPPORTED_FILE_TYPE", f"Allowed file types: {', '.join(sorted(ALLOWED))}.")
    if not data:
        raise DocIntError(422, "EMPTY_FILE", "The file is empty.")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise DocIntError(413, "FILE_TOO_LARGE", f"The file is larger than {s.max_upload_mb} MB.")
    detected = detect_type(data)
    if detected is None:
        raise DocIntError(422, "FILE_CORRUPT", "The file is corrupted or is not a supported document.")
    if detected != ALLOWED[ext]:
        raise DocIntError(415, "FILE_TYPE_MISMATCH", f"The file extension is {ext} but the content looks like {detected}.")
    return Validated(detected, ext, CONTENT_TYPES[detected])
