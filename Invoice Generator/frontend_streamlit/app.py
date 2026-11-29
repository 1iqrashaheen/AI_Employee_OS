"""
AI Employee OS — Invoice Generator (Streamlit App)

Features:
- Executive Dashboard & Analytics
- Create Invoice (UCI Online Retail II Customers & Products + Custom Items + Live Calculations)
- Invoices List, Branded Preview, QR Code, Payment Link, Payment Tracking & PDF Export
- Due Date & Overdue Reminders
- UCI Dataset Explorer (Customers & Products)
"""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sys
from typing import List

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.db.database import get_db_session, init_db
from app.schemas.invoice import InvoiceCreate, InvoiceItemInput, PaymentCreate
from app.services.calculation_service import calculate_invoice_totals, round_money
from app.services.dataset_importer import ensure_dataset_seeded, import_uci_dataset
from app.services.invoice_service import (
    create_invoice,
    generate_next_recurring_invoice,
    get_invoice_detail,
    list_invoices,
    log_activity,
    record_payment,
)
from app.services.pdf_service import CURRENCY_SYMBOLS, generate_invoice_pdf
from app.services.qr_service import generate_qr_png_bytes
from app.services.reminder_service import build_due_reminders, refresh_overdue_statuses

get_settings.cache_clear()

