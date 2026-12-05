from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import List, Optional, Sequence

from app.schemas.invoice import InvoiceItemInput, InvoiceStatus


@dataclass
class ComputedLineItem:
    product_id: Optional[int]
    stock_code: Optional[str]
    description: str
    quantity: float
    unit_price: float
    line_total: float


@dataclass
class InvoiceTotals:
    items: List[ComputedLineItem]
    subtotal: float
    discount_percent: float
    discount_amount: float
    taxable_amount: float
    tax_percent: float
    tax_amount: float
    total_amount: float


def round_money(value: float) -> float:
    return round(float(value) + 1e-9, 2)


def calculate_invoice_totals(
    items: Sequence[InvoiceItemInput],
    discount_percent: float = 0.0,
    tax_percent: float = 0.0,
) -> InvoiceTotals:
    """Compute itemized totals, discount, tax, and grand total."""
    if not items:
        raise ValueError("Invoice must contain at least one line item.")

    computed_items: List[ComputedLineItem] = []
    subtotal = 0.0

    for item in items:
        if item.quantity <= 0:
            raise ValueError(f"Quantity must be positive for '{item.description}'.")
        if item.unit_price < 0:
            raise ValueError(f"Unit price cannot be negative for '{item.description}'.")

        line_total = round_money(item.quantity * item.unit_price)
        subtotal = round_money(subtotal + line_total)
        computed_items.append(
            ComputedLineItem(
                product_id=item.product_id,
                stock_code=item.stock_code,
                description=item.description.strip(),
                quantity=float(item.quantity),
                unit_price=round_money(item.unit_price),
                line_total=line_total,
            )
        )

    safe_discount = max(0.0, min(100.0, float(discount_percent)))
    safe_tax = max(0.0, min(100.0, float(tax_percent)))

    discount_amount = round_money(subtotal * (safe_discount / 100.0))
    taxable_amount = round_money(max(0.0, subtotal - discount_amount))
    tax_amount = round_money(taxable_amount * (safe_tax / 100.0))
    total_amount = round_money(taxable_amount + tax_amount)

    return InvoiceTotals(
        items=computed_items,
        subtotal=subtotal,
        discount_percent=safe_discount,
        discount_amount=discount_amount,
        taxable_amount=taxable_amount,
        tax_percent=safe_tax,
        tax_amount=tax_amount,
        total_amount=total_amount,
    )


def resolve_payment_status(
    current_status: InvoiceStatus,
    total_amount: float,
    amount_paid: float,
    due_date_str: str,
    today: Optional[date] = None,
) -> InvoiceStatus:
    """Determine accurate payment status considering balance and due date."""
    if total_amount <= 0 and amount_paid >= 0:
        return "Paid"
    if amount_paid >= round_money(total_amount):
        return "Paid"
    if current_status == "Draft" and amount_paid <= 0:
        return "Draft"

    ref_today = today or date.today()
    due_dt = datetime.strptime(due_date_str[:10], "%Y-%m-%d").date()

    if amount_paid > 0:
        return "Partially Paid"
    if due_dt < ref_today:
        return "Overdue"
    return "Unpaid"


def compute_next_recurring_date(issue_date_str: str, interval: Optional[str]) -> Optional[str]:
    """Calculate next invoice issue date for recurring schedules."""
    if not interval:
        return None
    base = datetime.strptime(issue_date_str[:10], "%Y-%m-%d").date()
    days_map = {
        "Weekly": 7,
        "Monthly": 30,
        "Quarterly": 90,
        "Yearly": 365,
    }
    delta = days_map.get(interval)
    if not delta:
        return None
    return (base + timedelta(days=delta)).isoformat()
