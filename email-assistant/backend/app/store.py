import json
from typing import Optional

from . import config, gmail, google_auth
from .config import DATA_FILE
from .schemas import Email


def load_emails() -> list[Email]:
    with open(DATA_FILE, encoding="utf-8") as f:
        raw = json.load(f)
    return [Email.model_validate(item) for item in raw]


def _thread_extras() -> list[Email]:
    try:
        with open(config.THREADS_FILE, encoding="utf-8") as f:
            return [Email.model_validate(item) for item in json.load(f)]
    except FileNotFoundError:
        return []


def get_thread(thread_id: str) -> list[Email]:
    """Every message of one conversation, oldest first. Sample threads, or a real Gmail thread ("gmail:..." ids)."""
    if thread_id.startswith(gmail.ID_PREFIX):
        return gmail.get_thread(thread_id[len(gmail.ID_PREFIX):])
    msgs = [e for e in load_emails() + _thread_extras() if e.thread_id == thread_id]
    return sorted(msgs, key=lambda e: e.date)


def owner_address() -> Optional[str]:
    """The mailbox owner's address: the connected Gmail account, or the sample owner."""
    st = google_auth.status()
    return st["email"] if st["connected"] else config.SAMPLE_OWNER_EMAIL


def is_from_me(email: Email, owner: Optional[str] = None) -> bool:
    owner = (owner or owner_address() or "").lower()
    return bool(owner) and owner in email.sender.lower()


def get_email(email_id: str) -> Optional[Email]:
    """A sample email by id, or (for ids like "gmail:abc") a real email fetched from the connected Gmail.

    Gmail problems raise GoogleError, which the API turns into a clear message.
    """
    if email_id.startswith(gmail.ID_PREFIX):
        return gmail.get_message(email_id[len(gmail.ID_PREFIX):])
    return next((e for e in load_emails() + _thread_extras() if e.id == email_id), None)
