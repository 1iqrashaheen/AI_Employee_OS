"""Settings come from environment variables and are read on every call, so tests can change them."""
import os
from dataclasses import dataclass


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    storage_dir: str
    max_upload_mb: int
    max_pages: int
    ocr_enabled: bool
    ocr_lang: str
    chunk_size: int
    chunk_overlap: float
    llm_mode: str            # "auto" (use Gemini when a key exists) or "off" (always use the rules fallback)
    gemini_api_key: str | None
    gemini_model: str


def get_settings() -> Settings:
    return Settings(
        storage_dir=os.getenv("DOC_STORAGE_DIR", "./storage/documents"),
        max_upload_mb=int(os.getenv("DOC_MAX_UPLOAD_MB", "15")),
        max_pages=int(os.getenv("DOC_MAX_PAGES", "200")),
        ocr_enabled=_bool("DOC_OCR_ENABLED", True),
        ocr_lang=os.getenv("DOC_OCR_LANG", "eng"),
        chunk_size=int(os.getenv("DOC_CHUNK_SIZE", "1000")),
        chunk_overlap=float(os.getenv("DOC_CHUNK_OVERLAP", "0.12")),
        llm_mode=os.getenv("DOC_LLM", "auto").lower(),
        gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),   # same default the CRM module uses
    )
