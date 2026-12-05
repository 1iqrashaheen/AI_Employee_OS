"""Pydantic models shared by the standalone app and the shared-backend router."""
from typing import Any, Optional

from pydantic import BaseModel, Field


class DocumentOut(BaseModel):
    id: str
    title: str
    filename: str
    file_type: str
    size_bytes: int
    status: str
    page_count: int
    char_count: int
    chunk_count: int
    extraction_method: str
    ocr_confidence: Optional[float] = None
    warnings: list[str] = []
    summary: Optional[str] = None
    key_points: list[str] = []
    summary_generated_by: Optional[str] = None
    uploaded_by: Optional[str] = None
    created_at: str


class PageOut(BaseModel):
    page: Optional[int] = None
    text: str


class SummaryOut(BaseModel):
    document_id: str
    summary: str
    key_points: list[str] = []
    generated_by: str
    cached: bool
    warnings: list[str] = []


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000)
    document_ids: Optional[list[str]] = Field(None, max_length=20)


class CitationOut(BaseModel):
    document_id: str
    document_title: str
    chunk_index: int
    page: Optional[int] = None
    snippet: str


class AnswerOut(BaseModel):
    question: str
    answer: str
    found: bool
    citations: list[CitationOut] = []
    generated_by: str
    warnings: list[str] = []


class SearchHitOut(BaseModel):
    document_id: str
    document_title: str
    chunk_index: int
    page: Optional[int] = None
    score: float
    snippet: str


class CapabilitiesOut(BaseModel):
    ocr_available: bool
    ocr_lang: str
    llm: str
    llm_model: str
    supported_types: list[str]
    max_upload_mb: int
    max_pages: int


def doc_out(d) -> DocumentOut:
    return DocumentOut(**{k: getattr(d, k) for k in DocumentOut.model_fields})
