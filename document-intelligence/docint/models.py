from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ChunkRec:
    document_id: str
    document_title: str
    index: int
    page: Optional[int]
    text: str


@dataclass
class Doc:
    id: str
    company_id: str
    title: str
    filename: str
    stored_name: str
    file_type: str
    size_bytes: int
    sha256: str
    status: str = "processed"
    page_count: int = 0
    char_count: int = 0
    chunk_count: int = 0
    extraction_method: str = ""
    ocr_confidence: Optional[float] = None
    warnings: list = field(default_factory=list)
    pages: list = field(default_factory=list)            # [{"page": int|None, "text": str}]
    summary: Optional[str] = None
    key_points: list = field(default_factory=list)
    summary_generated_by: Optional[str] = None
    uploaded_by: Optional[str] = None
    created_at: str = ""
