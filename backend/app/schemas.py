from datetime import datetime
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator


class Priority(str, Enum):
    high = "High"
    medium = "Medium"
    low = "Low"


class Status(str, Enum):
    unread = "unread"
    read = "read"
    draft = "draft"
    approved = "approved"
    sent = "sent"


class Expected(BaseModel):
    """Hand-labelled answers used to test the AI on Day 9. The AI never sees these."""

    priority: Priority
    category: str
    note: Optional[str] = None


class Tone(str, Enum):
    professional = "professional"
    friendly = "friendly"
    formal = "formal"
    firm = "firm"
    apologetic = "apologetic"
    concise = "concise"


class DraftRequest(BaseModel):
    instruction: str = Field(min_length=3, max_length=2000)
    tone: Tone = Tone.professional
    recipient: Optional[str] = Field(default=None, max_length=320)
    reply_to_email_id: Optional[str] = None


class DraftResponse(BaseModel):
    subject: str
    body: str
    recipient: Optional[str] = None
    status: str = "draft"
    notes: list[str] = []


CATEGORIES = [
    "support", "meeting", "invoice", "sales", "complaint", "contract", "project", "academic",
    "career", "internal", "notification", "newsletter", "marketing", "personal", "event",
    "security", "spam", "unclear", "other",
]


class AnalyzeRequest(BaseModel):
    """Analyze a stored email by id, or raw text pasted in."""

    email_id: Optional[str] = None
    subject: str = Field(default="", max_length=1000)
    body: str = Field(default="", max_length=200_000)
    sender: str = Field(default="", max_length=500)


class SummaryResult(BaseModel):
    summary: str
    action_items: list[str] = []
    truncated: bool = False


class ThreadRequest(BaseModel):
    """A conversation, named by any email in it or by its thread id."""

    email_id: Optional[str] = None
    thread_id: Optional[str] = None


class ThreadSummary(BaseModel):
    thread_id: str
    message_count: int
    participants: list[str] = []
    summary: str
    action_items: list[str] = []
    status: str = "unclear"  # waiting_on_you | waiting_on_them | resolved | unclear
    truncated: bool = False


class ClassifyResult(BaseModel):
    priority: Priority
    category: str
    reason: str
    suspicious: bool = False
    truncated: bool = False


class DraftStatus(str, Enum):
    draft = "draft"
    approved = "approved"
    sent = "sent"


class DraftContent(BaseModel):
    subject: str = Field(min_length=1, max_length=998)
    body: str = Field(min_length=1, max_length=100_000)
    recipient: Optional[str] = Field(default=None, max_length=320)


class DraftCreate(DraftContent):
    reply_to_email_id: Optional[str] = None
    instruction: Optional[str] = Field(default=None, max_length=2000)


class HistoryEvent(BaseModel):
    at: str
    event: str


class DraftRecord(BaseModel):
    id: str
    subject: str
    body: str
    recipient: Optional[str] = None
    reply_to_email_id: Optional[str] = None
    instruction: Optional[str] = None
    status: DraftStatus = DraftStatus.draft
    created_at: str
    updated_at: str
    approved_at: Optional[str] = None
    approved_hash: Optional[str] = None  # fingerprint of the exact content that was approved
    sent_at: Optional[str] = None
    delivery: Optional[str] = None  # "mock" (demo, nothing delivered) or "gmail" (really sent)
    delivery_id: Optional[str] = None  # Gmail's id for the sent message
    origin: Optional[str] = None  # "auto_reply" or "follow_up" when the app drafted it by itself; None when you wrote it
    origin_note: Optional[str] = None  # why the app drafted it
    history: list[HistoryEvent] = []


class Email(BaseModel):
    id: str
    thread_id: str
    sender: str = Field(alias="from")
    subject: str
    body: str
    date: datetime
    summary: Optional[str] = None  # filled by AI (Day 4)
    priority: Optional[Priority] = None  # filled by AI (Day 4)
    status: Status = Status.unread
    expected: Optional[Expected] = None

    model_config = {"populate_by_name": True}


DEFAULT_REPLY_STYLE = (
    "Write a short, polite reply. Answer only what the email asks and what the email itself tells you. "
    "Do not promise specific dates, prices or actions; use [placeholders] for details you do not know."
)


class AutoReplySettings(BaseModel):
    enabled: bool = False  # background: look for new emails that need a reply and draft answers
    auto_send_demo: bool = False  # demo mode only: also approve and "send" the draft (nothing is delivered)
    source: Literal["sample", "gmail"] = "sample"
    style: str = Field(default=DEFAULT_REPLY_STYLE, min_length=3, max_length=500)


class AutoReplyResult(BaseModel):
    email_id: str
    subject: str
    sender: str
    action: str  # drafted | skipped | error
    reason: str
    draft_id: Optional[str] = None
    priority: Optional[str] = None
    auto_sent: bool = False
    at: str


class FollowUpCreate(BaseModel):
    """Schedule a follow-up for a draft that was sent. Give either due_at or in_minutes."""

    draft_id: str
    due_at: Optional[datetime] = None
    in_minutes: Optional[int] = Field(default=None, ge=1, le=525_600)
    instruction: Optional[str] = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _one_time(self):
        if (self.due_at is None) == (self.in_minutes is None):
            raise ValueError("Give either due_at or in_minutes.")
        return self


class FollowUp(BaseModel):
    id: str
    draft_id: str
    email_id: Optional[str] = None  # the email the sent message replied to, if any (used to look for a reply)
    recipient: Optional[str] = None
    subject: str
    instruction: Optional[str] = None
    due_at: str
    status: str = "scheduled"  # scheduled | drafted | not_needed | cancelled | error
    note: Optional[str] = None
    followup_draft_id: Optional[str] = None
    attempts: int = 0
    created_at: str
    updated_at: str
