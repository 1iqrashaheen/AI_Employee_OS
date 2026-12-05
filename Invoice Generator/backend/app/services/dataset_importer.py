from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
from typing import Dict, List, Optional, Tuple
import openpyxl

from app.core.config import get_settings
from app.services.calculation_service import calculate_invoice_totals, resolve_payment_status
from app.schemas.invoice import InvoiceItemInput


# Curated realistic client metadata enrichment for UCI Online Retail II Customer IDs
COUNTRY_CURRENCY_HINTS = {
    "United Kingdom": "GBP",
    "Germany": "EUR",
    "France": "EUR",
    "EIRE": "EUR",
    "Netherlands": "EUR",
    "Spain": "EUR",
    "Belgium": "EUR",
    "Switzerland": "CHF",
    "USA": "USD",
    "Australia": "AUD",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _clean_text(value: object) -> str:
    if value is None:
        return ""
    return " ".join(str(value).strip().split())


def import_uci_dataset(
    conn: sqlite3.Connection,
    excel_path: Optional[Path] = None,
    max_rows: int = 35000,
    max_customers: int = 120,
    max_products: int = 250,
    max_sample_invoices: int = 18,
) -> Dict[str, int]:
    """
    Parse UCI Online Retail II Excel workbook into 3 clean normalized tables:
    1. customers
    2. products
    3. invoices + invoice_items
    """
    settings = get_settings()
    source_path = excel_path or settings.resolve_path(settings.dataset_path)
    if not source_path.exists():
        raise FileNotFoundError(f"Dataset file not found at {source_path}")

    wb = openpyxl.load_workbook(str(source_path), read_only=True, data_only=True)
    sheet_name = "Year 2010-2011" if "Year 2010-2011" in wb.sheetnames else wb.sheetnames[0]
    ws = wb[sheet_name]

    customers_map: Dict[str, Dict[str, str]] = {}
    products_map: Dict[str, Dict[str, object]] = {}
    invoice_groups: Dict[str, Dict[str, object]] = {}

    for idx, row in enumerate(ws.iter_rows(values_only=True)):
        if idx == 0:
            continue  # Skip header row
        if idx > max_rows:
            break

        inv_raw, stock_raw, desc_raw, qty_raw, inv_date_raw, price_raw, cust_raw, country_raw = row[:8]

        inv_num = _clean_text(inv_raw)
        stock_code = _clean_text(stock_raw)
        description = _clean_text(desc_raw)
        country = _clean_text(country_raw) or "United Kingdom"

        # Skip cancelled invoices ('C...'), missing customer IDs, invalid prices/quantities, or service adjustments
        if not inv_num or inv_num.startswith("C") or not stock_code or not description:
            continue
        if cust_raw is None:
            continue
        if stock_code.upper() in {"POST", "DOT", "M", "BANK CHARGES", "ADJUST", "PADS", "D"}:
            continue

        try:
            quantity = float(qty_raw)
            price = float(price_raw)
            ext_cust_id = str(int(float(cust_raw)))
        except (TypeError, ValueError):
            continue

        if quantity <= 0 or price <= 0 or price > 5000:
            continue

        if ext_cust_id not in customers_map and len(customers_map) < max_customers:
            customers_map[ext_cust_id] = {
                "external_customer_id": ext_cust_id,
                "name": f"Client #{ext_cust_id} ({country})",
                "email": f"accounts.{ext_cust_id}@retailclient.example.com",
                "phone": f"+44 20 7946 {ext_cust_id[-4:].zfill(4)}",
                "company": f"{country} Retail Partners #{ext_cust_id}",
                "country": country,
                "address": f"Commerce Way {ext_cust_id[-3:]}, {country}",
            }

        if stock_code not in products_map and len(products_map) < max_products:
            products_map[stock_code] = {
                "stock_code": stock_code,
                "name": description.title(),
                "unit_price": round(price, 2),
                "category": "Home & Giftware" if "LIGHT" in description.upper() or "CANDLE" in description.upper() else "Retail Merchandise",
                "currency": "GBP",
            }

        # Collect clean multi-item invoices for initial dashboard showcase
        if ext_cust_id in customers_map and stock_code in products_map:
            if inv_num not in invoice_groups and len(invoice_groups) < max_sample_invoices * 2:
                inv_dt = inv_date_raw if isinstance(inv_date_raw, datetime) else datetime.now(timezone.utc)
                invoice_groups[inv_num] = {
                    "external_invoice": inv_num,
                    "ext_cust_id": ext_cust_id,
                    "country": country,
                    "date": inv_dt,
                    "items": [],
                }
            if inv_num in invoice_groups and len(invoice_groups[inv_num]["items"]) < 6:
                invoice_groups[inv_num]["items"].append(
                    {
                        "stock_code": stock_code,
                        "description": description.title(),
                        "quantity": int(min(quantity, 50)),
                        "unit_price": round(price, 2),
                    }
                )

    wb.close()

    now_iso = _now_iso()
    inserted_customers = 0
    inserted_products = 0
    inserted_invoices = 0

    for cust in customers_map.values():
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO customers
            (external_customer_id, name, email, phone, company, country, address, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'uci_online_retail_ii', ?)
            """,
            (
                cust["external_customer_id"],
                cust["name"],
                cust["email"],
                cust["phone"],
                cust["company"],
                cust["country"],
                cust["address"],
                now_iso,
            ),
        )
        inserted_customers += cur.rowcount

    for prod in products_map.values():
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO products
            (stock_code, name, unit_price, category, currency, source, created_at)
            VALUES (?, ?, ?, ?, ?, 'uci_online_retail_ii', ?)
            """,
            (
                prod["stock_code"],
                prod["name"],
                prod["unit_price"],
                prod["category"],
                prod["currency"],
                now_iso,
            ),
        )
        inserted_products += cur.rowcount

    # Map external IDs -> DB primary keys
    cust_id_lookup = {
        row["external_customer_id"]: row["id"]
        for row in conn.execute("SELECT id, external_customer_id FROM customers").fetchall()
        if row["external_customer_id"]
    }
    prod_id_lookup = {
        row["stock_code"]: row["id"]
        for row in conn.execute("SELECT id, stock_code FROM products").fetchall()
    }

    # Seed realistic recent invoices (shifted to current dates so Paid / Unpaid / Overdue states showcase naturally)
    today = datetime.now(timezone.utc).date()
    eligible_groups = [g for g in invoice_groups.values() if len(g["items"]) >= 2][:max_sample_invoices]

    for i, grp in enumerate(eligible_groups):
        invoice_number = f"INV-UCI-{grp['external_invoice']}"
        existing = conn.execute("SELECT id FROM invoices WHERE invoice_number = ?", (invoice_number,)).fetchone()
        if existing:
            continue

        db_customer_id = cust_id_lookup.get(grp["ext_cust_id"])
        if not db_customer_id:
            continue

        # Distribute dates and payment states across Paid, Unpaid, Partially Paid, and Overdue
        if i % 4 == 0:
            issue_dt = today - timedelta(days=20 + i)
            due_dt = today - timedelta(days=5 + (i % 7))
            target_state = "Overdue"
        elif i % 4 == 1:
            issue_dt = today - timedelta(days=12)
            due_dt = today + timedelta(days=2)
            target_state = "Paid"
        elif i % 4 == 2:
            issue_dt = today - timedelta(days=4)
            due_dt = today + timedelta(days=10)
            target_state = "Unpaid"
        else:
            issue_dt = today - timedelta(days=6)
            due_dt = today + timedelta(days=8)
            target_state = "Partially Paid"

        item_inputs = [
            InvoiceItemInput(
                product_id=prod_id_lookup.get(it["stock_code"]),
                stock_code=it["stock_code"],
                description=it["description"],
                quantity=it["quantity"],
                unit_price=it["unit_price"],
            )
            for it in grp["items"]
        ]

        discount_pct = 5.0 if i % 3 == 0 else 0.0
        tax_pct = 10.0
        totals = calculate_invoice_totals(item_inputs, discount_percent=discount_pct, tax_percent=tax_pct)

        if target_state == "Paid":
            amount_paid = totals.total_amount
        elif target_state == "Partially Paid":
            amount_paid = round(totals.total_amount * 0.4, 2)
        else:
            amount_paid = 0.0

        status = resolve_payment_status(
            current_status=target_state,
            total_amount=totals.total_amount,
            amount_paid=amount_paid,
            due_date_str=due_dt.isoformat(),
            today=today,
        )

        payment_link = f"{settings.frontend_base_url.rstrip('/')}/pay/{invoice_number}"
        qr_payload = f"{payment_link}?amount={totals.total_amount:.2f}&currency=GBP"
        is_recurring = 1 if i % 5 == 0 else 0
        rec_interval = "Monthly" if is_recurring else None
        next_rec = (issue_dt + timedelta(days=30)).isoformat() if is_recurring else None

        cur = conn.execute(
            """
            INSERT INTO invoices (
                invoice_number, customer_id, status, issue_date, due_date,
                subtotal, discount_percent, discount_amount, tax_percent, tax_amount,
                total_amount, amount_paid, currency, notes,
                is_recurring, recurring_interval, next_recurring_date,
                payment_link, qr_payload, source, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'GBP', ?, ?, ?, ?, ?, ?, 'uci_online_retail_ii', ?, ?)
            """,
            (
                invoice_number,
                db_customer_id,
                status,
                issue_dt.isoformat(),
                due_dt.isoformat(),
                totals.subtotal,
                totals.discount_percent,
                totals.discount_amount,
                totals.tax_percent,
                totals.tax_amount,
                totals.total_amount,
                amount_paid,
                f"Imported from UCI Online Retail II (Ref #{grp['external_invoice']}). Thank you for your business!",
                is_recurring,
                rec_interval,
                next_rec,
                payment_link,
                qr_payload,
                now_iso,
                now_iso,
            ),
        )
        invoice_id = cur.lastrowid
        inserted_invoices += 1

        for comp_item in totals.items:
            conn.execute(
                """
                INSERT INTO invoice_items (invoice_id, product_id, stock_code, description, quantity, unit_price, line_total)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    invoice_id,
                    comp_item.product_id,
                    comp_item.stock_code,
                    comp_item.description,
                    comp_item.quantity,
                    comp_item.unit_price,
                    comp_item.line_total,
                ),
            )

        if amount_paid > 0:
            conn.execute(
                """
                INSERT INTO payment_records (invoice_id, amount, payment_method, reference_code, paid_at, notes)
                VALUES (?, ?, 'Bank Transfer', ?, ?, 'Initial seeded payment record')
                """,
                (invoice_id, amount_paid, f"PAY-{grp['external_invoice']}", now_iso),
            )

        conn.execute(
            """
            INSERT INTO activity_logs (invoice_id, event_type, actor, message, created_at)
            VALUES (?, 'INVOICE_IMPORTED', 'Dataset Importer', ?, ?)
            """,
            (invoice_id, f"Seeded {invoice_number} from UCI Online Retail II dataset.", now_iso),
        )

    conn.commit()
    return {
        "customers_inserted": inserted_customers,
        "products_inserted": inserted_products,
        "invoices_inserted": inserted_invoices,
    }


def ensure_dataset_seeded(conn: sqlite3.Connection) -> Optional[Dict[str, int]]:
    """Seed database from UCI dataset automatically if tables are empty."""
    count_row = conn.execute("SELECT COUNT(*) AS cnt FROM customers").fetchone()
    if count_row and count_row["cnt"] > 0:
        return None
    settings = get_settings()
    source_path = settings.resolve_path(settings.dataset_path)
    if not source_path.exists():
        return None
    return import_uci_dataset(conn, excel_path=source_path)
