from datetime import datetime, timezone
import sqlite3
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query

from app.db.database import get_db
from app.schemas.customer import CustomerCreate, CustomerOut, CustomerUpdate

router = APIRouter(prefix="/api/customers", tags=["Customers"])


@router.get("", response_model=List[CustomerOut])
def list_customers(
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    conn: sqlite3.Connection = Depends(get_db),
):
    query = """
        SELECT c.*,
               COUNT(i.id) AS invoice_count,
               COALESCE(SUM(i.total_amount), 0) AS total_billed
        FROM customers c
        LEFT JOIN invoices i ON i.customer_id = c.id
        WHERE 1=1
    """
    params: list = []
    if search:
        like = f"%{search.strip()}%"
        query += " AND (c.name LIKE ? OR c.external_customer_id LIKE ? OR c.country LIKE ? OR c.company LIKE ?)"
        params.extend([like, like, like, like])
    query += " GROUP BY c.id ORDER BY invoice_count DESC, c.id ASC LIMIT ?"
    params.append(limit)

    rows = conn.execute(query, params).fetchall()
    return [CustomerOut(**dict(r)) for r in rows]


@router.post("", response_model=CustomerOut, status_code=201)
def create_customer(payload: CustomerCreate, conn: sqlite3.Connection = Depends(get_db)):
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    try:
        cur = conn.execute(
            """
            INSERT INTO customers (external_customer_id, name, email, phone, company, country, address, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'manual', ?)
            """,
            (
                payload.external_customer_id,
                payload.name,
                payload.email,
                payload.phone,
                payload.company,
                payload.country,
                payload.address,
                now_iso,
            ),
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=400, detail=f"Customer already exists: {exc}")

    row = conn.execute("SELECT * FROM customers WHERE id = ?", (cur.lastrowid,)).fetchone()
    return CustomerOut(**dict(row), invoice_count=0, total_billed=0.0)


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: int, payload: CustomerUpdate, conn: sqlite3.Connection = Depends(get_db)):
    existing = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="Customer not found")

    updates = payload.model_dump(exclude_unset=True)
    if updates:
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        conn.execute(f"UPDATE customers SET {set_clause} WHERE id = ?", [*updates.values(), customer_id])
        conn.commit()

    row = conn.execute(
        """
        SELECT c.*, COUNT(i.id) AS invoice_count, COALESCE(SUM(i.total_amount), 0) AS total_billed
        FROM customers c LEFT JOIN invoices i ON i.customer_id = c.id
        WHERE c.id = ? GROUP BY c.id
        """,
        (customer_id,),
    ).fetchone()
    return CustomerOut(**dict(row))
