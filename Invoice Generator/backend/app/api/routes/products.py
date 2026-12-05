from datetime import datetime, timezone
import sqlite3
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query

from app.db.database import get_db
from app.schemas.product import ProductCreate, ProductOut

router = APIRouter(prefix="/api/products", tags=["Products"])


@router.get("", response_model=List[ProductOut])
def list_products(
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=150, ge=1, le=500),
    conn: sqlite3.Connection = Depends(get_db),
):
    query = "SELECT * FROM products WHERE 1=1"
    params: list = []
    if search:
        like = f"%{search.strip()}%"
        query += " AND (name LIKE ? OR stock_code LIKE ? OR category LIKE ?)"
        params.extend([like, like, like])
    query += " ORDER BY id ASC LIMIT ?"
    params.append(limit)
    rows = conn.execute(query, params).fetchall()
    return [ProductOut(**dict(r)) for r in rows]


@router.post("", response_model=ProductOut, status_code=201)
def create_product(payload: ProductCreate, conn: sqlite3.Connection = Depends(get_db)):
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    try:
        cur = conn.execute(
            """
            INSERT INTO products (stock_code, name, unit_price, category, currency, source, created_at)
            VALUES (?, ?, ?, ?, ?, 'manual', ?)
            """,
            (
                payload.stock_code,
                payload.name,
                payload.unit_price,
                payload.category,
                payload.currency,
                now_iso,
            ),
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=400, detail=f"Stock code already exists: {exc}")

    row = conn.execute("SELECT * FROM products WHERE id = ?", (cur.lastrowid,)).fetchone()
    return ProductOut(**dict(row))
