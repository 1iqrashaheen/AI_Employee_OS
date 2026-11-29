import sqlite3
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import FileResponse

from app.db.database import get_db
from app.schemas.invoice import (
    InvoiceCreate,
    InvoiceDetailOut,
    InvoiceSummaryOut,
    InvoiceUpdate,
    PaymentCreate,
    ReminderOut,
)
from app.services.invoice_service import (
    create_invoice,
    generate_next_recurring_invoice,
    get_invoice_by_number,
    get_invoice_detail,
    list_invoices,
    log_activity,
    record_payment,
    update_invoice,
)
from app.services.pdf_service import generate_invoice_pdf
from app.services.qr_service import generate_qr_png_bytes, generate_qr_svg
from app.services.reminder_service import build_due_reminders

router = APIRouter(prefix="/api/invoices", tags=["Invoices"])


@router.get("", response_model=List[InvoiceSummaryOut])
def get_all_invoices(
    status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    conn: sqlite3.Connection = Depends(get_db),
):
    return list_invoices(conn, status=status, search=search, limit=limit)


@router.get("/reminders/due", response_model=List[ReminderOut])
def get_due_reminders(
    upcoming_days: int = Query(default=5, ge=0, le=60),
    conn: sqlite3.Connection = Depends(get_db),
):
    return build_due_reminders(conn, include_upcoming_days=upcoming_days)


@router.get("/by-number/{invoice_number}", response_model=InvoiceDetailOut)
def get_by_invoice_number(invoice_number: str, conn: sqlite3.Connection = Depends(get_db)):
    detail = get_invoice_by_number(conn, invoice_number)
    if not detail:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return detail


@router.get("/{invoice_id}", response_model=InvoiceDetailOut)
def get_single_invoice(invoice_id: int, conn: sqlite3.Connection = Depends(get_db)):
    detail = get_invoice_detail(conn, invoice_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return detail


@router.post("", response_model=InvoiceDetailOut, status_code=201)
def create_new_invoice(payload: InvoiceCreate, conn: sqlite3.Connection = Depends(get_db)):
    try:
        return create_invoice(conn, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/{invoice_id}", response_model=InvoiceDetailOut)
def patch_invoice(invoice_id: int, payload: InvoiceUpdate, conn: sqlite3.Connection = Depends(get_db)):
    try:
        updated = update_invoice(conn, invoice_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not updated:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return updated


@router.delete("/{invoice_id}")
def delete_invoice(invoice_id: int, conn: sqlite3.Connection = Depends(get_db)):
    existing = conn.execute("SELECT invoice_number FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="Invoice not found")
    conn.execute("DELETE FROM invoices WHERE id = ?", (invoice_id,))
    conn.commit()
    return {"deleted": True, "invoice_number": existing["invoice_number"]}


@router.post("/{invoice_id}/payments", response_model=InvoiceDetailOut)
def add_payment(invoice_id: int, payload: PaymentCreate, conn: sqlite3.Connection = Depends(get_db)):
    updated = record_payment(conn, invoice_id, payload)
    if not updated:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return updated


@router.post("/{invoice_id}/recurring-next", response_model=InvoiceDetailOut)
def create_next_recurring(invoice_id: int, conn: sqlite3.Connection = Depends(get_db)):
    created = generate_next_recurring_invoice(conn, invoice_id)
    if not created:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return created


@router.post("/{invoice_id}/remind")
def log_reminder_sent(invoice_id: int, channel: str = "Email", conn: sqlite3.Connection = Depends(get_db)):
    existing = get_invoice_detail(conn, invoice_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Invoice not found")
    log_activity(
        conn,
        invoice_id,
        "REMINDER_SENT",
        "AI Reminder Agent",
        f"Prepared & dispatched {channel} due-date reminder to {existing.customer_name} ({existing.customer_email or 'no email'}).",
    )
    conn.commit()
    return {"status": "logged", "invoice_number": existing.invoice_number, "channel": channel}


@router.get("/{invoice_id}/qr")
def get_invoice_qr(
    invoice_id: int,
    format: str = Query(default="svg", pattern="^(svg|png)$"),
    conn: sqlite3.Connection = Depends(get_db),
):
    detail = get_invoice_detail(conn, invoice_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Invoice not found")

    if format == "png":
        png_bytes = generate_qr_png_bytes(detail.qr_payload)
        return Response(content=png_bytes, media_type="image/png")

    svg_str = generate_qr_svg(detail.qr_payload)
    return Response(content=svg_str, media_type="image/svg+xml")


@router.get("/{invoice_id}/pdf")
def download_invoice_pdf(invoice_id: int, conn: sqlite3.Connection = Depends(get_db)):
    detail = get_invoice_detail(conn, invoice_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Invoice not found")

    pdf_path = generate_invoice_pdf(detail)
    conn.execute("UPDATE invoices SET pdf_path = ? WHERE id = ?", (str(pdf_path), invoice_id))
    log_activity(conn, invoice_id, "PDF_EXPORTED", "PDF Generator", f"Generated PDF {pdf_path.name}.")
    conn.commit()

    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=f"{detail.invoice_number}.pdf",
    )
