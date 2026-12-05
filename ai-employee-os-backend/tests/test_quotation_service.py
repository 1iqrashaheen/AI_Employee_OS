"""
Tests for the quotation calculations and PDF. No database or login needed.

Run from the ai-employee-os-backend folder:
  python tests/test_quotation_service.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.quotation_service import calculate_quotation, create_quotation_pdf  # noqa: E402

SAMPLE = {
    "quotation_number": "Q-2026-001",
    "date": "2026-11-26",
    "currency": "USD",
    "company": {"name": "Example Company", "address": "12 Main Street", "email": "sales@example.com"},
    "customer": {"name": "John Smith", "company": "Smith Traders"},
    "items": [
        {"description": "Business laptop", "quantity": 25, "unit_price": 800, "discount": 0.05},
        {"description": "Wireless mouse", "quantity": 25, "unit_price": 10},
    ],
    "discount": 0.02,
    "tax_rate": 0.17,
}


def _error(data, text):
    try:
        calculate_quotation(data)
    except ValueError as err:
        assert text in str(err), (text, str(err))
        return
    raise AssertionError(f"expected an error containing {text!r}")


def test_totals():
    # 25 x 800 x 0.95 = 19000.00 and 25 x 10 = 250.00, subtotal 19250.00
    # discount 2% = 385.00, taxable 18865.00, tax 17% = 3207.05, total 22072.05
    t = calculate_quotation(SAMPLE)
    assert [ln["amount"] for ln in t["lines"]] == [19000.00, 250.00]
    assert t["subtotal"] == 19250.00
    assert t["discount_amount"] == 385.00
    assert t["tax_amount"] == 3207.05
    assert t["total"] == 22072.05


def test_rounding_is_half_up():
    one = {"items": [{"description": "Part", "quantity": 1, "unit_price": 0.125}]}
    assert calculate_quotation(one)["total"] == 0.13
    two = {"items": [{"description": "Part", "quantity": 3, "unit_price": 0.333}]}
    assert calculate_quotation(two)["total"] == 1.00


def test_bad_input_is_rejected():
    plain = {"items": [{"description": "Service", "quantity": 2, "unit_price": 150.5}]}
    _error({"items": []}, "at least one item")
    _error({"items": [{"description": "X", "quantity": 0, "unit_price": 5}]}, "greater than 0")
    _error({"items": [{"description": "X", "quantity": 1, "unit_price": -5}]}, "cannot be negative")
    _error({**plain, "tax_rate": 17}, "looks like a percent number")
    _error({**plain, "discount": 10}, "looks like a percent number")


def test_pdf_is_created():
    pdf = create_quotation_pdf(SAMPLE)
    assert pdf.startswith(b"%PDF") and len(pdf) > 1000


if __name__ == "__main__":
    test_totals()
    test_rounding_is_half_up()
    test_bad_input_is_rejected()
    test_pdf_is_created()
    print("All quotation checks passed.")
