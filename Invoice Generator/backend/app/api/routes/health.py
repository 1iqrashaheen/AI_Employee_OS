import sqlite3
from fastapi import APIRouter, Depends, HTTPException

from app.core.config import get_settings
from app.db.database import get_db
from app.services.dataset_importer import import_uci_dataset

router = APIRouter(prefix="/api", tags=["Health & Dataset"])


@router.get("/health")
def health_check(conn: sqlite3.Connection = Depends(get_db)):
    settings = get_settings()
    cust_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM customers").fetchone()["cnt"]
    prod_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM products").fetchone()["cnt"]
    inv_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM invoices").fetchone()["cnt"]
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "database_stats": {
            "customers": cust_cnt,
            "products": prod_cnt,
            "invoices": inv_cnt,
        },
    }


@router.post("/dataset/import")
def trigger_dataset_import(conn: sqlite3.Connection = Depends(get_db)):
    try:
        summary = import_uci_dataset(conn)
        return {"status": "imported", **summary}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
