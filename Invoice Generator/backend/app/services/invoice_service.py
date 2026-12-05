from datetime import date, datetime, timedelta, timezone
import sqlite3
from typing import List, Optional
import uuid

from app.core.config import get_settings
from app.schemas.invoice import (
    ActivityLogOut,
    InvoiceCreate,
    InvoiceDetailOut,
    InvoiceItemInput,
    InvoiceItemOut,
    InvoiceSummaryOut,
    InvoiceUpdate,
    PaymentCreate,
    PaymentRecordOut,
)
from app.services.calculation_service import (
    calculate_invoice_totals,
    compute_next_recurring_date,
    resolve_payment_status,
    round_money,
)
from app.services.reminder_service import refresh_overdue_statuses


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _generate_invoice_number(conn: sqlite3.Connection) -> str:
    today_part = date.today().strftime("%Y%m%d")
    count_row = conn.execute("SELECT COUNT(*) AS cnt FROM invoices").fetchone()
    seq = (count_row["cnt"] if count_row else 0) + 101
    candidate = f"INV-{today_part}-{seq}"
    while conn.execute("SELECT 1 FROM invoices WHERE invoice_number = ?", (candidate,)).fetchone():
        seq += 1
        candidate = f"INV-{today_part}-{seq}"
    return candidate


