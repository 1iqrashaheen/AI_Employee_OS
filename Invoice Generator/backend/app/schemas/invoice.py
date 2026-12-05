from typing import List, Literal, Optional
from pydantic import BaseModel, Field


InvoiceStatus = Literal["Draft", "Unpaid", "Paid", "Partially Paid", "Overdue"]
RecurringInterval = Literal["Weekly", "Monthly", "Quarterly", "Yearly"]


class InvoiceItemInput(BaseModel):
    product_id: Optional[int] = None
    stock_code: Optional[str] = None
    description: str = Field(..., min_length=1, max_length=250)
    quantity: float = Field(..., gt=0)
    unit_price: float = Field(..., ge=0)


class InvoiceItemOut(InvoiceItemInput):
    id: int
    invoice_id: int
    line_total: float


class InvoiceCreate(BaseModel):
    customer_id: int
    issue_date: Optional[str] = None
    due_date: Optional[str] = None
    due_in_days: int = Field(default=14, ge=0, le=365)
    status: InvoiceStatus = "Unpaid"
    discount_percent: float = Field(default=0.0, ge=0.0, le=100.0)
    tax_percent: float = Field(default=10.0, ge=0.0, le=100.0)
    currency: str = "GBP"
    notes: str = ""
    is_recurring: bool = False
    recurring_interval: Optional[RecurringInterval] = None
    items: List[InvoiceItemInput] = Field(..., min_length=1)
    source: str = "manual"


class InvoiceUpdate(BaseModel):
    customer_id: Optional[int] = None
    issue_date: Optional[str] = None
    due_date: Optional[str] = None
    status: Optional[InvoiceStatus] = None
    discount_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    tax_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    currency: Optional[str] = None
    notes: Optional[str] = None
    is_recurring: Optional[bool] = None
    recurring_interval: Optional[RecurringInterval] = None
    items: Optional[List[InvoiceItemInput]] = None


class PaymentCreate(BaseModel):
    amount: float = Field(..., gt=0)
    payment_method: str = "Payment Link"
    notes: str = ""


class PaymentRecordOut(BaseModel):
    id: int
    invoice_id: int
    amount: float
    payment_method: str
    reference_code: str
    paid_at: str
    notes: str


class ActivityLogOut(BaseModel):
    id: int
    invoice_id: Optional[int] = None
    event_type: str
    actor: str
    message: str
    created_at: str


class InvoiceSummaryOut(BaseModel):
    id: int
    invoice_number: str
    customer_id: int
    customer_name: str
    customer_external_id: Optional[str] = None
    customer_country: Optional[str] = None
    customer_email: Optional[str] = None
    status: InvoiceStatus
    issue_date: str
    due_date: str
    subtotal: float
    discount_percent: float
    discount_amount: float
    tax_percent: float
    tax_amount: float
    total_amount: float
    amount_paid: float
    balance_due: float
    currency: str
    is_recurring: bool
    recurring_interval: Optional[str] = None
    next_recurring_date: Optional[str] = None
    payment_link: str
    qr_payload: str
    source: str
    created_at: str
    updated_at: str
    item_count: int = 0


class InvoiceDetailOut(InvoiceSummaryOut):
    notes: str
    pdf_path: Optional[str] = None
    customer_company: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_address: Optional[str] = None
    items: List[InvoiceItemOut] = []
    payments: List[PaymentRecordOut] = []
    activity_logs: List[ActivityLogOut] = []


class ReminderOut(BaseModel):
    invoice_id: int
    invoice_number: str
    customer_name: str
    customer_email: Optional[str] = None
    status: str
    due_date: str
    days_overdue: int
    balance_due: float
    currency: str
    channel: str
    subject: str
    message_body: str
