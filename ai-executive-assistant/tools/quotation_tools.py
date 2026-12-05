import math
import re
from dataclasses import dataclass


QUOTATION_PARAMETERS = {
    "type": "object",
    "properties": {
        "customer": {"type": "string", "description": "Customer name or CRM search term supplied by the user."},
        "currency": {"type": "string", "description": "Three-letter currency code, such as USD or PKR."},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "description": {"type": "string"},
                    "quantity": {"type": "number"},
                    "unit_price": {"type": "number"},
                    "discount_percent": {"type": "number"},
                },
                "required": ["description", "quantity", "unit_price"],
            },
        },
        "discount_percent": {"type": "number"},
        "tax_percent": {"type": "number"},
    },
    "required": ["customer", "currency", "items"],
}


@dataclass(frozen=True)
class QuotationDraft:
    customer: str
    currency: str
    items: list[dict[str, str | float]]
    discount: float
    tax_rate: float

    def pricing(self) -> dict:
        return {
            "currency": self.currency,
            "items": self.items,
            "discount": self.discount,
            "tax_rate": self.tax_rate,
        }


def _text(value: object, label: str, max_length: int) -> str:
    if isinstance(value, str):
        value = value.strip()
        if 0 < len(value) <= max_length and value.isprintable():
            return value
    raise ValueError(f"Provide a valid {label} of up to {max_length} characters.")


def _number(value: object, label: str, *, minimum: float = 0, maximum: float = 1_000_000_000) -> float:
    if type(value) in (int, float) and minimum <= value <= maximum and math.isfinite(value):
        return float(value)
    raise ValueError(f"Provide a valid {label} between {minimum:g} and {maximum:g}.")


def _percentage(value: object, label: str) -> float:
    return _number(value, label, maximum=100) / 100


def prepare_quotation(arguments: dict) -> QuotationDraft:
    customer = _text(arguments.get("customer"), "customer name", 100)
    currency = _text(arguments.get("currency"), "currency code", 3).upper()
    if not re.fullmatch("[A-Z]{3}", currency):
        raise ValueError("Provide a three-letter currency code, such as USD or PKR.")

    requested = arguments.get("items")
    if not isinstance(requested, list) or not 1 <= len(requested) <= 20:
        raise ValueError("Provide between 1 and 20 quotation items.")
    items = []
    for item in requested:
        if not isinstance(item, dict):
            raise ValueError("Each item needs a description, quantity, and unit price.")
        items.append({
            "description": _text(item.get("description"), "item description", 200),
            "quantity": _number(item.get("quantity"), "quantity", minimum=0.000001),
            "unit_price": _number(item.get("unit_price"), "unit price"),
            "discount": _percentage(item.get("discount_percent", 0), "item discount percentage"),
        })
    return QuotationDraft(
        customer,
        currency,
        items,
        _percentage(arguments.get("discount_percent", 0), "quotation discount percentage"),
        _percentage(arguments.get("tax_percent", 0), "tax percentage"),
    )