def _row_to_summary(row: sqlite3.Row, item_count: int = 0) -> InvoiceSummaryOut:
    balance_due = round_money(max(0.0, float(row["total_amount"]) - float(row["amount_paid"])))
    return InvoiceSummaryOut(
        id=row["id"],
        invoice_number=row["invoice_number"],
        customer_id=row["customer_id"],
        customer_name=row["customer_name"],
        customer_external_id=row["customer_external_id"],
        customer_country=row["customer_country"],
        customer_email=row["customer_email"],
        status=row["status"],
        issue_date=row["issue_date"],
        due_date=row["due_date"],
        subtotal=float(row["subtotal"]),
        discount_percent=float(row["discount_percent"]),
        discount_amount=float(row["discount_amount"]),
        tax_percent=float(row["tax_percent"]),
        tax_amount=float(row["tax_amount"]),
        total_amount=float(row["total_amount"]),
        amount_paid=float(row["amount_paid"]),
        balance_due=balance_due,
        currency=row["currency"],
        is_recurring=bool(row["is_recurring"]),
        recurring_interval=row["recurring_interval"],
        next_recurring_date=row["next_recurring_date"],
        payment_link=row["payment_link"],
        qr_payload=row["qr_payload"],
        source=row["source"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        item_count=item_count,
    )


def log_activity(
    conn: sqlite3.Connection,
    invoice_id: Optional[int],
    event_type: str,
    actor: str,
    message: str,
) -> None:
    conn.execute(
        """
        INSERT INTO activity_logs (invoice_id, event_type, actor, message, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (invoice_id, event_type, actor, message, _now_iso()),
    )


def list_invoices(
    conn: sqlite3.Connection,
    status: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 100,
) -> List[InvoiceSummaryOut]:
    refresh_overdue_statuses(conn)

    query = """
        SELECT i.*, c.name AS customer_name, c.external_customer_id AS customer_external_id,
               c.country AS customer_country, c.email AS customer_email,
               (SELECT COUNT(*) FROM invoice_items ii WHERE ii.invoice_id = i.id) AS item_count
        FROM invoices i
        JOIN customers c ON c.id = i.customer_id
        WHERE 1=1
    """
    params: list = []

    if status and status != "All":
        query += " AND i.status = ?"
        params.append(status)

    if search:
        like = f"%{search.strip()}%"
        query += " AND (i.invoice_number LIKE ? OR c.name LIKE ? OR c.external_customer_id LIKE ?)"
        params.extend([like, like, like])

    query += " ORDER BY i.id DESC LIMIT ?"
    params.append(limit)

    rows = conn.execute(query, params).fetchall()
    return [_row_to_summary(row, item_count=row["item_count"]) for row in rows]


def get_invoice_detail(conn: sqlite3.Connection, invoice_id: int) -> Optional[InvoiceDetailOut]:
    refresh_overdue_statuses(conn)
    row = conn.execute(
        """
        SELECT i.*, c.name AS customer_name, c.external_customer_id AS customer_external_id,
               c.country AS customer_country, c.email AS customer_email,
               c.company AS customer_company, c.phone AS customer_phone, c.address AS customer_address
        FROM invoices i
        JOIN customers c ON c.id = i.customer_id
        WHERE i.id = ?
        """,
        (invoice_id,),
    ).fetchone()
    if not row:
        return None

    return _hydrate_invoice_detail(conn, row)


def get_invoice_by_number(conn: sqlite3.Connection, invoice_number: str) -> Optional[InvoiceDetailOut]:
    refresh_overdue_statuses(conn)
    row = conn.execute(
        """
        SELECT i.*, c.name AS customer_name, c.external_customer_id AS customer_external_id,
               c.country AS customer_country, c.email AS customer_email,
               c.company AS customer_company, c.phone AS customer_phone, c.address AS customer_address
        FROM invoices i
        JOIN customers c ON c.id = i.customer_id
        WHERE i.invoice_number = ?
        """,
        (invoice_number,),
    ).fetchone()
    if not row:
        return None
    return _hydrate_invoice_detail(conn, row)


def _hydrate_invoice_detail(conn: sqlite3.Connection, row: sqlite3.Row) -> InvoiceDetailOut:
    items_rows = conn.execute(
        "SELECT * FROM invoice_items WHERE invoice_id = ? ORDER BY id ASC", (row["id"],)
    ).fetchall()
    pay_rows = conn.execute(
        "SELECT * FROM payment_records WHERE invoice_id = ? ORDER BY id DESC", (row["id"],)
    ).fetchall()
    log_rows = conn.execute(
        "SELECT * FROM activity_logs WHERE invoice_id = ? ORDER BY id DESC", (row["id"],)
    ).fetchall()

    summary = _row_to_summary(row, item_count=len(items_rows))
    return InvoiceDetailOut(
        **summary.model_dump(),
        notes=row["notes"] or "",
        pdf_path=row["pdf_path"],
        customer_company=row["customer_company"],
        customer_phone=row["customer_phone"],
        customer_address=row["customer_address"],
        items=[
            InvoiceItemOut(
                id=ir["id"],
                invoice_id=ir["invoice_id"],
                product_id=ir["product_id"],
                stock_code=ir["stock_code"],
                description=ir["description"],
                quantity=float(ir["quantity"]),
                unit_price=float(ir["unit_price"]),
                line_total=float(ir["line_total"]),
            )
            for ir in items_rows
        ],
        payments=[
            PaymentRecordOut(
                id=pr["id"],
                invoice_id=pr["invoice_id"],
                amount=float(pr["amount"]),
                payment_method=pr["payment_method"],
                reference_code=pr["reference_code"],
                paid_at=pr["paid_at"],
                notes=pr["notes"] or "",
            )
            for pr in pay_rows
        ],
        activity_logs=[
            ActivityLogOut(
                id=lr["id"],
                invoice_id=lr["invoice_id"],
                event_type=lr["event_type"],
                actor=lr["actor"],
                message=lr["message"],
                created_at=lr["created_at"],
            )
            for lr in log_rows
        ],
    )


def create_invoice(conn: sqlite3.Connection, payload: InvoiceCreate) -> InvoiceDetailOut:
    settings = get_settings()

    customer = conn.execute("SELECT id, name FROM customers WHERE id = ?", (payload.customer_id,)).fetchone()
    if not customer:
        raise ValueError(f"Customer with id={payload.customer_id} not found.")

    issue_dt_str = (payload.issue_date or date.today().isoformat())[:10]
    if payload.due_date:
        due_dt_str = payload.due_date[:10]
    else:
        base_dt = datetime.strptime(issue_dt_str, "%Y-%m-%d").date()
        due_dt_str = (base_dt + timedelta(days=payload.due_in_days)).isoformat()

    totals = calculate_invoice_totals(
        payload.items,
        discount_percent=payload.discount_percent,
        tax_percent=payload.tax_percent,
    )

    amount_paid = totals.total_amount if payload.status == "Paid" else 0.0
    final_status = resolve_payment_status(
        current_status=payload.status,
        total_amount=totals.total_amount,
        amount_paid=amount_paid,
        due_date_str=due_dt_str,
    )

    invoice_number = _generate_invoice_number(conn)
    payment_link = f"{settings.frontend_base_url.rstrip('/')}/pay/{invoice_number}"
    qr_payload = f"{payment_link}?amount={totals.total_amount:.2f}&currency={payload.currency}"
    next_rec = compute_next_recurring_date(issue_dt_str, payload.recurring_interval) if payload.is_recurring else None
    now_iso = _now_iso()

    cur = conn.execute(
        """
        INSERT INTO invoices (
            invoice_number, customer_id, status, issue_date, due_date,
            subtotal, discount_percent, discount_amount, tax_percent, tax_amount,
            total_amount, amount_paid, currency, notes,
            is_recurring, recurring_interval, next_recurring_date,
            payment_link, qr_payload, source, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            invoice_number,
            payload.customer_id,
            final_status,
            issue_dt_str,
            due_dt_str,
            totals.subtotal,
            totals.discount_percent,
            totals.discount_amount,
            totals.tax_percent,
            totals.tax_amount,
            totals.total_amount,
            amount_paid,
            payload.currency,
            payload.notes,
            1 if payload.is_recurring else 0,
            payload.recurring_interval if payload.is_recurring else None,
            next_rec,
            payment_link,
            qr_payload,
            payload.source,
            now_iso,
            now_iso,
        ),
    )
    invoice_id = cur.lastrowid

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
            VALUES (?, ?, 'Direct Mark Paid', ?, ?, 'Paid upon creation')
            """,
            (invoice_id, amount_paid, f"REF-{uuid.uuid4().hex[:8].upper()}", now_iso),
        )

    log_activity(
        conn,
        invoice_id,
        "INVOICE_CREATED",
        "AI Invoice Generator",
        f"Created {invoice_number} for {customer['name']} ({payload.currency} {totals.total_amount:,.2f}).",
    )
    conn.commit()
    detail = get_invoice_detail(conn, invoice_id)
    assert detail is not None
    return detail


def update_invoice(conn: sqlite3.Connection, invoice_id: int, payload: InvoiceUpdate) -> Optional[InvoiceDetailOut]:
    existing = get_invoice_detail(conn, invoice_id)
    if not existing:
        return None

    customer_id = payload.customer_id if payload.customer_id is not None else existing.customer_id
    issue_date = (payload.issue_date or existing.issue_date)[:10]
    due_date = (payload.due_date or existing.due_date)[:10]
    discount_pct = payload.discount_percent if payload.discount_percent is not None else existing.discount_percent
    tax_pct = payload.tax_percent if payload.tax_percent is not None else existing.tax_percent
    currency = payload.currency or existing.currency
    notes = payload.notes if payload.notes is not None else existing.notes
    is_recurring = payload.is_recurring if payload.is_recurring is not None else existing.is_recurring
    rec_interval = payload.recurring_interval if payload.recurring_interval is not None else existing.recurring_interval

    items_to_calc: List[InvoiceItemInput]
    if payload.items is not None:
        items_to_calc = payload.items
    else:
        items_to_calc = [
            InvoiceItemInput(
                product_id=it.product_id,
                stock_code=it.stock_code,
                description=it.description,
                quantity=it.quantity,
                unit_price=it.unit_price,
            )
            for it in existing.items
        ]

    totals = calculate_invoice_totals(items_to_calc, discount_percent=discount_pct, tax_percent=tax_pct)
    requested_status = payload.status or existing.status
    amount_paid = existing.amount_paid
    if payload.status == "Paid" and amount_paid < totals.total_amount:
        amount_paid = totals.total_amount

    final_status = resolve_payment_status(
        current_status=requested_status,
        total_amount=totals.total_amount,
        amount_paid=amount_paid,
        due_date_str=due_date,
    )
    qr_payload = f"{existing.payment_link}?amount={totals.total_amount:.2f}&currency={currency}"
    next_rec = compute_next_recurring_date(issue_date, rec_interval) if is_recurring else None
    now_iso = _now_iso()

    conn.execute(
        """
        UPDATE invoices
        SET customer_id = ?, status = ?, issue_date = ?, due_date = ?,
            subtotal = ?, discount_percent = ?, discount_amount = ?,
            tax_percent = ?, tax_amount = ?, total_amount = ?, amount_paid = ?,
            currency = ?, notes = ?, is_recurring = ?, recurring_interval = ?,
            next_recurring_date = ?, qr_payload = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            customer_id,
            final_status,
            issue_date,
            due_date,
            totals.subtotal,
            totals.discount_percent,
            totals.discount_amount,
            totals.tax_percent,
            totals.tax_amount,
            totals.total_amount,
            amount_paid,
            currency,
            notes,
            1 if is_recurring else 0,
            rec_interval if is_recurring else None,
            next_rec,
            qr_payload,
            now_iso,
            invoice_id,
        ),
    )

    if payload.items is not None:
        conn.execute("DELETE FROM invoice_items WHERE invoice_id = ?", (invoice_id,))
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

    log_activity(conn, invoice_id, "INVOICE_UPDATED", "AI Invoice Generator", f"Updated {existing.invoice_number} (Status: {final_status}).")
    conn.commit()
    return get_invoice_detail(conn, invoice_id)


