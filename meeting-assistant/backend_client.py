"""Saves a summarized meeting to the shared team backend (records + tasks API)."""
import os
from typing import Any, Optional

import requests
from dotenv import load_dotenv

load_dotenv()

TIMEOUT = 90  # free hosting can take a while to wake up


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
        if item.get("deadline"):
            payload["due_date"] = f"{item['deadline']}T17:00:00"
        try:
            _request("POST", s["url"] + "/api/v1/tasks", json=payload, headers=headers)
            report["tasks_created"] += 1
        except BackendError as e:
            report["task_errors"].append(f"{title}: {e}")

    return report
