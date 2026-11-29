import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional

from app.core.config import get_settings


SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def get_db_path(custom_path: Optional[str] = None) -> Path:
    settings = get_settings()
    path = Path(custom_path) if custom_path else settings.resolve_path(settings.database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def create_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    resolved = db_path or get_db_path()
    conn = sqlite3.connect(str(resolved), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Optional[Path] = None) -> Path:
    resolved = db_path or get_db_path()
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = create_connection(resolved)
    try:
        conn.executescript(schema_sql)
        conn.commit()
    finally:
        conn.close()
    return resolved


@contextmanager
def get_db_session(db_path: Optional[Path] = None) -> Generator[sqlite3.Connection, None, None]:
    conn = create_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_db() -> Generator[sqlite3.Connection, None, None]:
    """FastAPI dependency yielding a SQLite connection."""
    with get_db_session() as conn:
        yield conn
