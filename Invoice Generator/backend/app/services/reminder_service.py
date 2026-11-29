from datetime import date, datetime, timezone
import sqlite3
from typing import List

from app.schemas.invoice import ReminderOut
from app.services.calculation_service import round_money


def refresh_overdue_statuses(conn: sqlite3.Connection) -> int:
    """Update Unpaid invoices whose due_date has passed to Overdue."""
    today_str = date.today().isoformat()
    cur = conn.execute(
        """
        UPDATE invoices
        SET status = 'Overdue', updated_at = ?
        WHERE status = 'Unpaid' AND date(due_date) < date(?) AND amount_paid < total_amount
        """,
        (datetime.now(timezone.utc).replace(microsecond=0).isoformat(), today_str),
    )
    conn.commit()
    return cur.rowcount


def build_due_reminders(conn: sqlite3.Connection, include_upcoming_days: int = 5) -> List[ReminderOut]:
    """Generate actionable payment reminders for Overdue and soon-due invoices."""
    refresh_overdue_statuses(conn)
    today = date.today()

    rows = conn.execute(
        """
        SELECT i.*, c.name AS customer_name, c.email AS customer_email
        FROM invoices i
        JOIN customers c ON c.id = i.customer_id
        WHERE i.status IN ('Overdue', 'Unpaid', 'Partially Paid')
          AND (i.total_amount - i.amount_paid) > 0.009
        ORDER BY date(i.due_date) ASC
        """
    ).fetchall()

    reminders: List[ReminderOut] = []
    for row in rows:
        due_dt = datetime.strptime(row["due_date"][:10], "%Y-%m-%d").date()
        days_overdue = (today - due_dt).days
        if days_overdue < -include_upcoming_days:
            continue

        balance_due = round_money(row["total_amount"] - row["amount_paid"])
        if days_overdue > 0:
            subject = f"Overdue Notice: Invoice {row['invoice_number']} ({days_overdue} days past due)"
            body = (
                f"Dear {row['customer_name']},\n\n"
                f"This is a friendly reminder that Invoice {row['invoice_number']} with a balance of "
                f"{row['currency']} {balance_due:,.2f} was due on {row['due_date'][:10]} "
                f"({days_overdue} day(s) overdue).\n\n"
                f"You can complete your payment instantly via our secure payment link:\n"
                f"{row['payment_link']}\n\n"
                f"Thank you,\nAI Employee OS Billing Team"
            )
        elif days_overdue == 0:
            subject = f"Payment Due Today: Invoice {row['invoice_number']}"
            body = (
                f"Dear {row['customer_name']},\n\n"
                f"Invoice {row['invoice_number']} for {row['currency']} {balance_due:,.2f} is due today.\n"
                f"Pay online anytime here: {row['payment_link']}\n\n"
                f"Best regards,\nAI Employee OS Billing Team"
            )
        else:
            days_left = abs(days_overdue)
            subject = f"Upcoming Payment Reminder: Invoice {row['invoice_number']} (due in {days_left} days)"
            body = (
                f"Dear {row['customer_name']},\n\n"
                f"Just a quick heads-up that Invoice {row['invoice_number']} for "
                f"{row['currency']} {balance_due:,.2f} is due on {row['due_date'][:10]}.\n"
                f"Payment Link: {row['payment_link']}\n\n"
                f"Best regards,\nAI Employee OS Billing Team"
            )

        reminders.append(
            ReminderOut(
                invoice_id=row["id"],
                invoice_number=row["invoice_number"],
                customer_name=row["customer_name"],
                customer_email=row["customer_email"],
                status=row["status"],
                due_date=row["due_date"],
                days_overdue=days_overdue,
                balance_due=balance_due,
                currency=row["currency"],
                channel="Email + WhatsApp Ready",
                subject=subject,
                message_body=body,
            )
        )
    return reminders
