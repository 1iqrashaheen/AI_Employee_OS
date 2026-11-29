"""
Comprehensive Test Cases for AI Invoice Generator.

Covers:
1. Simple invoice without tax
2. Invoice with tax and discount
3. Multiple products
4. Missing quantity or price
5. Invalid customer details
6. Paid and unpaid invoice status
7. Due date in the past or future
8. PDF generation
9. QR code generation
"""

from datetime import date, timedelta
from pathlib import Path
import sys
import tempfile
import unittest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.database import get_db_session, init_db
from app.schemas.invoice import InvoiceCreate, InvoiceItemInput, PaymentCreate
from app.services.calculation_service import calculate_invoice_totals, resolve_payment_status, round_money
from app.services.invoice_service import (
    create_invoice,
    get_invoice_detail,
    list_invoices,
    record_payment,
)
from app.services.pdf_service import generate_invoice_pdf
from app.services.qr_service import generate_qr_png_bytes, generate_qr_svg
from app.services.reminder_service import build_due_reminders


class TestCalculations(unittest.TestCase):
    """Test backend calculation logic — AI never calculates."""

    # TEST 1: Simple invoice without tax
    def test_simple_invoice_no_tax_no_discount(self):
        items = [
            InvoiceItemInput(description="Consulting", quantity=1, unit_price=500.0),
        ]
        totals = calculate_invoice_totals(items, discount_percent=0.0, tax_percent=0.0)
        self.assertEqual(totals.subtotal, 500.0)
        self.assertEqual(totals.discount_amount, 0.0)
        self.assertEqual(totals.tax_amount, 0.0)
        self.assertEqual(totals.total_amount, 500.0)

    # TEST 2: Invoice with tax and discount
    def test_invoice_with_tax_and_discount(self):
        items = [
            InvoiceItemInput(description="Laptop", quantity=2, unit_price=800.0),
            InvoiceItemInput(description="Mouse", quantity=1, unit_price=25.0),
        ]
        totals = calculate_invoice_totals(items, discount_percent=10.0, tax_percent=5.0)
        # Subtotal: 2*800 + 1*25 = 1625
        self.assertEqual(totals.subtotal, 1625.0)
        # Discount: 1625 * 10% = 162.50
        self.assertEqual(totals.discount_amount, 162.5)
        # Taxable: 1625 - 162.50 = 1462.50
        self.assertEqual(totals.taxable_amount, 1462.5)
        # Tax: 1462.50 * 5% = 73.125 → 73.13
        self.assertEqual(totals.tax_amount, 73.13)
        # Total: 1462.50 + 73.13 = 1535.63
        self.assertEqual(totals.total_amount, 1535.63)

    # TEST 3: Multiple products
    def test_multiple_products(self):
        items = [
            InvoiceItemInput(description="Keyboard", quantity=5, unit_price=45.0),
            InvoiceItemInput(description="Monitor", quantity=3, unit_price=350.0),
            InvoiceItemInput(description="USB Cable", quantity=10, unit_price=12.0),
        ]
        totals = calculate_invoice_totals(items, discount_percent=5.0, tax_percent=8.0)
        # Subtotal: 225 + 1050 + 120 = 1395
        self.assertEqual(totals.subtotal, 1395.0)
        # Discount: 1395 * 5% = 69.75
        self.assertEqual(totals.discount_amount, 69.75)
        # Taxable: 1395 - 69.75 = 1325.25
        self.assertEqual(totals.taxable_amount, 1325.25)
        # Tax: 1325.25 * 8% = 106.02
        self.assertEqual(totals.tax_amount, 106.02)
        # Total: 1325.25 + 106.02 = 1431.27
        self.assertEqual(totals.total_amount, 1431.27)

    # TEST 4: Missing/invalid quantity (Pydantic rejects quantity <= 0)
    def test_missing_quantity_raises_validation_error(self):
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):
            InvoiceItemInput(description="Widget", quantity=0, unit_price=10.0)
        with self.assertRaises(ValidationError):
            InvoiceItemInput(description="Widget", quantity=-5, unit_price=10.0)

    # TEST 5: Empty items list raises error
    def test_empty_items_raises_error(self):
        with self.assertRaises(ValueError):
            calculate_invoice_totals([])

    # TEST 6: Item with zero price (allowed but subtotal is 0)
    def test_zero_price_item(self):
        items = [
            InvoiceItemInput(description="Free Sample", quantity=5, unit_price=0.0),
        ]
        totals = calculate_invoice_totals(items, tax_percent=10.0)
        self.assertEqual(totals.subtotal, 0.0)
        self.assertEqual(totals.total_amount, 0.0)

    # TEST 7: 100% discount
    def test_full_discount(self):
        items = [
            InvoiceItemInput(description="Product", quantity=1, unit_price=100.0),
        ]
        totals = calculate_invoice_totals(items, discount_percent=100.0, tax_percent=10.0)
        self.assertEqual(totals.discount_amount, 100.0)
        self.assertEqual(totals.taxable_amount, 0.0)
        self.assertEqual(totals.tax_amount, 0.0)
        self.assertEqual(totals.total_amount, 0.0)


