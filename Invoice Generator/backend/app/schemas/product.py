from typing import Optional
from pydantic import BaseModel, Field


class ProductBase(BaseModel):
    stock_code: str = Field(..., min_length=1, max_length=40)
    name: str = Field(..., min_length=1, max_length=200)
    unit_price: float = Field(..., ge=0)
    category: str = "Retail Merchandise"
    currency: str = "GBP"


class ProductCreate(ProductBase):
    pass


class ProductOut(ProductBase):
    id: int
    source: str
    created_at: str
