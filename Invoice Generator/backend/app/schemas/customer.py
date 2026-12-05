from typing import Optional
from pydantic import BaseModel, Field


class CustomerBase(BaseModel):
    external_customer_id: Optional[str] = Field(default=None, description="External/CRM or UCI Customer ID")
    name: str = Field(..., min_length=1, max_length=120)
    email: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    country: str = "United Kingdom"
    address: Optional[str] = None


class CustomerCreate(CustomerBase):
    pass


class CustomerUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    email: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    country: Optional[str] = None
    address: Optional[str] = None


class CustomerOut(CustomerBase):
    id: int
    source: str
    created_at: str
    invoice_count: int = 0
    total_billed: float = 0.0
