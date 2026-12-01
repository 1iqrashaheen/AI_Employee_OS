import json
import re
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from urllib.parse import urlencode, urlsplit
from uuid import UUID

from tools.crm_tools import CustomerMatch, TimelineEntry
from tools.task_tools import TaskSummary


class TaskManagerError(Exception):
    def __init__(self, message: str, *, status: int = 502, code: str = ""):
        super().__init__(message)
        self.status = status
        self.code = code


def _task_summary(data: object, unavailable: str) -> TaskSummary:
    if isinstance(data, dict):
        try:
            task_id = str(UUID(data["id"]))
            title = data["title"]
            status = data["status"]
            if isinstance(title, str) and status in ("todo", "in_progress", "done", "cancelled"):
                return TaskSummary(task_id, title, status)
        except (TypeError, KeyError, ValueError, AttributeError):
            pass
    raise TaskManagerError(unavailable)


def _rejection(status: int, result: dict) -> TaskManagerError:
    code = result.get("code", "")
    if not isinstance(code, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", code):
        code = ""
    reason = f"HTTP {status}, {code}" if code else f"HTTP {status}"
    detail = {
        "AUTH_REQUIRED": "No access token reached the backend. Restart and paste the Swagger access token.",
        "TOKEN_EXPIRED": "The access token expired. Sign in again and use the new access token.",
        "TOKEN_INVALID": "Use data.access_token from Swagger, without quotes or the Bearer prefix.",
        "TOKEN_REVOKED": "This session was revoked. Sign in again and use the new access token.",
        "ACCOUNT_DISABLED": "The signed-in account is disabled.",
        "COMPANY_DISABLED": "The signed-in workspace is disabled.",
        "VALIDATION_ERROR": "Review the task details and prepare a corrected draft.",
    }.get(code, "")
    if not detail and status == 401:
        detail = "Sign in again and paste a fresh access token."
    if not detail and status == 403:
        detail = "This account is not allowed to perform the request."
    message = f"Task Manager rejected the request ({reason})."
    return TaskManagerError(f"{message} {detail}" if detail else message, status=status, code=code)


class TaskManager:
    def __init__(self, base_url: str, token: str = ""):
        url = urlsplit(base_url)
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username is not None
            or url.query
            or url.fragment
        ):
            raise ValueError("Set TASK_MANAGER_API_URL to an HTTP(S) API base URL.")
        self._host = url.hostname
        self._port = url.port
        self._base_path = url.path.rstrip("/")
        self._connection_class = HTTPSConnection if url.scheme == "https" else HTTPConnection
        self._headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if token:
            self._headers["Authorization"] = f"Bearer {token}"

    def authorized_workspace(self) -> str:
        unavailable = "Task Manager did not confirm your sign-in. Check the API URL and try again."
        data = self._request("GET", "/auth/me", 200, unavailable)
        company = data.get("company") if isinstance(data, dict) else None
        if isinstance(company, dict):
            name = company.get("name")
            if isinstance(name, str) and name:
                return name
        raise TaskManagerError(unavailable)

    def signed_in_identity(self) -> tuple[str, str]:
        unavailable = "The shared backend did not return your user and workspace."
        data = self._request("GET", "/auth/me", 200, unavailable)
        try:
            company = str(UUID(data["company"]["id"]))
            user = str(UUID(data["user"]["id"]))
            if company == str(UUID(data["user"]["company_id"])):
                return company, user
        except (KeyError, TypeError, ValueError, AttributeError):
            pass
        raise TaskManagerError(unavailable)

    def ask_documents(self, question: str) -> str:
        unavailable = "Document Intelligence did not return a valid answer."
        try:
            data = self._request("POST", "/documents/ask", 200, unavailable, {"question": question})
        except TaskManagerError as error:
            if error.status == 404:
                raise TaskManagerError("The configured backend has no Document Intelligence endpoint.") from error
            raise TaskManagerError(f"Document Intelligence is unavailable (HTTP {error.status}).") from error
        if not isinstance(data, dict):
            raise TaskManagerError(unavailable)
        if data.get("found") is False:
            return "No answer was found in the available company documents."
        answer = data.get("answer")
        citations = data.get("citations")
        if data.get("found") is not True or not isinstance(answer, str) or not isinstance(citations, list):
            raise TaskManagerError(unavailable)

        sources = []
        for citation in citations[:10]:
            if not isinstance(citation, dict) or not isinstance(citation.get("document_title"), str):
                continue
            title = "".join(char for char in citation["document_title"] if char.isprintable()).strip()
            page = citation.get("page")
            if title:
                label = f"{title} (page {page})" if type(page) is int and page > 0 else title
                if label not in sources:
                    sources.append(label)
        answer = "".join(char for char in answer if char.isprintable() or char == "\n").strip()
        if not sources or not answer:
            raise TaskManagerError("Document Intelligence could not provide a cited answer.")
        return "\n".join((answer, "", "Sources", *(f"- {source}" for source in sources)))

    def invoice_records(self) -> list[dict]:
        unavailable = "The shared backend did not return a complete set of invoice records. Try again."
        records = []
        seen = set()
        page_count = None
        total = None
        for page in range(1, 31):
            query = urlencode({"type": "invoice", "page": page, "limit": 100, "sort": "created_at"})
            envelope = self._request("GET", f"/records?{query}", 200, unavailable, include_meta=True)
            rows, meta = envelope.get("data"), envelope.get("meta")
            if not isinstance(rows, list) or not isinstance(meta, dict):
                raise TaskManagerError(unavailable)
            pages, count = meta.get("total_pages"), meta.get("total")
            if type(pages) is not int or pages < 0 or type(count) is not int or count < 0:
                raise TaskManagerError(unavailable)
            if pages > 30:
                raise TaskManagerError("This workspace has too many invoices for the assistant's summary.")
            if page_count is None:
                page_count, total = pages, count
            elif (pages, count) != (page_count, total):
                raise TaskManagerError(unavailable)
            for row in rows:
                if not isinstance(row, dict) or not isinstance(row.get("id"), str) or row["id"] in seen:
                    raise TaskManagerError(unavailable)
                seen.add(row["id"])
                records.append(row)
            if page >= pages:
                if len(records) == total:
                    return records
                raise TaskManagerError(unavailable)
        raise TaskManagerError(unavailable)

    def create_task(self, payload: dict[str, str]) -> str:
        unknown = (
            "Task Manager did not confirm creation. "
            "Check the task list before submitting the draft again."
        )
        task = self._request("POST", "/tasks", 201, unknown, payload)
        task_id = task.get("id") if isinstance(task, dict) else None
        if isinstance(task_id, str) and task_id:
            return task_id
        raise TaskManagerError(unknown)

    def list_tasks(self) -> list[TaskSummary]:
        unavailable = "Task Manager did not return a valid task list. Try again."
        rows = self._request("GET", "/tasks?limit=11", 200, unavailable)
        if not isinstance(rows, list):
            raise TaskManagerError(unavailable)
        return [_task_summary(row, unavailable) for row in rows]

    def get_task(self, task_id: str) -> TaskSummary:
        unavailable = "Task Manager did not return valid task details. Check the task ID and try again."
        task_id = str(UUID(task_id))
        data = self._request("GET", f"/tasks/{task_id}", 200, unavailable)
        task = _task_summary(data, unavailable)
        if task.id != task_id:
            raise TaskManagerError(unavailable)
        return task

    def complete_task(self, task_id: str) -> TaskSummary:
        unknown = "Task Manager did not confirm completion. Check the task list before trying again."
        task_id = str(UUID(task_id))
        data = self._request("PATCH", f"/tasks/{task_id}", 200, unknown, {"status": "done"})
        task = _task_summary(data, unknown)
        if task.status != "done" or task.id != task_id:
            raise TaskManagerError(unknown)
        return task

    def task_reminders(self) -> list[str]:
        unavailable = "Task Manager did not return valid reminders. Check the reminders API URL."
        rows = self._request("GET", "/tasks/reminders", 200, unavailable)
        if not isinstance(rows, list):
            raise TaskManagerError(unavailable)
        labels = {"overdue": "Overdue", "due_soon": "Due soon", "reminder": "Reminder"}
        reminders = []
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("reminder_type"), str):
                raise TaskManagerError(unavailable)
            kind = row["reminder_type"]
            if kind not in labels:
                raise TaskManagerError(unavailable)
            task = _task_summary(row.get("task"), unavailable)
            reminders.append(f"{labels[kind]}: {task.label}")
        return reminders

    def task_progress(self) -> dict:
        unavailable = "Task Manager did not return valid progress. Check the reminders API URL."
        data = self._request("GET", "/tasks/progress", 200, unavailable)
        if not isinstance(data, dict) or not isinstance(data.get("by_status"), dict):
            raise TaskManagerError(unavailable)
        counts = [data.get(key) for key in ("total", "overdue", "due_soon")]
        counts.extend(data["by_status"].get(status) for status in ("todo", "in_progress", "done", "cancelled"))
        percent = data.get("completed_percent")
        if not all(type(count) is int and count >= 0 for count in counts):
            raise TaskManagerError(unavailable)
        if type(percent) not in (int, float) or not 0 <= percent <= 100:
            raise TaskManagerError(unavailable)
        return data

    def search_customers(self, search: str) -> list[CustomerMatch]:
        unavailable = "Customer lookup did not return valid results. Try again before approving a linked task."
        query = urlencode({"search": search, "limit": 11})
        rows = self._request("GET", f"/customers?{query}", 200, unavailable)
        if not isinstance(rows, list):
            raise TaskManagerError(unavailable)
        matches = []
        try:
            for row in rows:
                name = row["name"]
                organization = row.get("organization") or ""
                email = row.get("email") or ""
                if not all(isinstance(value, str) for value in (name, organization, email)):
                    raise ValueError("Invalid customer fields")
                matches.append(CustomerMatch(
                    id=str(UUID(row["id"])),
                    name=name,
                    organization=organization,
                    email=email,
                ))
        except (TypeError, KeyError, ValueError, AttributeError) as error:
            raise TaskManagerError(unavailable) from error
        return matches

    def customer_timeline(self, customer_id: str) -> list[TimelineEntry]:
        unavailable = "Customer timeline did not return valid entries. Try again."
        rows = self._request("GET", f"/customers/{UUID(customer_id)}/timeline?limit=11", 200, unavailable)
        if not isinstance(rows, list):
            raise TaskManagerError(unavailable)
        entries = []
        try:
            for row in rows:
                fields = (row["title"] or "Untitled", row["type"] or row["kind"], row["status"], row["at"])
                if not all(isinstance(value, str) for value in fields):
                    raise ValueError("Invalid timeline entry")
                entries.append(TimelineEntry(*fields))
        except (TypeError, KeyError, ValueError) as error:
            raise TaskManagerError(unavailable) from error
        return entries

    def _request(
        self, method: str, path: str, expected_status: int, unavailable: str,
        payload: dict[str, str] | None = None, *, include_meta: bool = False,
    ) -> dict | list:
        connection = self._connection_class(self._host, self._port, timeout=10)
        try:
            body = json.dumps(payload) if payload is not None else None
            connection.request(method, self._base_path + path, body, self._headers)
            response = connection.getresponse()
            if 400 <= response.status < 500 and response.status != 408:
                try:
                    error = json.loads(response.read())
                except (OSError, HTTPException, ValueError):
                    error = {}
                raise _rejection(response.status, error if isinstance(error, dict) else {})
            if response.status != expected_status:
                raise TaskManagerError(unavailable)
            result = json.loads(response.read())
        except (OSError, HTTPException, ValueError) as error:
            raise TaskManagerError(unavailable) from error
        finally:
            connection.close()

        if isinstance(result, dict) and result.get("success") is True:
            data = result.get("data")
            if isinstance(data, (dict, list)):
                return result if include_meta else data
        raise TaskManagerError(unavailable)
