import uuid
from datetime import datetime

from sqlalchemy import (JSON, BigInteger, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin

# JSONB on PostgreSQL, plain JSON elsewhere (the test database is SQLite).
JsonType = JSON().with_variant(JSONB(), "postgresql")


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An uploaded file plus everything extracted from it. Every query filters by company_id."""

    __tablename__ = "documents"

    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), nullable=False, index=True)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)         # for display only, never used on disk
    stored_name: Mapped[str] = mapped_column(String(255), nullable=False)      # generated name inside the storage folder
    file_type: Mapped[str] = mapped_column(String(10), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="processed")
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    extraction_method: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    ocr_confidence: Mapped[float | None] = mapped_column(Float)
    warnings: Mapped[list] = mapped_column(JsonType, nullable=False, default=list)
    pages: Mapped[list] = mapped_column(JsonType, nullable=False, default=list)   # [{"page": 1, "text": "..."}]
    summary: Mapped[str | None] = mapped_column(Text)
    key_points: Mapped[list] = mapped_column(JsonType, nullable=False, default=list)
    summary_generated_by: Mapped[str | None] = mapped_column(String(10))

    __table_args__ = (
        UniqueConstraint("company_id", "sha256", name="uq_documents_company_sha256"),
        CheckConstraint("status IN ('processed','failed')", name="document_status_valid"),
        CheckConstraint("file_type IN ('txt','docx','pdf','png','jpeg')", name="document_file_type_valid"),
        Index("ix_documents_company_created", "company_id", "created_at"),
    )


class DocumentChunk(UUIDPrimaryKeyMixin, Base):
    """A searchable piece of a document (about 1000 characters). company_id is repeated here so a search never
    has to join to find out whose data it is."""

    __tablename__ = "document_chunks"

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), nullable=False, index=True)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    __table_args__ = (UniqueConstraint("document_id", "chunk_index", name="uq_document_chunks_document_index"),)
