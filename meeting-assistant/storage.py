import json
import os
import threading
from datetime import datetime
from typing import Optional

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "meetings.json")
_lock = threading.Lock()


def _read() -> list:
    if not os.path.exists(DATA_FILE):
        return []
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return []


def save_meeting(meeting_date: str, source: str, result: dict, transcript: Optional[str] = None) -> dict:
    """Save one summarized meeting to a local JSON file and return the saved record."""
    with _lock:
        records = _read()
        next_id = max((r.get("id", 0) for r in records), default=0) + 1
        record = {
            "id": next_id,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "meeting_date": meeting_date,
            "source": source,  # "text" or "audio"
            "transcript": transcript,
            "result": result,
        }
        records.append(record)
        os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=2)
        return record


def list_meetings() -> list:
    """Return all saved meetings, newest first."""
    with _lock:
        return list(reversed(_read()))