class TestPaymentStatus(unittest.TestCase):
    """Test automatic status resolution."""

    # TEST: Paid status
    def test_fully_paid(self):
        self.assertEqual(resolve_payment_status("Unpaid", 500.0, 500.0, "2030-01-01"), "Paid")

    # TEST: Unpaid status (future due date)
    def test_unpaid_future_due(self):
        future = (date.today() + timedelta(days=30)).isoformat()
        self.assertEqual(resolve_payment_status("Unpaid", 500.0, 0.0, future), "Unpaid")

    # TEST: Overdue (past due date, nothing paid)
    def test_overdue_past_due(self):
        past = "2020-01-01"
        self.assertEqual(resolve_payment_status("Unpaid", 500.0, 0.0, past), "Overdue")

    # TEST: Partially paid
    def test_partially_paid(self):
        self.assertEqual(resolve_payment_status("Unpaid", 500.0, 200.0, "2030-01-01"), "Partially Paid")

    # TEST: Due date in the past but fully paid
    def test_past_due_but_paid(self):
        self.assertEqual(resolve_payment_status("Overdue", 500.0, 500.0, "2020-01-01"), "Paid")


class TestInvoiceLifecycle(unittest.TestCase):
    """Full CRUD: create, payment, PDF, QR, reminders."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        self.pdf_dir = Path(self.tmp.name) / "pdfs"
        init_db(self.db_path)
        with get_db_session(self.db_path) as conn:
            conn.execute(
                "INSERT INTO customers (name, email, country, source, created_at) "
                "VALUES ('John Smith', 'john@example.com', 'USA', 'test', '2026-01-01T00:00:00Z')"
            )

    def tearDown(self):
        self.tmp.cleanup()

    # TEST: Create unpaid invoice and verify calculations
    def test_create_unpaid_invoice(self):
        with get_db_session(self.db_path) as conn:
            inv = create_invoice(conn, InvoiceCreate(
                customer_id=1,
                due_in_days=15,
                status="Unpaid",
                discount_percent=10.0,
                tax_percent=5.0,
                items=[
                    InvoiceItemInput(description="Laptop", quantity=2, unit_price=800.0),
                    InvoiceItemInput(description="Mouse", quantity=1, unit_price=25.0),
                ],
            ))
        self.assertEqual(inv.status, "Unpaid")
        self.assertEqual(inv.subtotal, 1625.0)
        self.assertEqual(inv.discount_amount, 162.5)
        self.assertEqual(inv.tax_amount, 73.13)
        self.assertEqual(inv.total_amount, 1535.63)
        self.assertEqual(inv.balance_due, 1535.63)

    # TEST: Create paid invoice
    def test_create_paid_invoice(self):
        with get_db_session(self.db_path) as conn:
            inv = create_invoice(conn, InvoiceCreate(
                customer_id=1,
                due_in_days=7,
                status="Paid",
                items=[InvoiceItemInput(description="Service", quantity=1, unit_price=200.0)],
            ))
        self.assertEqual(inv.status, "Paid")
        self.assertEqual(inv.amount_paid, inv.total_amount)
        self.assertEqual(inv.balance_due, 0.0)

    # TEST: Partial then full payment
    def test_payment_lifecycle(self):
        with get_db_session(self.db_path) as conn:
            inv = create_invoice(conn, InvoiceCreate(
                customer_id=1,
                due_in_days=7,
                items=[InvoiceItemInput(description="Product", quantity=1, unit_price=100.0)],
                tax_percent=10.0,
            ))
            # Total = 110.0

            partial = record_payment(conn, inv.id, PaymentCreate(amount=50.0, payment_method="Card"))
            self.assertEqual(partial.status, "Partially Paid")

            full = record_payment(conn, inv.id, PaymentCreate(amount=60.0, payment_method="Cash"))
            self.assertEqual(full.status, "Paid")
            self.assertEqual(full.balance_due, 0.0)

    # TEST: Invalid customer
    def test_invalid_customer(self):
        with get_db_session(self.db_path) as conn:
            with self.assertRaises(ValueError):
                create_invoice(conn, InvoiceCreate(
                    customer_id=9999,
                    items=[InvoiceItemInput(description="X", quantity=1, unit_price=10.0)],
                ))

    # TEST: PDF generation
    def test_pdf_generation(self):
        with get_db_session(self.db_path) as conn:
            inv = create_invoice(conn, InvoiceCreate(
                customer_id=1,
                items=[InvoiceItemInput(description="PDF Test", quantity=2, unit_price=50.0)],
                tax_percent=10.0,
                discount_percent=5.0,
            ))
            detail = get_invoice_detail(conn, inv.id)
        pdf_path = generate_invoice_pdf(detail, output_dir=self.pdf_dir)
        self.assertTrue(pdf_path.exists())
        self.assertTrue(pdf_path.read_bytes().startswith(b"%PDF"))

    # TEST: QR code generation
    def test_qr_code(self):
        payload = "https://pay.example.com/INV-001?amount=100.00"
        png = generate_qr_png_bytes(payload)
        self.assertTrue(png.startswith(b"\x89PNG"))
        svg = generate_qr_svg(payload)
        self.assertIn("<svg", svg)

    # TEST: Due date reminders (past due = overdue)
    def test_overdue_reminders(self):
        with get_db_session(self.db_path) as conn:
            # Create invoice due yesterday
            past_due = (date.today() - timedelta(days=1)).isoformat()
            create_invoice(conn, InvoiceCreate(
                customer_id=1,
                issue_date=(date.today() - timedelta(days=10)).isoformat(),
                due_date=past_due,
                items=[InvoiceItemInput(description="Overdue Item", quantity=1, unit_price=200.0)],
            ))
            reminders = build_due_reminders(conn, include_upcoming_days=0)
        self.assertGreaterEqual(len(reminders), 1)
        self.assertGreater(reminders[0].days_overdue, 0)

    # TEST: Due date in the future
    def test_future_due_no_overdue(self):
        with get_db_session(self.db_path) as conn:
            future = (date.today() + timedelta(days=30)).isoformat()
            create_invoice(conn, InvoiceCreate(
                customer_id=1,
                due_date=future,
                items=[InvoiceItemInput(description="Future Item", quantity=1, unit_price=100.0)],
            ))
            reminders = build_due_reminders(conn, include_upcoming_days=0)
        # No reminders for far-future invoices
        future_rems = [r for r in reminders if r.days_overdue < -1]
        self.assertEqual(len(future_rems), 0)


if __name__ == "__main__":
    unittest.main()
