"""Execute the production readiness method with recorded database boundaries."""

import ast
from pathlib import Path
import types
import unittest
from unittest.mock import Mock


class ContractReadinessTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[2] / "nexgen_msp/api/internal/services/contract_service.py"
        tree = ast.parse(source.read_text())
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "ContractService")
        cls.body = [node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == "_readiness"]
        self.frappe = types.SimpleNamespace(db=types.SimpleNamespace(get_value=Mock(return_value=0)))
        namespace = {"frappe": self.frappe, "LIVE_CONTRACT_STATUSES": ("Active", "Suspended")}
        exec(compile(ast.Module(body=[cls], type_ignores=[]), str(source), "exec"), namespace)
        self.service = namespace["ContractService"]
        self.service._live_contracts = Mock(return_value=[])

    def test_exempt_customer_has_no_contract_or_rate_blockers(self):
        self.frappe.db.get_value.return_value = 1
        result = self.service._readiness("EXEMPT", None, [
            {"billable_assignments": 2, "is_eligible": False, "negotiated_rate": 0, "service_name": "Example"}
        ])
        self.assertTrue(result["billing_exempt"])
        self.assertFalse(result["ready"])
        self.assertEqual(result["blockers"], [])
        self.assertIsNone(result["coverage"])
        self.assertEqual(result["billable_assignments"], 0)

    def test_nonexempt_customer_still_requires_contract_and_pricing(self):
        result = self.service._readiness("PAYING", None, [
            {"billable_assignments": 2, "is_eligible": False, "negotiated_rate": 0, "service_name": "Example"}
        ])
        self.assertFalse(result["billing_exempt"])
        self.assertFalse(result["ready"])
        self.assertTrue(any("No contract" in message for message in result["blockers"]))
        self.assertEqual(result["billable_assignments"], 2)


if __name__ == "__main__":
    unittest.main()