def record_payment(conn: sqlite3.Connection, invoice_id: int, payment: PaymentCreate) -> Optional[InvoiceDetailOut]:
    existing = get_invoice_detail(conn, invoice_id)
    if not existing:
        return None

    now_iso = _now_iso()
    ref_code = f"TXN-{uuid.uuid4().hex[:8].upper()}"
    new_amount_paid = round_money(min(existing.total_amount, existing.amount_paid + payment.amount))
    new_status = resolve_payment_status(
        current_status=existing.status,
        total_amount=existing.total_amount,
        amount_paid=new_amount_paid,
        due_date_str=existing.due_date,
    )

    conn.execute(
        """
        INSERT INTO payment_records (invoice_id, amount, payment_method, reference_code, paid_at, notes)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (invoice_id, round_money(payment.amount), payment.payment_method, ref_code, now_iso, payment.notes),
    )
    conn.execute(
        """
        UPDATE invoices
        SET amount_paid = ?, status = ?, updated_at = ?
        WHERE id = ?
        """,
        (new_amount_paid, new_status, now_iso, invoice_id),
    )

    log_activity(
        conn,
        invoice_id,
        "PAYMENT_RECEIVED",
        "Payment Tracker",
        f"Received {existing.currency} {payment.amount:,.2f} via {payment.payment_method} (Ref: {ref_code}). Status -> {new_status}.",
    )

    # AI Employee OS Workflow Automation hook log when fully paid
    if new_status == "Paid":
        log_activity(
            conn,
            invoice_id,
            "WORKFLOW_TRIGGERED",
            "Workflow Automation",
            "Invoice paid -> Receipt ready, CRM sync event emitted, and Thank You notification queued.",
        )

    conn.commit()
    return get_invoice_detail(conn, invoice_id)


def generate_next_recurring_invoice(conn: sqlite3.Connection, invoice_id: int) -> Optional[InvoiceDetailOut]:
    existing = get_invoice_detail(conn, invoice_id)
    if not existing:
        return None

    next_issue = existing.next_recurring_date or compute_next_recurring_date(
        existing.issue_date, existing.recurring_interval or "Monthly"
    )
    assert next_issue is not None
    due_delta = (
        datetime.strptime(existing.due_date[:10], "%Y-%m-%d").date()
        - datetime.strptime(existing.issue_date[:10], "%Y-%m-%d").date()
    ).days
    due_delta = max(1, due_delta)

    payload = InvoiceCreate(
        customer_id=existing.customer_id,
        issue_date=next_issue,
        due_in_days=due_delta,
        status="Unpaid",
        discount_percent=existing.discount_percent,
        tax_percent=existing.tax_percent,
        currency=existing.currency,
        notes=f"Recurring cycle generated from {existing.invoice_number}. {existing.notes}".strip(),
        is_recurring=True,
        recurring_interval=(existing.recurring_interval or "Monthly"),  # type: ignore[arg-type]
        items=[
            InvoiceItemInput(
                product_id=it.product_id,
                stock_code=it.stock_code,
                description=it.description,
                quantity=it.quantity,
                unit_price=it.unit_price,
            )
            for it in existing.items
        ],
        source="recurring_scheduler",
    )
    created = create_invoice(conn, payload)
    log_activity(
        conn,
        created.id,
        "RECURRING_GENERATED",
        "Recurring Billing Agent",
        f"Generated recurring invoice {created.invoice_number} from {existing.invoice_number}.",
    )
    conn.commit()
    return get_invoice_detail(conn, created.id)
