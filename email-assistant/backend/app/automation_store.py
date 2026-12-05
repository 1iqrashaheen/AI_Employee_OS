"""Small JSON file that remembers: auto-reply settings, auto-reply results, and scheduled follow-ups."""
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .schemas import AutoReplyResult, AutoReplySettings, FollowUp


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class AutomationError(Exception):
    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.status_code = status_code


class AutomationStore:
    MAX_RESULTS = 200

    def __init__(self, path: Path):
        self.path = Path(path)
        self.lock = threading.RLock()

    # ---- storage ---------------------------------------------------------------
    def _read(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            data = {}
        except (json.JSONDecodeError, OSError) as e:
            raise AutomationError("Saved automation data could not be read. Check data/automation.json.", 500) from e
        data.setdefault("settings", {})
        data.setdefault("results", {})
        data.setdefault("followups", {})
        return data

    def _write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)  # atomic

    # ---- auto-reply settings and results -------------------------------------------
    def get_settings(self) -> AutoReplySettings:
        with self.lock:
            return AutoReplySettings.model_validate(self._read()["settings"])

    def save_settings(self, settings: AutoReplySettings) -> AutoReplySettings:
        with self.lock:
            data = self._read()
            data["settings"] = settings.model_dump(mode="json")
            self._write(data)
            return settings

    def get_result(self, email_id: str) -> Optional[AutoReplyResult]:
        with self.lock:
            raw = self._read()["results"].get(email_id)
        return AutoReplyResult.model_validate(raw) if raw else None

    def save_result(self, result: AutoReplyResult) -> None:
        with self.lock:
            data = self._read()
            data["results"][result.email_id] = result.model_dump(mode="json")
            if len(data["results"]) > self.MAX_RESULTS:  # forget the oldest
                for k in sorted(data["results"], key=lambda k: data["results"][k]["at"])[: len(data["results"]) - self.MAX_RESULTS]:
                    del data["results"][k]
            self._write(data)

    def list_results(self, limit: int = 50) -> list[AutoReplyResult]:
        with self.lock:
            items = [AutoReplyResult.model_validate(r) for r in self._read()["results"].values()]
        return sorted(items, key=lambda r: r.at, reverse=True)[:limit]

    def clear_results(self) -> None:
        with self.lock:
            data = self._read()
            data["results"] = {}
            self._write(data)

    # ---- follow-ups -----------------------------------------------------------------------
    def list_followups(self) -> list[FollowUp]:
        with self.lock:
            items = [FollowUp.model_validate(f) for f in self._read()["followups"].values()]
        return sorted(items, key=lambda f: f.due_at)

    def get_followup(self, followup_id: str) -> FollowUp:
        with self.lock:
            raw = self._read()["followups"].get(followup_id)
        if raw is None:
            raise AutomationError("Follow-up not found.", 404)
        return FollowUp.model_validate(raw)

    def add_followup(self, f: FollowUp) -> FollowUp:
        with self.lock:
            data = self._read()
            if any(x["draft_id"] == f.draft_id and x["status"] == "scheduled" for x in data["followups"].values()):
                raise AutomationError("A follow-up is already scheduled for this email.", 409)
            data["followups"][f.id] = f.model_dump(mode="json")
            self._write(data)
            return f

    def save_followup(self, f: FollowUp) -> FollowUp:
        with self.lock:
            data = self._read()
            f.updated_at = now_iso()
            data["followups"][f.id] = f.model_dump(mode="json")
            self._write(data)
            return f

    @staticmethod
    def new_id() -> str:
        return uuid.uuid4().hex[:10]
