import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from main import AssistantSession
from providers.api_provider import TaskManager, TaskManagerError


def model_call(name, **arguments):
    return SimpleNamespace(name=name, args=arguments)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.manager = Mock()
        self.manager.create_task.return_value = "new-task"
        self.session = AssistantSession()
        self.task_call = model_call(
            "prepare_task", title="Review proposal", due_date="2026-12-04T17:00:00+05:00",
        )
        self.client.models.generate_content.return_value = SimpleNamespace(function_calls=[
            self.task_call, model_call("draft_follow_up", recipient="Alex", topic="the proposal"),
        ])

    def turn(self, instruction):
        return self.session.respond(instruction, self.client, self.manager)

    def test_steps_keep_order_and_each_write_requires_approval(self):
        plan = self.turn("Create a task, then draft a follow-up")
        self.assertLess(plan.index("Review proposal"), plan.index("Hi Alex"))
        self.turn("approve")
        self.assertIn("create this task", self.turn("next"))
        self.assertIn("Resolve", self.turn("next"))
        self.manager.create_task.assert_not_called()
        self.assertIn("new-task", self.turn("approve"))
        self.assertIn("Hi Alex", self.turn("next"))
        self.assertIn("no more", self.turn("next"))
        self.manager.create_task.assert_called_once()
        self.client.models.generate_content.assert_called_once()

    def test_uncertain_write_cancels_remaining_steps(self):
        self.manager.create_task.side_effect = TaskManagerError("Creation not confirmed.")
        self.turn("Create a task, then draft a follow-up")
        self.turn("next")
        self.assertIn("remaining steps were cancelled", self.turn("approve"))
        self.assertIn("no more", self.turn("next"))
        self.manager.create_task.assert_called_once()

    def test_unavailable_action_blocks_other_calls_in_the_same_reply(self):
        self.client.models.generate_content.return_value.function_calls.append(
            model_call("report_unavailable_actions", actions="Booking a calendar event")
        )
        self.assertIn("Unavailable actions", self.turn("Create a task and book a meeting"))
        self.assertFalse(self.session.remaining_steps)
        self.assertFalse(self.session.approval_pending)
        self.manager.create_task.assert_not_called()


class KnowledgeTests(unittest.TestCase):
    def test_signed_in_questions_use_workspace_and_keep_document_text_out_of_model_history(self):
        workspace = Mock()
        workspace.ask_documents.return_value = "Leave policy: 25 days."
        standalone = Mock()
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(function_calls=[
            model_call("ask_company_knowledge", question="How much annual leave do we have?")
        ])
        session = AssistantSession()
        reply = session.respond(
            "What's our annual leave policy?", client, workspace, signed_in=True, knowledge_service=standalone,
        )
        self.assertIn("25 days", reply)
        self.assertNotIn(reply, [message for _, message in session.model_history])
        standalone.ask_documents.assert_not_called()
        workspace.ask_documents.assert_called_once_with("How much annual leave do we have?")

    def test_citations_are_required_for_positive_answers(self):
        service = TaskManager("http://127.0.0.1:8002/api/v1")
        result = {"found": True, "answer": "The office is in Lahore.", "citations": []}
        with patch.object(service, "_request", return_value=result) as request:
            with self.assertRaisesRegex(TaskManagerError, "cited answer"):
                service.ask_documents("Where is the office?")
            result["citations"] = [{"document_title": "Quarterly report", "page": 3}]
            self.assertIn("Quarterly report (page 3)", service.ask_documents("Where is the office?"))
            self.assertEqual(request.call_args.args[1], "/documents/ask")
