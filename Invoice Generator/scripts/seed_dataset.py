"""CLI script to initialize SQLite database and import UCI Online Retail II dataset."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.database import get_db_session, init_db
from app.services.dataset_importer import import_uci_dataset


def main() -> None:
    db_path = init_db()
    print(f"[DB] Initialized SQLite database at: {db_path}")

    with get_db_session(db_path) as conn:
        result = import_uci_dataset(conn)
        print(
            f"[Dataset] Imported {result['customers_inserted']} customers, "
            f"{result['products_inserted']} products, and {result['invoices_inserted']} invoices "
            "from Dataset/online_retail_II.xlsx"
        )


if __name__ == "__main__":
    main()
