import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch

import main
from providers.api_provider import TaskManager, TaskManagerError
from tools.task_tools import TaskSummary


TASK_ID = "7b813632-744a-4fbc-8743-19438afd0c00"


class TaskStatusTests(unittest.TestCase):
    def run_commands(self, inputs, status="todo"):
        client = MagicMock()
        client.__enter__.return_value = client
        task = TaskSummary(TASK_ID, "Send proposal", status)
        done = TaskSummary(TASK_ID, "Send proposal", "done")
        output = io.StringIO()
        with (
            patch.dict("os.environ", {"TASK_MANAGER_API_URL": "https://example.org/api/v1",
                                      "TASK_MANAGER_TOKEN": "sample-token"}),
            patch("main.create_gemini_client", return_value=client),
            patch("main.TaskManager") as factory,
            patch("builtins.input", side_effect=[*inputs, "exit"]),
            redirect_stdout(output),
        ):
            manager = factory.return_value
            manager.list_tasks.return_value = [task]
            manager.get_task.return_value = task
            manager.complete_task.return_value = done
            main.main()
            client.models.generate_content.assert_not_called()
        return output.getvalue(), manager

    def test_list_preview_and_approve_once(self):
        output, manager = self.run_commands(["list tasks", f"complete task {TASK_ID}", "approve", "approve"])
        manager.list_tasks.assert_called_once()
        manager.get_task.assert_called_once_with(TASK_ID)
        manager.complete_task.assert_called_once_with(TASK_ID)
        self.assertIn(f"Send proposal [todo] (ID: {TASK_ID})", output)
        self.assertLess(output.index("Mark this task complete?"), output.index("Task completed:"))

    def test_cancel_or_already_done_does_not_write(self):
        for status, inputs in (
            ("todo", [f"complete task {TASK_ID}", "cancel", "approve"]),
            ("done", [f"complete task {TASK_ID}", "approve"]),
        ):
            with self.subTest(status=status):
                _, manager = self.run_commands(inputs, status)
                manager.complete_task.assert_not_called()

    def test_completion_checks_response_and_uses_authorized_patch(self):
        with patch("providers.api_provider.HTTPSConnection") as factory:
            response = factory.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps(
                {"success": True, "data": {"id": TASK_ID, "title": "Send proposal", "status": "done"}}
            ).encode()
            manager = TaskManager("https://example.org/api/v1", "sample-token")
            self.assertEqual(manager.complete_task(TASK_ID).status, "done")
            method, path, body, headers = factory.return_value.request.call_args.args
            self.assertEqual((method, path, json.loads(body)), ("PATCH", f"/api/v1/tasks/{TASK_ID}", {"status": "done"}))
            self.assertEqual(headers["Authorization"], "Bearer sample-token")
            response.read.return_value = json.dumps(
                {"success": True, "data": {"id": TASK_ID, "title": "Send proposal", "status": "todo"}}
            ).encode()
            with self.assertRaisesRegex(TaskManagerError, "did not confirm completion"):
                manager.complete_task(TASK_ID)
