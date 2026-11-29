import io
from pathlib import Path
from typing import Optional

from app.core.config import get_settings
from app.schemas.invoice import InvoiceDetailOut
from app.services.qr_service import generate_qr_png_bytes


CURRENCY_SYMBOLS = {
    "GBP": "£",
    "USD": "$",
    "EUR": "€",
    "AUD": "A$",
    "CHF": "CHF ",
    "PKR": "Rs. ",
}


def _fmt_money(amount: float, currency: str) -> str:
    sym = CURRENCY_SYMBOLS.get(currency.upper(), f"{currency} ")
    return f"{sym}{amount:,.2f}"


def _build_pdf_with_reportlab(invoice: InvoiceDetailOut, output_path: Path) -> Path:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    settings = get_settings()
    c = canvas.Canvas(str(output_path), pagesize=A4)
    width, height = A4

    # Header banner
    c.setFillColor(colors.HexColor("#0f172a"))
    c.rect(0, height - 36 * mm, width, 36 * mm, stroke=0, fill=1)

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(18 * mm, height - 16 * mm, settings.company_name)
    c.setFont("Helvetica", 9)
    c.setFillColor(colors.HexColor("#cbd5e1"))
    c.drawString(18 * mm, height - 22 * mm, f"{settings.company_email}  |  {settings.company_phone}")
    c.drawString(18 * mm, height - 27 * mm, settings.company_address)

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 22)
    c.drawRightString(width - 18 * mm, height - 17 * mm, "INVOICE")
    c.setFont("Helvetica-Bold", 10)
    c.setFillColor(colors.HexColor("#38bdf8"))
    c.drawRightString(width - 18 * mm, height - 24 * mm, invoice.invoice_number)

    # Status pill
    status_colors = {
        "Paid": "#10b981",
        "Partially Paid": "#f59e0b",
        "Unpaid": "#3b82f6",
        "Overdue": "#ef4444",
        "Draft": "#64748b",
    }
    badge_hex = status_colors.get(invoice.status, "#3b82f6")
    c.setFillColor(colors.HexColor(badge_hex))
    c.roundRect(width - 48 * mm, height - 32 * mm, 30 * mm, 6 * mm, 2 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 8)
    c.drawCentredString(width - 33 * mm, height - 30 * mm, invoice.status.upper())

    # Bill To & Invoice Metadata
    y = height - 48 * mm
    c.setFillColor(colors.HexColor("#64748b"))
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(18 * mm, y, "BILL TO")
    c.drawString(115 * mm, y, "INVOICE DETAILS")

    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 11)
    c.drawString(18 * mm, y - 6 * mm, invoice.customer_name[:45])
    c.setFont("Helvetica", 9)
    c.setFillColor(colors.HexColor("#334155"))
    c.drawString(18 * mm, y - 11.5 * mm, invoice.customer_company or "Business Client")
    c.drawString(18 * mm, y - 16.5 * mm, invoice.customer_email or "N/A")
    c.drawString(18 * mm, y - 21.5 * mm, f"{invoice.customer_address or ''} ({invoice.customer_country or ''})".strip())

    meta_rows = [
        ("Issue Date:", invoice.issue_date[:10]),
        ("Due Date:", invoice.due_date[:10]),
        ("Currency:", invoice.currency),
        ("Recurring:", invoice.recurring_interval if invoice.is_recurring else "One-Time"),
    ]
    for idx, (label, val) in enumerate(meta_rows):
        row_y = y - (6 + idx * 5.2) * mm
        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(colors.HexColor("#475569"))
        c.drawString(115 * mm, row_y, label)
        c.setFont("Helvetica", 9)
        c.setFillColor(colors.HexColor("#0f172a"))
        c.drawRightString(width - 18 * mm, row_y, str(val))

    # Items Table Header
    table_top = y - 34 * mm
    c.setFillColor(colors.HexColor("#f1f5f9"))
    c.rect(18 * mm, table_top - 7 * mm, width - 36 * mm, 8 * mm, stroke=0, fill=1)
    c.setFillColor(colors.HexColor("#334155"))
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(21 * mm, table_top - 4.5 * mm, "SKU")
    c.drawString(42 * mm, table_top - 4.5 * mm, "ITEM DESCRIPTION")
    c.drawRightString(138 * mm, table_top - 4.5 * mm, "QTY")
    c.drawRightString(163 * mm, table_top - 4.5 * mm, "UNIT PRICE")
    c.drawRightString(width - 21 * mm, table_top - 4.5 * mm, "AMOUNT")

    row_y = table_top - 13 * mm
    c.setFont("Helvetica", 9)
    for item in invoice.items[:14]:
        c.setFillColor(colors.HexColor("#64748b"))
        c.drawString(21 * mm, row_y, (item.stock_code or "-")[:10])
        c.setFillColor(colors.HexColor("#0f172a"))
        c.drawString(42 * mm, row_y, item.description[:44])
        c.drawRightString(138 * mm, row_y, f"{item.quantity:g}")
        c.drawRightString(163 * mm, row_y, _fmt_money(item.unit_price, invoice.currency))
        c.setFont("Helvetica-Bold", 9)
        c.drawRightString(width - 21 * mm, row_y, _fmt_money(item.line_total, invoice.currency))
        c.setFont("Helvetica", 9)

        c.setStrokeColor(colors.HexColor("#e2e8f0"))
        c.setLineWidth(0.5)
        c.line(18 * mm, row_y - 2.5 * mm, width - 18 * mm, row_y - 2.5 * mm)
        row_y -= 7.2 * mm

    # Summary + QR Code Section
    summary_y = min(row_y - 8 * mm, 92 * mm)
    if summary_y < 60 * mm:
        summary_y = 60 * mm

    # Embedded QR Code on bottom-left
    qr_bytes = generate_qr_png_bytes(invoice.qr_payload, box_size=6)
    qr_reader = ImageReader(io.BytesIO(qr_bytes))
    c.drawImage(qr_reader, 18 * mm, summary_y - 30 * mm, width=28 * mm, height=28 * mm)
    c.setFont("Helvetica-Bold", 8.5)
    c.setFillColor(colors.HexColor("#0f172a"))
    c.drawString(49 * mm, summary_y - 7 * mm, "Scan to Pay Online")
    c.setFont("Helvetica", 7.5)
    c.setFillColor(colors.HexColor("#475569"))
    c.drawString(49 * mm, summary_y - 12 * mm, "Payment Link:")
    c.setFillColor(colors.HexColor("#2563eb"))
    c.drawString(49 * mm, summary_y - 16.5 * mm, invoice.payment_link[:54])
    if invoice.notes:
        c.setFillColor(colors.HexColor("#475569"))
        c.drawString(49 * mm, summary_y - 23 * mm, f"Notes: {invoice.notes[:58]}")

    # Totals box on bottom-right
    totals_x = 132 * mm
    totals_rows = [
        ("Subtotal:", _fmt_money(invoice.subtotal, invoice.currency)),
        (f"Discount ({invoice.discount_percent:g}%):", f"-{_fmt_money(invoice.discount_amount, invoice.currency)}"),
        (f"Tax ({invoice.tax_percent:g}%):", _fmt_money(invoice.tax_amount, invoice.currency)),
        ("Amount Paid:", _fmt_money(invoice.amount_paid, invoice.currency)),
    ]
    for idx, (lbl, val) in enumerate(totals_rows):
        ty = summary_y - (idx * 5.8) * mm
        c.setFont("Helvetica", 9)
        c.setFillColor(colors.HexColor("#475569"))
        c.drawString(totals_x, ty, lbl)
        c.setFillColor(colors.HexColor("#0f172a"))
        c.drawRightString(width - 18 * mm, ty, val)

    # Grand total highlight
    grand_y = summary_y - 28 * mm
    c.setFillColor(colors.HexColor("#0f172a"))
    c.roundRect(totals_x - 3 * mm, grand_y - 2.5 * mm, width - 18 * mm - (totals_x - 3 * mm), 9 * mm, 1.5 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(totals_x, grand_y + 0.5 * mm, "BALANCE DUE:")
    c.drawRightString(width - 20 * mm, grand_y + 0.5 * mm, _fmt_money(invoice.balance_due, invoice.currency))

    # Footer
    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#94a3b8"))
    c.drawCentredString(width / 2, 12 * mm, f"Generated by {settings.company_name} • AI Invoice Generator Module")

    c.showPage()
    c.save()
    return output_path


def _build_pdf_with_matplotlib(invoice: InvoiceDetailOut, output_path: Path) -> Path:
    """Zero-extra-dependency PDF fallback using Matplotlib PdfPages + Pillow QR."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from PIL import Image

    settings = get_settings()
    fig = plt.figure(figsize=(8.27, 11.69), dpi=150)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 140)
    ax.axis("off")

    # Header bar
    ax.add_patch(plt.Rectangle((0, 123), 100, 17, color="#0f172a"))
    ax.text(5, 133, settings.company_name, color="white", fontsize=15, fontweight="bold")
    ax.text(5, 128, f"{settings.company_email} | {settings.company_phone}", color="#cbd5e1", fontsize=8)
    ax.text(95, 133, "INVOICE", color="white", fontsize=18, fontweight="bold", ha="right")
    ax.text(95, 127.5, f"{invoice.invoice_number}  [{invoice.status.upper()}]", color="#38bdf8", fontsize=9, fontweight="bold", ha="right")

    # Customer & Meta
    ax.text(5, 116, "BILL TO", color="#64748b", fontsize=8, fontweight="bold")
    ax.text(5, 112.5, invoice.customer_name[:42], color="#0f172a", fontsize=10.5, fontweight="bold")
    ax.text(5, 109, invoice.customer_company or "", color="#334155", fontsize=8.5)
    ax.text(5, 105.5, f"{invoice.customer_email or ''} | {invoice.customer_country or ''}", color="#475569", fontsize=8)

    ax.text(62, 116, "INVOICE DETAILS", color="#64748b", fontsize=8, fontweight="bold")
    ax.text(62, 112, f"Issue Date: {invoice.issue_date[:10]}", color="#0f172a", fontsize=8.5)
    ax.text(62, 108.5, f"Due Date:   {invoice.due_date[:10]}", color="#0f172a", fontsize=8.5)
    ax.text(62, 105, f"Recurring:  {invoice.recurring_interval if invoice.is_recurring else 'One-Time'}", color="#0f172a", fontsize=8.5)

    # Table Header
    ax.add_patch(plt.Rectangle((5, 95), 90, 4.5, color="#f1f5f9"))
    ax.text(6, 96.5, "SKU", fontsize=8, fontweight="bold", color="#334155")
    ax.text(18, 96.5, "DESCRIPTION", fontsize=8, fontweight="bold", color="#334155")
    ax.text(66, 96.5, "QTY", fontsize=8, fontweight="bold", color="#334155", ha="right")
    ax.text(80, 96.5, "PRICE", fontsize=8, fontweight="bold", color="#334155", ha="right")
    ax.text(94, 96.5, "TOTAL", fontsize=8, fontweight="bold", color="#334155", ha="right")

    y = 91
    for item in invoice.items[:14]:
        ax.text(6, y, (item.stock_code or "-")[:10], fontsize=8, color="#64748b")
        ax.text(18, y, item.description[:42], fontsize=8, color="#0f172a")
        ax.text(66, y, f"{item.quantity:g}", fontsize=8, color="#0f172a", ha="right")
        ax.text(80, y, _fmt_money(item.unit_price, invoice.currency), fontsize=8, color="#0f172a", ha="right")
        ax.text(94, y, _fmt_money(item.line_total, invoice.currency), fontsize=8, fontweight="bold", color="#0f172a", ha="right")
        ax.plot([5, 95], [y - 1.5, y - 1.5], color="#e2e8f0", linewidth=0.6)
        y -= 4.5

    # Totals
    ty = min(y - 6, 42)
    ax.text(63, ty, "Subtotal:", fontsize=8.5, color="#475569")
    ax.text(94, ty, _fmt_money(invoice.subtotal, invoice.currency), fontsize=8.5, ha="right")
    ax.text(63, ty - 4, f"Discount ({invoice.discount_percent:g}%):", fontsize=8.5, color="#475569")
    ax.text(94, ty - 4, f"-{_fmt_money(invoice.discount_amount, invoice.currency)}", fontsize=8.5, ha="right")
    ax.text(63, ty - 8, f"Tax ({invoice.tax_percent:g}%):", fontsize=8.5, color="#475569")
    ax.text(94, ty - 8, _fmt_money(invoice.tax_amount, invoice.currency), fontsize=8.5, ha="right")
    ax.text(63, ty - 12, "Amount Paid:", fontsize=8.5, color="#475569")
    ax.text(94, ty - 12, _fmt_money(invoice.amount_paid, invoice.currency), fontsize=8.5, ha="right")

    ax.add_patch(plt.Rectangle((62, ty - 19), 33, 5.5, color="#0f172a"))
    ax.text(63.5, ty - 17, "BALANCE DUE:", color="white", fontsize=9, fontweight="bold")
    ax.text(93.5, ty - 17, _fmt_money(invoice.balance_due, invoice.currency), color="white", fontsize=9, fontweight="bold", ha="right")

    # QR Image inset
    qr_png = generate_qr_png_bytes(invoice.qr_payload, box_size=6)
    qr_img = Image.open(io.BytesIO(qr_png))
    ax_qr = fig.add_axes([0.05, 0.12, 0.16, 0.16])
    ax_qr.imshow(qr_img)
    ax_qr.axis("off")

    ax.text(23, ty - 8, "Scan QR or visit Payment Link:", fontsize=8.5, fontweight="bold", color="#0f172a")
    ax.text(23, ty - 12, invoice.payment_link[:55], fontsize=7.5, color="#2563eb")
    ax.text(50, 6, f"Generated by {settings.company_name} - AI Invoice Generator", fontsize=7.5, color="#94a3b8", ha="center")

    with PdfPages(str(output_path)) as pdf:
        pdf.savefig(fig)
    plt.close(fig)
    return output_path


def generate_invoice_pdf(invoice: InvoiceDetailOut, output_dir: Optional[Path] = None) -> Path:
    """Generate and persist a professional PDF for the given invoice."""
    settings = get_settings()
    target_dir = output_dir or settings.resolve_path(settings.pdf_output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    output_path = target_dir / f"{invoice.invoice_number}.pdf"

    try:
        return _build_pdf_with_reportlab(invoice, output_path)
    except ImportError:
        return _build_pdf_with_matplotlib(invoice, output_path)
