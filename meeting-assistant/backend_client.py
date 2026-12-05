"""Saves a summarized meeting to the shared team backend (records + tasks API)."""
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import requests
from dotenv import load_dotenv

load_dotenv()

TIMEOUT = 90  # free hosting can take a while to wake up
LOCAL_TZ = timezone(timedelta(hours=5))  # Pakistan time (UTC+05:00)


class BackendError(Exception):
    """The backend refused the request or could not be reached."""


class BackendConfigError(BackendError):
    """Backend settings are missing in the .env file."""


def _settings() -> dict:
    s = {
        "url": os.getenv("BACKEND_URL", "").rstrip("/"),
        "email": os.getenv("BACKEND_EMAIL", ""),
        "password": os.getenv("BACKEND_PASSWORD", ""),
        "customer_id": os.getenv("BACKEND_CUSTOMER_ID", ""),
        "login_path": os.getenv("BACKEND_LOGIN_PATH", "/api/v1/auth/login"),
    }
    missing = [k for k in ("url", "email", "password", "customer_id") if not s[k]]
    if missing:
        names = ", ".join("BACKEND_" + m.upper() for m in missing)
        raise BackendConfigError(f"Backend settings are missing in .env: {names}")
    return s


def _find(obj: Any, keys: tuple) -> Optional[Any]:
    """Find the first non-empty value for any of the keys, searching nested data."""
    if isinstance(obj, dict):
        for k in keys:
            if obj.get(k):
                return obj[k]
        for v in obj.values():
            found = _find(v, keys)
            if found:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _find(v, keys)
            if found:
                return found
    return None


def _request(method: str, url: str, **kwargs) -> Any:
    try:
        resp = requests.request(method, url, timeout=TIMEOUT, **kwargs)
    except requests.exceptions.RequestException as e:
        raise BackendError(f"Could not reach the backend: {e}")
    if resp.status_code >= 400:
        raise BackendError(f"Backend error {resp.status_code} at {url}: {resp.text[:300]}")
    try:
        return resp.json()
    except ValueError:
        raise BackendError(f"Backend did not return JSON at {url}")


def _login(s: dict) -> str:
    body = _request("POST", s["url"] + s["login_path"],
                    json={"email": s["email"], "password": s["password"]})
    token = _find(body, ("access_token", "accessToken", "token"))
    if not token:
        raise BackendError("Login worked but no access token was found in the response.")
    return token


def _deadline_to_datetime(deadline: Optional[str]) -> Optional[str]:
    """Turn 'YYYY-MM-DD' into a timezone-aware date-time (17:00, UTC+05:00).

    The backend requires a timezone in due_date, e.g. 2026-11-20T17:00:00+05:00.
    """
    if not deadline:
        return None
    try:
        day = datetime.strptime(deadline.strip(), "%Y-%m-%d")
    except ValueError:
        return None  # unreadable deadline: create the task without a due date
    return day.replace(hour=17, tzinfo=LOCAL_TZ).isoformat()


def save_meeting_to_backend(result: dict, meeting_date: str, create_tasks: bool = True) -> dict:
    """Create a 'meeting_summary' record and (optionally) one task per action item."""
    s = _settings()
    headers = {"Authorization": f"Bearer {_login(s)}"}

    record_payload = {
        "type": "meeting_summary",
        "customer_id": s["customer_id"],
        "title": f"Meeting summary {meeting_date}",
        "status": "completed",
        "data": {
            "meeting_date": meeting_date,
            "summary": result["summary"],
            "key_decisions": result["key_decisions"],
            "action_items": result["action_items"],
        },
    }
    body = _request("POST", s["url"] + "/api/v1/records", json=record_payload, headers=headers)
    record_id = _find(body, ("id",))

    report = {"record_id": record_id, "tasks_created": 0, "task_errors": []}
    if not create_tasks:
        return report

    for item in result["action_items"]:
        title = (item.get("task") or "").strip()[:200]
        if not title:
            continue
        owner = item.get("owner") or "Not specified"
        payload = {
            "title": title,
            "description": f"From the meeting on {meeting_date}. Owner mentioned in the meeting: {owner}.",
            "status": "todo",
            "priority": "medium",
            "customer_id": s["customer_id"],
        }
        if record_id:
            payload["record_id"] = record_id
        due = _deadline_to_datetime(item.get("deadline"))
        if due:
            payload["due_date"] = due
        try:
            _request("POST", s["url"] + "/api/v1/tasks", json=payload, headers=headers)
            report["tasks_created"] += 1
        except BackendError as e:
            report["task_errors"].append(f"{title}: {e}")

    return report
