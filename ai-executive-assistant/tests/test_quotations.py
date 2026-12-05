import io
import json
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from google.genai import types

import main
from providers.quotation_provider import QuotationService, QuotationServiceError
from tools.crm_tools import CustomerMatch
from tools.quotation_tools import prepare_quotation


EXAMPLE = {
    "customer": "Alex", "currency": "USD",
    "items": [{"description": "Laptop", "quantity": 25, "unit_price": 800}],
    "discount_percent": 5,
}


class QuotationTests(unittest.TestCase):
    def run_session(self, instructions, *, authenticated=False):
        client = MagicMock()
        client.__enter__.return_value = client
        client.models.generate_content.return_value = SimpleNamespace(
            text=None, function_calls=[types.FunctionCall(name="prepare_quotation", args=EXAMPLE)]
        )
        output = io.StringIO()
        config = {
            "QUOTATION_API_URL": "http://127.0.0.1:8002",
            "QUOTATION_COMPANY_NAME": "Example Company",
            "TASK_MANAGER_API_URL": "https://example.org/api/v1" if authenticated else "",
            "TASK_MANAGER_TOKEN": "crm-token" if authenticated else "",
        }
        with (
            patch.dict("os.environ", config),
            patch("main.create_gemini_client", return_value=client),
            patch("main.TaskManager") as crm,
            patch("main.QuotationService") as quote,
            patch("builtins.input", side_effect=[*instructions, "exit"]),
            redirect_stdout(output),
        ):
            crm.return_value.search_customers.return_value = [
                CustomerMatch("one", "Alex", "North", "north@example.org"),
                CustomerMatch("two", "Alex", "South", "south@example.org"),
            ]
            quote.return_value.calculate.return_value = {
                "subtotal": Decimal("20000"), "discount_amount": Decimal("1000"),
                "tax_amount": Decimal(0), "total": Decimal("19000"),
            }
            quote.return_value.save_pdf.return_value = Path("/tmp/test-quote.pdf")
            main.main()
        return output.getvalue(), quote.return_value, crm.return_value

    def test_preview_then_approve_saves_pdf_once(self):
        output, service, _ = self.run_session(["Prepare quote", "approve", "approve"])
        service.calculate.assert_called_once()
        service.save_pdf.assert_called_once()
        pricing = service.calculate.call_args.args[0]
        payload = service.save_pdf.call_args.args[0]
        self.assertEqual(pricing["discount"], 0.05)
        self.assertEqual(pricing, {key: payload[key] for key in pricing})
        self.assertEqual(payload["customer"], {"name": "Alex"})
        self.assertLess(output.index("19,000.00 USD"), output.index("Quotation PDF saved"))

    def test_cancellation_leaves_no_approved_pdf_to_generate(self):
        _, service, _ = self.run_session(["Prepare quote", "cancel", "approve"])
        service.save_pdf.assert_not_called()

    def test_choose_crm_match_before_approval(self):
        output, service, crm = self.run_session(
            ["Prepare quote", "approve", "select customer 2", "approve"], authenticated=True
        )
        crm.search_customers.assert_called_once_with("Alex")
        self.assertIn("Choose a customer before approving this quotation.", output)
        service.save_pdf.assert_called_once()
        payload = service.save_pdf.call_args.args[0]
        self.assertEqual(payload["customer"], {"name": "Alex", "company": "South"})
        self.assertNotIn("south@example.org", json.dumps(payload))

    def test_invalid_quantity_and_missing_price_rejected(self):
        for values in ({"quantity": True, "unit_price": 800}, {"quantity": 25}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                prepare_quotation({**EXAMPLE, "items": [{"description": "Laptop", **values}]})

    def test_pdf_is_saved_only_when_response_has_expected_format(self):
        with TemporaryDirectory() as directory, patch("providers.quotation_provider.HTTPConnection") as connect:
            service = QuotationService("http://127.0.0.1:8002")
            reply = connect.return_value.getresponse.return_value
            reply.status = 200
            reply.getheader.return_value = "application/pdf"
            reply.read.return_value = b"invalid"
            with self.assertRaises(QuotationServiceError):
                service.save_pdf({}, Path(directory))
            self.assertEqual(list(Path(directory).iterdir()), [])
            reply.read.return_value = b"%PDF-1.4\n"
            self.assertEqual(service.save_pdf({}, Path(directory)).read_bytes(), b"%PDF-1.4\n")
            self.assertEqual(connect.return_value.request.call_args.args[1], "/api/quotations/pdf")
