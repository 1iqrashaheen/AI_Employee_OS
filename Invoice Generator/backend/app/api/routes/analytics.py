import sqlite3
from fastapi import APIRouter, Depends

from app.db.database import get_db
from app.services.calculation_service import round_money
from app.services.reminder_service import refresh_overdue_statuses

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/summary")
def get_analytics_summary(conn: sqlite3.Connection = Depends(get_db)):
    refresh_overdue_statuses(conn)

    agg = conn.execute(
        """
        SELECT
            COUNT(*) AS total_invoices,
            COALESCE(SUM(total_amount), 0) AS total_billed,
            COALESCE(SUM(amount_paid), 0) AS total_collected,
            COALESCE(SUM(CASE WHEN status = 'Paid' THEN 1 ELSE 0 END), 0) AS paid_count,
            COALESCE(SUM(CASE WHEN status IN ('Unpaid', 'Partially Paid') THEN 1 ELSE 0 END), 0) AS pending_count,
            COALESCE(SUM(CASE WHEN status = 'Overdue' THEN 1 ELSE 0 END), 0) AS overdue_count,
            COALESCE(SUM(CASE WHEN status = 'Overdue' THEN (total_amount - amount_paid) ELSE 0 END), 0) AS overdue_amount,
            COALESCE(SUM(CASE WHEN is_recurring = 1 THEN 1 ELSE 0 END), 0) AS recurring_count
        FROM invoices
        """
    ).fetchone()

    total_billed = round_money(agg["total_billed"])
    total_collected = round_money(agg["total_collected"])
    outstanding = round_money(max(0.0, total_billed - total_collected))
    collection_rate = round((total_collected / total_billed) * 100, 1) if total_billed > 0 else 0.0

    recent_logs = conn.execute(
        """
        SELECT a.id, a.invoice_id, i.invoice_number, a.event_type, a.actor, a.message, a.created_at
        FROM activity_logs a
        LEFT JOIN invoices i ON i.id = a.invoice_id
        ORDER BY a.id DESC LIMIT 12
        """
    ).fetchall()

    return {
        "total_invoices": agg["total_invoices"],
        "total_billed": total_billed,
        "total_collected": total_collected,
        "total_outstanding": outstanding,
        "collection_rate": collection_rate,
        "paid_count": agg["paid_count"],
        "pending_count": agg["pending_count"],
        "overdue_count": agg["overdue_count"],
        "overdue_amount": round_money(agg["overdue_amount"]),
        "recurring_count": agg["recurring_count"],
        "recent_activity": [dict(r) for r in recent_logs],
    }
