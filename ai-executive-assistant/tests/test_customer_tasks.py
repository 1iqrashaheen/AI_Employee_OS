import io
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from google.genai import types

import main
from providers.api_provider import TaskManager, TaskManagerError
from tools.crm_tools import CustomerMatch, TimelineEntry


DUE = "2026-12-28T17:00:00+05:00"
CONTACT_A = CustomerMatch("7b813632-744a-4fbc-8743-19438afd0c00", "Alex", "North", "internal@example.org")
CONTACT_B = CustomerMatch("7b813632-744a-4fbc-8743-19438afd0c01", "Alex", "South")


def model_call(name, **args):
    return SimpleNamespace(text=None, function_calls=[types.FunctionCall(name=name, args=args)])


class CustomerTaskTests(unittest.TestCase):
    def run_session(self, inputs, matches, responses=None):
        client = MagicMock()
        client.__enter__.return_value = client
        client.models.generate_content.side_effect = responses or [
            model_call("prepare_customer_task", title="Follow up", due_date=DUE, customer_search="Alex")
        ]
        output = io.StringIO()
        with (
            patch.dict("os.environ", {"TASK_MANAGER_API_URL": "https://example.org/api/v1",
                                      "TASK_MANAGER_TOKEN": "sample-token"}),
            patch("main.create_gemini_client", return_value=client),
            patch("main.TaskManager") as manager,
            patch("builtins.input", side_effect=[*inputs, "exit"]),
            redirect_stdout(output),
        ):
            manager.return_value.search_customers.return_value = matches
            manager.return_value.create_task.return_value = "task-123"
            manager.return_value.customer_timeline.return_value = [
                TimelineEntry("Private meeting note", "note", "completed", "2026-11-27T14:00:00Z")
            ]
            main.main()
        return output.getvalue(), manager.return_value, client

    def test_single_match_is_shown_before_approval(self):
        output, manager, _ = self.run_session(["Prepare a linked task", "approve"], [CONTACT_A])
        manager.search_customers.assert_called_once_with("Alex")
        manager.create_task.assert_called_once_with(
            {"title":"Follow up", "due_date":DUE, "customer_id":CONTACT_A.id, "source":"ai_agent"}
        )
        self.assertLess(output.index("Customer: Alex | North"), output.index("Task created:"))

    def test_multiple_matches_require_a_selection_and_separate_approval(self):
        output, manager, _ = self.run_session(
            ["Prepare a linked task", "approve", "select customer 3", "select customer 2", "approve", "approve"],
            [CONTACT_A, CONTACT_B],
        )
        self.assertIn("Choose a customer before approving this task.", output)
        self.assertIn("followed by one of the listed numbers", output)
        self.assertIn("Selected customer: Alex | South", output)
        manager.create_task.assert_called_once_with(
            {"title":"Follow up", "due_date":DUE, "customer_id":CONTACT_B.id, "source":"ai_agent"}
        )

    def test_no_match_or_cancellation_prevents_creation(self):
        for matches in ([], [CONTACT_A, CONTACT_B]):
            with self.subTest(matches=matches):
                _, manager, _ = self.run_session(
                    ["Prepare a linked task", "cancel", "select customer 1", "approve"], matches
                )
                manager.create_task.assert_not_called()

    def test_lookup_shows_results_without_sending_contact_details_to_gemini(self):
        output, manager, client = self.run_session(
            ["Find Alex", "Thanks", "history"],
            [CONTACT_A],
            [model_call("find_customer", search="Alex"), SimpleNamespace(text="You're welcome.", function_calls=[])],
        )
        manager.create_task.assert_not_called()
        self.assertIn(CONTACT_A.email, output)
        contents = client.models.generate_content.call_args.kwargs["contents"]
        text = "\n".join(part.text for message in contents for part in message.parts)
        self.assertNotIn(CONTACT_A.email, text)
        self.assertNotIn(CONTACT_A.id, text)

    def test_timeline_uses_the_selected_customer_and_keeps_the_entries_out_of_model_history(self):
        output, manager, client = self.run_session(
            ["Show Alex's timeline", "approve", "select customer 2", "Thanks"],
            [CONTACT_A, CONTACT_B],
            [
                model_call("show_customer_history", search="Alex"),
                SimpleNamespace(text="You're welcome.", function_calls=[]),
            ],
        )
        self.assertIn("Choose a customer to view the timeline.", output)
        self.assertIn("Private meeting note", output)
        manager.customer_timeline.assert_called_once_with(CONTACT_B.id)
        manager.create_task.assert_not_called()
        contents = client.models.generate_content.call_args.kwargs["contents"]
        text = "\n".join(part.text for message in contents for part in message.parts)
        self.assertNotIn("Private meeting note", text)

    def test_provider_reads_authenticated_customer_timeline(self):
        with patch("providers.api_provider.HTTPSConnection") as connection:
            response = connection.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = (
                b'{"success":true,"data":[{"title":"Follow up","type":null,"kind":"task",'
                b'"status":"todo","at":"2026-11-27T14:00:00Z"}]}'
            )
            manager = TaskManager("https://example.org/api/v1", "sample-token")
            self.assertEqual(
                manager.customer_timeline(CONTACT_A.id),
                [TimelineEntry("Follow up", "task", "todo", "2026-11-27T14:00:00Z")],
            )
            method, path, _, headers = connection.return_value.request.call_args.args
            self.assertEqual((method, path), ("GET", f"/api/v1/customers/{CONTACT_A.id}/timeline?limit=11"))
            self.assertEqual(headers["Authorization"], "Bearer sample-token")

    def test_provider_queries_paginated_customer_api_with_workspace_token(self):
        with patch("providers.api_provider.HTTPSConnection") as connection:
            response = connection.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = (
                b'{"success":true,"data":[{"id":"7b813632-744a-4fbc-8743-19438afd0c00",'
                b'"name":"Alex","organization":"North","email":"internal@example.org"}],"meta":{"total":1}}'
            )
            manager = TaskManager("https://example.org/api/v1", "sample-token")
            self.assertEqual(manager.search_customers("Alex & Co"), [CONTACT_A])
            method, path, _, headers = connection.return_value.request.call_args.args
            self.assertEqual((method, path), ("GET", "/api/v1/customers?search=Alex+%26+Co&limit=11"))
            self.assertEqual(headers["Authorization"], "Bearer sample-token")
            response.read.return_value = b'{"success":true,"data":[{"id":"invalid","name":"Alex"}]}'
            with self.assertRaises(TaskManagerError):
                manager.search_customers("Alex")
