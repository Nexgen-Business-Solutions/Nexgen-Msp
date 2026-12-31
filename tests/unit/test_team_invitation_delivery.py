"""Invitation callers preserve account creation and report the queue receipt honestly.

The production methods run with explicit User, mail and transaction boundary doubles.
The native companion exercises the same cases with real Frappe User documents.
"""

import ast
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]


class UncertainReceipt:
	def __init__(self):
		self.error = "Review notification history and the email queue before deciding whether to resend."

	def __bool__(self):
		return False


class TeamInvitationDeliveryTests(unittest.TestCase):
	def setUp(self):
		self.email = "colleague@example.test"
		self.exists = True
		self.committed = False
		self.user = types.SimpleNamespace(
			name=self.email,
			full_name="Colleague",
			_reset_password=Mock(return_value="https://portal.example.test/reset?key=fixture"),
			append=Mock(),
		)
		self.user.insert = Mock(return_value=self.user)
		self.user.save = Mock(return_value=self.user)
		self.permissions = types.SimpleNamespace(
			INTERNAL_ROLES=("MSP System Admin", "MSP Technician"),
			CUSTOMER_ROLES=("MSP Customer Manager", "MSP Customer Operator"),
			ROLE_LABELS={"MSP Technician": "Technician", "MSP Customer Operator": "Customer Operator"},
			guard_single_family=Mock(),
		)
		self.frappe = types.SimpleNamespace(
			db=types.SimpleNamespace(
				exists=lambda doctype, name: self.exists,
				commit=Mock(side_effect=self.commit),
				rollback=Mock(),
			),
			get_doc=Mock(return_value=self.user),
			get_roles=Mock(return_value=["MSP Technician"]),
			utils=types.SimpleNamespace(cint=lambda value: int(value or 0)),
			log_error=Mock(),
			get_traceback=lambda: "injected invitation boundary failure",
		)
		self.notifications = types.ModuleType("nexgen_msp.utils.notifications")
		self.notifications.send = Mock(return_value=types.SimpleNamespace(name="QUEUE-1"))
		self.notifications.delivery_state = lambda receipt: (
			"Unknown" if isinstance(receipt, UncertainReceipt) else "Queued" if receipt else "Failed"
		)
		self.notifications.on_portal_host = lambda link: link
		modules = patch.dict(sys.modules, {"nexgen_msp.utils.notifications": self.notifications})
		modules.start()
		self.addCleanup(modules.stop)
		# Patch the package attribute too: a previous test may have imported the real module.
		import nexgen_msp.utils

		module_attribute = patch.object(nexgen_msp.utils, "notifications", self.notifications, create=True)
		module_attribute.start()
		self.addCleanup(module_attribute.stop)
		source = ROOT / "nexgen_msp/api/internal/services/team_service.py"
		tree = ast.parse(source.read_text())
		service = next(node for node in tree.body if isinstance(node, ast.ClassDef))
		service.body = [
			node
			for node in service.body
			if isinstance(node, ast.FunctionDef) and node.name in {"create_account", "send_invitation"}
		]
		top_level = [node for node in tree.body if isinstance(node, ast.Assign | ast.FunctionDef)]
		namespace = {
			"frappe": self.frappe,
			"permissions": self.permissions,
			"access": types.SimpleNamespace(customer_memberships=lambda email: ["Company One"]),
			"NotFoundError": ValueError,
			"ValidationError": ValueError,
		}
		exec(compile(ast.Module(body=[*top_level, service], type_ignores=[]), str(source), "exec"), namespace)
		self.service = namespace["TeamService"]
		self.service._guard = Mock()
		self.service._after_account_change = Mock()
		self.account = {"name": self.email, "role": "MSP Technician", "can_invite": True, "customers": []}
		self.service.get_member = Mock(side_effect=lambda email: dict(self.account))

	def commit(self):
		self.committed = True

	def create(self, send_email=1):
		self.exists = False

		# The new User is visible to the invitation path after insertion.
		def insert(**kwargs):
			self.exists = True
			return self.user

		self.user.insert.side_effect = insert
		return self.service.create_account(
			email=self.email,
			first_name="Colleague",
			kind="internal",
			role="MSP Technician",
			send_email=send_email,
		)

	def test_accepted_queue_is_reported_as_queued_and_keeps_sent_to(self):
		result = self.service.send_invitation(self.email)
		self.assertEqual(result["sent_to"], self.email)
		self.assertEqual(result["state"], "Queued")
		self.assertIsNone(result.get("error"))
		self.assertTrue(self.committed)
		self.notifications.send.assert_called_once_with(
			"MSP Team Invitation",
			[self.email],
			{"full_name": "Colleague", "role": "Technician", "link": self.user._reset_password.return_value},
			reference_doctype="User",
			reference_name=self.email,
		)

	def test_confirmed_failure_is_not_reported_as_sent_or_queued(self):
		self.notifications.send.return_value = False
		result = self.service.send_invitation(self.email)
		self.assertEqual(result["sent_to"], self.email)
		self.assertEqual(result["state"], "Failed")
		self.assertIn("not queued", result["error"])
		self.notifications.send.assert_called_once()

	def test_falsey_unknown_receipt_is_not_misclassified_as_failed(self):
		self.notifications.send.return_value = UncertainReceipt()
		result = self.service.send_invitation(self.email)
		self.assertEqual(result["state"], "Unknown")
		self.assertIn("before deciding whether to resend", result["error"])
		self.notifications.send.assert_called_once()

	def test_dispatch_exception_is_unknown_and_does_not_automatically_retry(self):
		self.notifications.send.side_effect = RuntimeError("connection interrupted")
		result = self.service.send_invitation(self.email)
		self.assertEqual(result["state"], "Unknown")
		self.assertNotIn("connection interrupted", result["error"])
		self.assertIn("Review notification history", result["error"])
		self.notifications.send.assert_called_once()

	def test_exception_committing_an_accepted_queue_is_unknown(self):
		self.frappe.db.commit.side_effect = RuntimeError("commit response interrupted")
		result = self.service.send_invitation(self.email)
		self.assertEqual(result["state"], "Unknown")
		self.notifications.send.assert_called_once()

	def test_preparing_the_password_link_can_fail_without_claiming_delivery(self):
		self.user._reset_password.side_effect = RuntimeError("password reset failed")
		result = self.service.send_invitation(self.email)
		self.assertEqual(result["state"], "Unknown")
		self.notifications.send.assert_not_called()

	def test_creation_preserves_the_committed_account_and_all_success_fields_for_each_receipt(self):
		for receipt, state in [(False, "Failed"), (UncertainReceipt(), "Unknown"), ("QUEUE-1", "Queued")]:
			with self.subTest(state=state):
				self.notifications.send.return_value = receipt
				result = self.create()
				self.assertEqual({key: result[key] for key in self.account}, self.account)
				self.assertEqual(result["invitation"]["state"], state)
				self.assertTrue(self.committed)
				self.frappe.db.rollback.assert_not_called()

	def test_creation_without_an_invitation_explicitly_reports_no_attempt(self):
		result = self.create(send_email=0)
		self.assertIn("invitation", result)
		self.assertIsNone(result["invitation"])
		self.notifications.send.assert_not_called()
		self.assertTrue(self.committed)

	def test_unexpected_invitation_failure_does_not_erase_the_created_account_result(self):
		self.service.send_invitation = Mock(side_effect=RuntimeError("unexpected invitation failure"))
		result = self.create()
		self.assertEqual(result["name"], self.email)
		self.assertEqual(result["invitation"]["state"], "Unknown")
		self.assertTrue(self.committed)
		self.frappe.db.rollback.assert_not_called()

	def test_invitation_still_refuses_an_account_without_an_msp_role(self):
		self.frappe.get_roles.return_value = []
		with self.assertRaises(ValueError):
			self.service.send_invitation(self.email)
		self.notifications.send.assert_not_called()
		self.user._reset_password.assert_not_called()


if __name__ == "__main__":
	unittest.main()
