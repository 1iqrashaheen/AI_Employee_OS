import json
import unittest
from unittest.mock import Mock, patch

from main import show_task_overview
from providers.api_provider import TaskManager, TaskManagerError


TASK_ID = "7b813632-744a-4fbc-8743-19438afd0c00"


class TaskOverviewTests(unittest.TestCase):
    def test_reminders_use_read_only_api_and_display_the_returned_task(self):
        with patch("providers.api_provider.HTTPConnection") as connect:
            reply = connect.return_value.getresponse.return_value
            reply.status = 200
            reply.read.return_value = json.dumps({
                "success": True, "data": [{
                    "reminder_type": "overdue",
                    "task": {"id": TASK_ID, "title": "Send proposal", "status": "todo"},
                }],
            }).encode()
            manager = TaskManager("http://127.0.0.1:8001/api/v1")
            self.assertIn("Overdue: Send proposal", show_task_overview("task reminders", manager))
            method, path, body, _ = connect.return_value.request.call_args.args
            self.assertEqual((method, path, body), ("GET", "/api/v1/tasks/reminders", None))
            reply.read.return_value = b'{"success":true,"data":[{"reminder_type":"other"}]}'
            with self.assertRaises(TaskManagerError):
                manager.task_reminders()

    def test_progress_shows_counts_and_checks_for_missing_service(self):
        service = Mock()
        service.task_progress.return_value = {
            "completed_percent": 50, "total": 2, "overdue": 1, "due_soon": 0,
            "by_status": {"todo": 1, "in_progress": 0, "done": 1, "cancelled": 0},
        }
        self.assertIn("50% complete", show_task_overview("task progress", service))
        self.assertIn("Done: 1", show_task_overview("task progress", service))
        self.assertIn("TASK_REMINDERS_API_URL", show_task_overview("task progress", None))
