import unittest
from unittest.mock import MagicMock, patch

try:
    from fastapi.testclient import TestClient
except (ModuleNotFoundError, RuntimeError) as error:
    raise unittest.SkipTest("Install requirements-web.txt to run the dashboard API tests.") from error

from assistant import AssistantReply
from providers.api_provider import TaskManagerError
from web_api import create_app


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.server = TestClient(create_app("https://example.org/api/v1", ["http://localhost:3000"]))
        self.user_a = {"Authorization": "Bearer token-a"}
        self.user_b = {"Authorization": "Bearer token-b"}
        self.manager_a = MagicMock()
        self.manager_b = MagicMock()
        self.manager_a.signed_in_identity.return_value = ("workspace-a", "user-a")
        self.manager_b.signed_in_identity.return_value = ("workspace-b", "user-b")
        self.manager_a.create_task.return_value = "task-a"
        self.managers = self.enterContext(patch("web_api.TaskManager"))
        self.managers.side_effect = lambda _, token: {
            "token-a": self.manager_a, "token-b": self.manager_b, "refreshed": self.manager_a,
        }[token]
        self.enterContext(patch("web_api.create_gemini_client", return_value=MagicMock()))

    def post(self, message, *, headers=None, **kwargs):
        return self.server.post(
            "/api/v1/assistant/chat", json={"message": message, **kwargs}, headers=headers or self.user_a,
        )

    def test_report_uses_the_signed_in_users_records(self):
        self.manager_a.invoice_records.return_value = [
            {"type": "invoice", "currency": "USD", "status": "paid", "amount": "101.12"}
        ]
        self.manager_b.invoice_records.return_value = [
            {"type": "invoice", "currency": "PKR", "status": "pending", "amount": "20.23"}
        ]
        a = self.post("sales report")
        b = self.post("sales report", headers=self.user_b)
        self.assertEqual(a.headers["cache-control"], "no-store")
        self.assertIn("USD", a.json()["data"]["reply"])
        self.assertNotIn("PKR", a.json()["data"]["reply"])
        self.assertIn("PKR", b.json()["data"]["reply"])
        args = self.managers.call_args.args
        self.assertEqual(args, ("https://example.org/api/v1", "token-b"))

    def test_task_approval_checks_owner_revision_and_replay(self):
        with patch("main.get_assistant_reply", return_value=AssistantReply(
            "Task draft: Follow up",
            [{"title": "Follow up", "due_date": "2026-12-28T17:00:00+05:00"}],
        )):
            first = self.post("Prepare a task").json()["data"]
        self.assertTrue(first["approval_pending"])
        args = {"session_id": first["session_id"], "revision": first["revision"]}
        self.assertEqual(self.post("approve", headers=self.user_b, **args).status_code, 404)
        self.manager_a.create_task.assert_not_called()
        accepted = self.post("approve", headers={"Authorization": "Bearer refreshed"}, **args)
        self.assertEqual(accepted.status_code, 200)
        self.assertIn("Task created:", accepted.json()["data"]["reply"])
        self.assertFalse(accepted.json()["data"]["approval_pending"])
        stale = self.post("approve", **args)
        self.assertEqual(stale.json()["code"], "STALE_REVISION")
        self.manager_a.create_task.assert_called_once()
        current = self.server.get(f"/api/v1/assistant/chat/{first['session_id']}", headers=self.user_a)
        self.assertEqual(current.json()["data"]["revision"], accepted.json()["data"]["revision"])

    def test_authentication_errors_match_dashboard_refresh_contract(self):
        missing = self.server.post("/api/v1/assistant/chat", json={"message": "sales report"})
        self.assertEqual((missing.status_code, missing.json()["code"]), (401, "AUTH_REQUIRED"))
        self.manager_a.signed_in_identity.side_effect = TaskManagerError(
            "Expired", status=401, code="TOKEN_EXPIRED"
        )
        expired = self.post("sales report")
        self.assertEqual((expired.status_code, expired.json()["code"]), (401, "TOKEN_EXPIRED"))
        self.manager_a.invoice_records.assert_not_called()

    def test_dashboard_can_send_authorization_header(self):
        response = self.server.options("/api/v1/assistant/chat", headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["access-control-allow-origin"], "http://localhost:3000")
