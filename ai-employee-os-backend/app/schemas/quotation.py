from typing import List, Optional

from pydantic import BaseModel, Field


class QuotationCompany(BaseModel):
    name: str = "Company name"
    address: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None


class QuotationCustomer(BaseModel):
    name: Optional[str] = None
    company: Optional[str] = None
    address: Optional[str] = None
    email: Optional[str] = None


class QuotationItem(BaseModel):
    description: str
    quantity: float
    unit_price: float
    discount: float = 0.0  # decimal: 0.05 means 5%


class QuotationRequest(BaseModel):
    quotation_number: str = "DRAFT"
    date: Optional[str] = None  # YYYY-MM-DD, default today
    valid_days: int = 30
    currency: str = "USD"
    company: QuotationCompany = Field(default_factory=QuotationCompany)
    customer: QuotationCustomer = Field(default_factory=QuotationCustomer)
    items: List[QuotationItem]
    discount: float = 0.0  # overall discount, decimal
    tax_rate: float = 0.0  # decimal: 0.17 means 17%
    notes: Optional[str] = None
    terms: Optional[str] = None


class QuotationLine(BaseModel):
    description: str
    quantity: float
    unit_price: float
    discount: float
    amount: float


class QuotationTotals(BaseModel):
    lines: List[QuotationLine]
    subtotal: float
    discount_rate: float
    discount_amount: float
    taxable_amount: float
    tax_rate: float
    tax_amount: float
    total: float
