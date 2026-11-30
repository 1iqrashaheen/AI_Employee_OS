import json
import unittest
from unittest.mock import Mock, patch

from main import AssistantSession
from providers.api_provider import TaskManager, TaskManagerError
from tools.reporting_tools import summarize_invoices


def record(record_id, amount, status="paid", currency="USD"):
    return {"id": record_id, "type": "invoice", "amount": amount, "status": status, "currency": currency}


class ReportingTests(unittest.TestCase):
    def test_status_rules_and_currency_totals(self):
        summary = summarize_invoices([
            record("1", "10.12"), record("2", "5.90", "approved"),
            record("3", "3.03", "completed"), record("4", "9999", "draft"),
            record("5", "9999", "cancelled"), record("6", "1000", "pending", "PKR"),
        ])
        self.assertIn("USD | 3 invoices | Invoiced 19.05 | Paid 13.15 | Unpaid 5.90", summary)
        self.assertIn("PKR | 1 invoice | Invoiced 1,000.00 | Paid 0.00 | Unpaid 1,000.00", summary)
        self.assertIn("No reportable invoices", summarize_invoices([]))

    def test_report_reads_every_page_with_workspace_token(self):
        with patch("providers.api_provider.HTTPSConnection") as connection:
            response = connection.return_value.getresponse.return_value
            response.status = 200
            pages = [{"success": True, "data": [record(str(i), "10")],
                      "meta": {"total": 2, "total_pages": 2}} for i in range(2)]
            response.read.side_effect = [json.dumps(page).encode() for page in pages]
            manager = TaskManager("https://example.org/api/v1", "sample-workspace-token")
            self.assertEqual(len(manager.invoice_records()), 2)
            requests = connection.return_value.request.call_args_list
            self.assertEqual(len(requests), 2)
            for index, request in enumerate(requests, 1):
                method, path, body, headers = request.args
                self.assertEqual(method, "GET")
                self.assertIn(f"/api/v1/records?type=invoice&page={index}&limit=100", path)
                self.assertIsNone(body)
                self.assertEqual(headers["Authorization"], "Bearer sample-workspace-token")

    def test_reports_do_not_use_partial_results_or_send_totals_to_gemini(self):
        session = AssistantSession()
        manager = Mock()
        manager.invoice_records.side_effect = TaskManagerError("The shared backend returned incomplete records.")
        self.assertIn("unavailable", session.respond("sales report", None, manager, signed_in=True))
        manager.invoice_records.side_effect = None
        manager.invoice_records.return_value = [record("1", "677.23")]
        self.assertIn("677.23", session.respond("sales report", None, manager, signed_in=True))
        self.assertNotIn("677.23", str(session.model_history))
        manager.reset_mock()
        self.assertIn("Sign in", session.respond("sales report", None, manager))
        manager.invoice_records.assert_not_called()