st.set_page_config(
    page_title="AI Employee OS — Invoice Generator",
    page_icon="🧾",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def bootstrap_database() -> None:
    init_db()
    with get_db_session() as conn:
        ensure_dataset_seeded(conn)


bootstrap_database()
settings = get_settings()


def fmt_money(amount: float, currency: str = "GBP") -> str:
    sym = CURRENCY_SYMBOLS.get(currency.upper(), f"{currency} ")
    return f"{sym}{amount:,.2f}"


st.markdown(
    """
    <style>
    .status-badge {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 700;
        color: white;
    }
    .badge-Paid { background-color: #10b981; }
    .badge-Unpaid { background-color: #3b82f6; }
    .badge-Partially { background-color: #f59e0b; }
    .badge-Overdue { background-color: #ef4444; }
    .badge-Draft { background-color: #64748b; }
    .invoice-card {
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        padding: 20px;
        background-color: #ffffff;
        color: #0f172a;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Sidebar
st.sidebar.title("🧾 Invoice Generator")
st.sidebar.caption("AI Employee OS — Billing Module")

page = st.sidebar.radio(
    "Navigation",
    [
        "📊 Dashboard & Analytics",
        "📝 Create Invoice",
        "🧾 All Invoices & Payments",
        "⏰ Due Date Reminders",
        "🗂️ UCI Dataset Explorer",
    ],
)

with st.sidebar.expander("🏢 Company Branding", expanded=False):
    st.write(f"**{settings.company_name}**")
    st.caption(settings.company_email)
    st.caption(settings.company_phone)
    st.caption(f"Default Currency: {settings.default_currency}")

with get_db_session() as conn:
    refresh_overdue_statuses(conn)
    db_counts = {
        "customers": conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0],
        "products": conn.execute("SELECT COUNT(*) FROM products").fetchone()[0],
        "invoices": conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0],
    }

st.sidebar.markdown("---")
st.sidebar.caption(
    f"📦 {db_counts['customers']} Customers • "
    f"{db_counts['products']} Products • "
    f"{db_counts['invoices']} Invoices"
)


# ══════════════════════════════════════════════════════════════════════════
# PAGE 1: DASHBOARD & ANALYTICS
# ══════════════════════════════════════════════════════════════════════════
if page == "📊 Dashboard & Analytics":
    st.title("📊 Invoice Generator — Executive Dashboard")
    st.caption("Billing overview powered by normalized UCI Online Retail II records.")

    with get_db_session() as conn:
        invoices = list_invoices(conn, limit=500)
        logs = conn.execute(
            """
            SELECT a.created_at, i.invoice_number, a.event_type, a.actor, a.message
            FROM activity_logs a
            LEFT JOIN invoices i ON i.id = a.invoice_id
            ORDER BY a.id DESC LIMIT 15
            """
        ).fetchall()

    total_billed = round_money(sum(i.total_amount for i in invoices))
    total_collected = round_money(sum(i.amount_paid for i in invoices))
    outstanding = round_money(sum(i.balance_due for i in invoices))
    overdue_count = sum(1 for i in invoices if i.status == "Overdue")
    paid_count = sum(1 for i in invoices if i.status == "Paid")
    rate = round((total_collected / total_billed) * 100, 1) if total_billed > 0 else 0.0

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Invoices", len(invoices))
    c2.metric("Billed", fmt_money(total_billed))
    c3.metric("Collected", fmt_money(total_collected), f"{rate}%")
    c4.metric("Outstanding", fmt_money(outstanding))
    c5.metric("Overdue", overdue_count, f"{paid_count} Paid")

    if invoices:
        df = pd.DataFrame([i.model_dump() for i in invoices])
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("Status Breakdown")
            ss = df.groupby("status", as_index=False).agg(Amount=("total_amount", "sum"))
            fig = px.pie(
                ss,
                names="status",
                values="Amount",
                hole=0.45,
                color="status",
                color_discrete_map={
                    "Paid": "#10b981",
                    "Unpaid": "#3b82f6",
                    "Partially Paid": "#f59e0b",
                    "Overdue": "#ef4444",
                    "Draft": "#64748b",
                },
            )
            fig.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=320)
            st.plotly_chart(fig, use_container_width=True)
        with col2:
            st.subheader("Top Billed Customers")
            cs = (
                df.groupby("customer_name", as_index=False)["total_amount"]
                .sum()
                .sort_values("total_amount", ascending=False)
                .head(8)
            )
            fig2 = px.bar(cs, x="total_amount", y="customer_name", orientation="h", color_discrete_sequence=["#0f172a"])
            fig2.update_layout(margin=dict(t=10, b=10, l=10, r=10), height=320, yaxis=dict(autorange="reversed"))
            st.plotly_chart(fig2, use_container_width=True)

    st.subheader("⚡ Recent Activity")
    if logs:
        st.dataframe(pd.DataFrame([dict(r) for r in logs]), use_container_width=True, hide_index=True)
    else:
        st.info("No activity yet.")


# ══════════════════════════════════════════════════════════════════════════
# PAGE 2: CREATE INVOICE
# ══════════════════════════════════════════════════════════════════════════
elif page == "📝 Create Invoice":
    st.title("📝 Create New Invoice")
    st.caption("Select a customer & products from the UCI dataset or add custom items.")

    with get_db_session() as conn:
        customers_rows = [dict(r) for r in conn.execute("SELECT * FROM customers ORDER BY id ASC LIMIT 250").fetchall()]
        products_rows = [dict(r) for r in conn.execute("SELECT * FROM products ORDER BY id ASC LIMIT 300").fetchall()]

    with st.expander("➕ Quick Add New Customer", expanded=False):
        with st.form("new_customer_form"):
            nc1, nc2, nc3 = st.columns(3)
            new_name = nc1.text_input("Customer Name *")
            new_email = nc2.text_input("Email")
            new_country = nc3.text_input("Country", value="United Kingdom")
            new_company = st.text_input("Company Name")
            if st.form_submit_button("Save Customer"):
                if not new_name.strip():
                    st.error("Customer Name is required.")
                else:
                    with get_db_session() as conn:
                        conn.execute(
                            """
                            INSERT INTO customers (name, email, company, country, source, created_at)
                            VALUES (?, ?, ?, ?, 'manual', ?)
                            """,
                            (
                                new_name.strip(),
                                new_email.strip() or None,
                                new_company.strip() or None,
                                new_country.strip(),
                                datetime.now(timezone.utc).isoformat(),
                            ),
                        )
                    st.success(f"Customer '{new_name}' added!")
                    st.rerun()

    if "builder_items" not in st.session_state:
        first_p = products_rows[0] if products_rows else None
        st.session_state["builder_items"] = (
            [
                {
                    "product_id": first_p["id"],
                    "stock_code": first_p["stock_code"],
                    "description": first_p["name"],
                    "quantity": 2.0,
                    "unit_price": float(first_p["unit_price"]),
                }
            ]
            if first_p
            else []
        )

    cust_options = {f"{c['name']} [{c['external_customer_id'] or 'Manual'}]": c for c in customers_rows}
    selected_cust_label = st.selectbox("Select Customer", list(cust_options.keys()))
    selected_cust = cust_options[selected_cust_label]

    col_d1, col_d2, col_d3, col_d4 = st.columns(4)
    issue_dt = col_d1.date_input("Issue Date", value=date.today())
    due_dt = col_d2.date_input("Due Date", value=date.today() + timedelta(days=14))
    discount_pct = col_d3.number_input("Discount (%)", min_value=0.0, max_value=100.0, value=0.0, step=1.0)
    tax_pct = col_d4.number_input("Tax / VAT (%)", min_value=0.0, max_value=100.0, value=10.0, step=1.0)

    col_s1, col_s2, col_s3 = st.columns(3)
    inv_status = col_s1.selectbox("Initial Status", ["Unpaid", "Draft", "Paid"])
    is_recurring = col_s2.checkbox("Recurring Invoice?")
    rec_interval = col_s3.selectbox("Recurring Interval", ["Monthly", "Weekly", "Quarterly", "Yearly"], disabled=not is_recurring)

    st.markdown("### Line Items")
    prod_options = {f"{p['name']} ({p['stock_code']}) — £{p['unit_price']:.2f}": p for p in products_rows}
    add_c1, add_c2, add_c3 = st.columns([3, 1, 1])
    chosen_prod_label = add_c1.selectbox("Add UCI Catalog Product", list(prod_options.keys()))
    add_qty = add_c2.number_input("Qty", min_value=1.0, value=2.0, step=1.0)
    if add_c3.button("➕ Add Product", use_container_width=True):
        p = prod_options[chosen_prod_label]
        st.session_state["builder_items"].append(
            {
                "product_id": p["id"],
                "stock_code": p["stock_code"],
                "description": p["name"],
                "quantity": float(add_qty),
                "unit_price": float(p["unit_price"]),
            }
        )

    with st.expander("Add Custom Item (Non-Catalog)", expanded=False):
        cc1, cc2, cc3, cc4 = st.columns([3, 1, 1, 1])
        c_desc = cc1.text_input("Custom Description", value="Laptop")
        c_qty = cc2.number_input("Custom Qty", min_value=1.0, value=1.0, step=1.0)
        c_price = cc3.number_input("Unit Price", min_value=0.0, value=800.0, step=10.0)
        if cc4.button("Add Custom", use_container_width=True):
            st.session_state["builder_items"].append(
                {
                    "product_id": None,
                    "stock_code": "CUSTOM",
                    "description": c_desc.strip() or "Custom Service",
                    "quantity": float(c_qty),
                    "unit_price": float(c_price),
                }
            )

    current_items: List[dict] = st.session_state["builder_items"]
    if current_items:
        edit_df = pd.DataFrame(current_items)
        edit_df["line_total"] = (edit_df["quantity"] * edit_df["unit_price"]).round(2)
        st.dataframe(edit_df[["stock_code", "description", "quantity", "unit_price", "line_total"]], use_container_width=True, hide_index=True)

        if st.button("🗑️ Clear Line Items"):
            st.session_state["builder_items"] = []
            st.rerun()

        totals = calculate_invoice_totals(
            [InvoiceItemInput(**it) for it in current_items],
            discount_percent=discount_pct,
            tax_percent=tax_pct,
        )
        t1, t2, t3, t4 = st.columns(4)
        t1.metric("Subtotal", fmt_money(totals.subtotal))
        t2.metric("Discount", f"-{fmt_money(totals.discount_amount)}")
        t3.metric("Tax", fmt_money(totals.tax_amount))
        t4.metric("Grand Total", fmt_money(totals.total_amount))

    notes = st.text_input("Invoice Notes", value="Thank you for your business! Please pay before the due date.")

    if st.button("✅ Create Invoice", type="primary", use_container_width=True):
        if not current_items:
            st.error("Please add at least one line item.")
        else:
            with get_db_session() as conn:
                created = create_invoice(
                    conn,
                    InvoiceCreate(
                        customer_id=selected_cust["id"],
                        issue_date=issue_dt.isoformat(),
                        due_date=due_dt.isoformat(),
                        status=inv_status,  # type: ignore[arg-type]
                        discount_percent=discount_pct,
                        tax_percent=tax_pct,
                        notes=notes,
                        is_recurring=is_recurring,
                        recurring_interval=rec_interval if is_recurring else None,  # type: ignore[arg-type]
                        items=[InvoiceItemInput(**it) for it in current_items],
                        source="streamlit_ui",
                    ),
                )
            st.session_state["selected_invoice_id"] = created.id
            st.success(f"Invoice **{created.invoice_number}** created! Go to **🧾 All Invoices & Payments** to view preview, QR code, and PDF.")


# ══════════════════════════════════════════════════════════════════════════
# PAGE 3: ALL INVOICES & PAYMENTS
# ══════════════════════════════════════════════════════════════════════════
elif page == "🧾 All Invoices & Payments":
    st.title("🧾 Invoices, Payments, QR Code & PDF")

    f1, f2 = st.columns([1, 2])
    status_filter = f1.selectbox("Status Filter", ["All", "Paid", "Unpaid", "Partially Paid", "Overdue", "Draft"])
    search_q = f2.text_input("Search Invoice # or Customer")

    with get_db_session() as conn:
        invoices = list_invoices(conn, status=status_filter, search=search_q, limit=200)

    if not invoices:
        st.info("No invoices found.")
    else:
        tbl = pd.DataFrame(
            [
                {
                    "ID": i.id,
                    "Invoice #": i.invoice_number,
                    "Customer": i.customer_name,
                    "Status": i.status,
                    "Issue": i.issue_date[:10],
                    "Due": i.due_date[:10],
                    "Total": fmt_money(i.total_amount, i.currency),
                    "Paid": fmt_money(i.amount_paid, i.currency),
                    "Balance": fmt_money(i.balance_due, i.currency),
                    "Recurring": i.recurring_interval or "No",
                }
                for i in invoices
            ]
        )
        st.dataframe(tbl, use_container_width=True, hide_index=True)

        inv_map = {f"{i.invoice_number} — {i.customer_name} ({i.status})": i.id for i in invoices}
        default_idx = 0
        if "selected_invoice_id" in st.session_state:
            ids_list = list(inv_map.values())
            if st.session_state["selected_invoice_id"] in ids_list:
                default_idx = ids_list.index(st.session_state["selected_invoice_id"])

        chosen = st.selectbox("Select Invoice", list(inv_map.keys()), index=default_idx)

        with get_db_session() as conn:
            detail = get_invoice_detail(conn, inv_map[chosen])

        if detail:
            st.markdown("---")
            left, right = st.columns([2, 1])

            with left:
                badge_cls = "badge-Partially" if detail.status == "Partially Paid" else f"badge-{detail.status}"
                st.markdown(
                    f"""
                    <div class="invoice-card">
                        <div style="display:flex; justify-content:space-between; align-items:center;">
                            <div>
                                <h2 style="margin:0;">{settings.company_name}</h2>
                                <small>{settings.company_email} • {settings.company_phone}</small>
                            </div>
                            <div style="text-align:right;">
                                <h3 style="margin:0;">{detail.invoice_number}</h3>
                                <span class="status-badge {badge_cls}">{detail.status.upper()}</span>
                            </div>
                        </div>
                        <hr/>
                        <p><strong>Bill To:</strong> {detail.customer_name} ({detail.customer_company or 'Client'})<br/>
                        <small>{detail.customer_email or ''} | {detail.customer_country or ''}</small></p>
                        <p><strong>Issue:</strong> {detail.issue_date[:10]} &nbsp;|&nbsp; <strong>Due:</strong> {detail.due_date[:10]} &nbsp;|&nbsp; <strong>Recurring:</strong> {detail.recurring_interval if detail.is_recurring else 'One-Time'}</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                items_df = pd.DataFrame(
                    [
                        {
                            "SKU": it.stock_code or "-",
                            "Item": it.description,
                            "Qty": it.quantity,
                            "Price": fmt_money(it.unit_price, detail.currency),
                            "Total": fmt_money(it.line_total, detail.currency),
                        }
                        for it in detail.items
                    ]
                )
                st.dataframe(items_df, use_container_width=True, hide_index=True)

                s1, s2, s3, s4, s5 = st.columns(5)
                s1.metric("Subtotal", fmt_money(detail.subtotal, detail.currency))
                s2.metric("Discount", f"-{fmt_money(detail.discount_amount, detail.currency)}")
                s3.metric("Tax", fmt_money(detail.tax_amount, detail.currency))
                s4.metric("Total", fmt_money(detail.total_amount, detail.currency))
                s5.metric("Balance", fmt_money(detail.balance_due, detail.currency))

            with right:
                st.subheader("📱 QR Code & Payment Link")
                qr_png = generate_qr_png_bytes(detail.qr_payload, box_size=6)
                st.image(qr_png, caption="Scan to Pay", width=160)
                st.code(detail.payment_link)

                pdf_path = generate_invoice_pdf(detail)
                st.download_button(
                    "📄 Download Branded PDF",
                    pdf_path.read_bytes(),
                    f"{detail.invoice_number}.pdf",
                    "application/pdf",
                    use_container_width=True,
                    type="primary",
                )

                if detail.balance_due > 0:
                    st.markdown("#### 💳 Record Payment")
                    pay_amt = st.number_input("Amount", min_value=0.01, max_value=float(detail.balance_due), value=float(detail.balance_due))
                    pay_method = st.selectbox("Method", ["Payment Link", "Bank Transfer", "Credit Card", "Cash"])
                    if st.button("✅ Record Payment", use_container_width=True):
                        with get_db_session() as conn:
                            updated = record_payment(conn, detail.id, PaymentCreate(amount=pay_amt, payment_method=pay_method))
                        if updated:
                            st.success(f"Payment recorded! Status: **{updated.status}**")
                            st.rerun()
                else:
                    st.success("✅ Fully Paid")

                if detail.is_recurring:
                    if st.button("🔁 Generate Next Recurring Invoice", use_container_width=True):
                        with get_db_session() as conn:
                            nxt = generate_next_recurring_invoice(conn, detail.id)
                        if nxt:
                            st.session_state["selected_invoice_id"] = nxt.id
                            st.success(f"Generated next recurring invoice: **{nxt.invoice_number}**")
                            st.rerun()

            with st.expander("💳 Payment History & Audit Trail"):
                if detail.payments:
                    st.dataframe(pd.DataFrame([p.model_dump() for p in detail.payments]), use_container_width=True, hide_index=True)
                if detail.activity_logs:
                    st.dataframe(pd.DataFrame([a.model_dump() for a in detail.activity_logs]), use_container_width=True, hide_index=True)


# ══════════════════════════════════════════════════════════════════════════
# PAGE 4: DUE DATE REMINDERS
# ══════════════════════════════════════════════════════════════════════════
elif page == "⏰ Due Date Reminders":
    st.title("⏰ Due Date & Overdue Reminders")

    days = st.slider("Include invoices due within (days):", 0, 30, 7)
    with get_db_session() as conn:
        reminders = build_due_reminders(conn, include_upcoming_days=days)

    if not reminders:
        st.success("🎉 No overdue or upcoming invoices!")
    else:
        for rem in reminders:
            tag = (
                f"🔴 {rem.days_overdue} days OVERDUE"
                if rem.days_overdue > 0
                else ("🟡 Due TODAY" if rem.days_overdue == 0 else f"🔵 Due in {abs(rem.days_overdue)} days")
            )
            with st.expander(f"{rem.invoice_number} — {rem.customer_name} | {fmt_money(rem.balance_due, rem.currency)} | {tag}", expanded=rem.days_overdue > 0):
                st.write(f"**Subject:** {rem.subject}")
                st.text_area("Draft Message:", value=rem.message_body, height=130, key=f"rem_{rem.invoice_id}")
                c_e, c_w = st.columns(2)
                if c_e.button("📧 Log Email Reminder Sent", key=f"email_{rem.invoice_id}"):
                    with get_db_session() as conn:
                        log_activity(conn, rem.invoice_id, "REMINDER_SENT", "Reminder Agent", f"Dispatched Email reminder for {rem.invoice_number}.")
                    st.success(f"Logged Email reminder for {rem.invoice_number}.")
                if c_w.button("💬 Log WhatsApp Reminder Sent", key=f"wa_{rem.invoice_id}"):
                    with get_db_session() as conn:
                        log_activity(conn, rem.invoice_id, "REMINDER_SENT", "Reminder Agent", f"Dispatched WhatsApp reminder for {rem.invoice_number}.")
                    st.success(f"Logged WhatsApp reminder for {rem.invoice_number}.")


# ══════════════════════════════════════════════════════════════════════════
# PAGE 5: UCI DATASET EXPLORER
# ══════════════════════════════════════════════════════════════════════════
elif page == "🗂️ UCI Dataset Explorer":
    st.title("🗂️ UCI Online Retail II — Normalized Dataset Explorer")
    st.caption("Organized into 3 logical tables (`customers`, `products`, `invoices + invoice_items`).")

    if st.button("🔄 Re-sync from Dataset/online_retail_II.xlsx"):
        with get_db_session() as conn:
            res = import_uci_dataset(conn)
        st.success(f"Sync complete: +{res['customers_inserted']} customers, +{res['products_inserted']} products, +{res['invoices_inserted']} invoices.")

    with get_db_session() as conn:
        cust_df = pd.read_sql_query(
            """
            SELECT c.id, c.external_customer_id, c.name, c.country, c.email,
                   COUNT(i.id) AS invoice_count, ROUND(COALESCE(SUM(i.total_amount), 0), 2) AS total_billed
            FROM customers c
            LEFT JOIN invoices i ON i.customer_id = c.id
            GROUP BY c.id ORDER BY invoice_count DESC, c.id ASC
            """,
            conn,
        )
        prod_df = pd.read_sql_query(
            "SELECT id, stock_code, name, unit_price, category, currency, source FROM products ORDER BY id ASC",
            conn,
        )

    tab1, tab2 = st.tabs([f"Customers ({len(cust_df)})", f"Products ({len(prod_df)})"])
    with tab1:
        q_c = st.text_input("Filter Customers by Name / ID / Country")
        if q_c:
            mask = cust_df.astype(str).apply(lambda col: col.str.contains(q_c, case=False, na=False)).any(axis=1)
            st.dataframe(cust_df[mask], use_container_width=True, hide_index=True)
        else:
            st.dataframe(cust_df, use_container_width=True, hide_index=True)

    with tab2:
        q_p = st.text_input("Filter Products by Stock Code / Name")
        if q_p:
            mask = prod_df.astype(str).apply(lambda col: col.str.contains(q_p, case=False, na=False)).any(axis=1)
            st.dataframe(prod_df[mask], use_container_width=True, hide_index=True)
        else:
            st.dataframe(prod_df, use_container_width=True, hide_index=True)
