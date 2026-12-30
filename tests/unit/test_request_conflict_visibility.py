"""Duplicate-work errors retain the block without revealing a hidden request ID."""

import ast
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import nexgen_msp.utils

ROOT = Path(__file__).resolve().parents[2]


class Row(dict):
	__getattr__ = dict.get
	__setattr__ = dict.__setitem__


class NotFound(Exception):
	pass


class Conflict(Exception):
	pass


def production(path, namespace):
	tree = ast.parse((ROOT / path).read_text())
	tree.body = [node for node in tree.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
	exec(compile(tree, str(path), "exec"), namespace)
	return namespace


class RequestConflictVisibilityTests(unittest.TestCase):
	def setUp(self):
		self.roles = ["MSP Technician"]
		self.other = Row(
			name="PRIVATE-REQUEST",
			customer="A",
			status="Awaiting Customer Approval",
			request_type="Mixed",
			requester="other@example.test",
			refused_by_customer=0,
		)
		self.doc = Row(name="new-request", customer="A")
		self.frappe = types.SimpleNamespace(
			session=Row(user="reader@example.test"),
			get_roles=lambda: self.roles,
			bold=lambda value: value,
			throw=self.throw,
			db=Row(get_value=Mock(side_effect=self.get_value)),
		)
		self.access = types.ModuleType("nexgen_msp.utils.access")
		self.access.is_staff = lambda: bool(set(self.roles) & {"MSP Technician", "MSP System Admin"})
		self.requests = types.ModuleType("nexgen_msp.api.internal.services.request_service")
		self.requests.RequestService = production(
			"nexgen_msp/api/internal/services/request_service.py",
			{"frappe": self.frappe, "NotFoundError": NotFound},
		)["RequestService"]
		self.errors = types.ModuleType("nexgen_msp.utils.errors")
		self.errors.NotFoundError = NotFound
		modules = patch.dict(
			sys.modules,
			{
				"nexgen_msp.utils.access": self.access,
				"nexgen_msp.utils.errors": self.errors,
				"nexgen_msp.api.internal.services.request_service": self.requests,
			},
		)
		modules.start()
		self.addCleanup(modules.stop)
		package = patch.object(nexgen_msp.utils, "access", self.access, create=True)
		package.start()
		self.addCleanup(package.stop)
		targets = types.SimpleNamespace(
			line_person_sql=lambda alias: "person",
			line_device_sql=lambda alias: "device",
			person_of_line=lambda row: row.client_user,
			device_of_line=lambda row: row.managed_device,
		)
		self.intents = production(
			"nexgen_msp/utils/request_intents.py",
			{
				"frappe": self.frappe,
				"_": lambda value: value,
				"request_targets": targets,
			},
		)
		self.intents.update(
			is_device_operation=lambda row: row.operation_code.startswith("device."),
			pending_holder_request=Mock(return_value=self.other.name),
			in_flight_requests_for=Mock(return_value=[self.other.name]),
			in_flight_additions_for=Mock(return_value=[self.other.name]),
		)

	@staticmethod
	def throw(message):
		raise Conflict(message)

	def get_value(self, doctype, filters, fields, as_dict=False):
		self.assertEqual(doctype, "MSP Request")
		self.assertEqual(filters, {"name": self.other.name, "customer": self.doc.customer})
		return self.other if self.other.customer == filters["customer"] else None

	def lines(self):
		return (
			Row(idx=1, operation_code="device.transfer", managed_device="device"),
			Row(idx=2, operation_code="service.suspend", source_service_assignment="assignment"),
			Row(
				idx=3,
				operation_code="service.add",
				action="Add",
				target_scope="User",
				client_user="person",
				requested_service="service",
			),
		)

	def messages(self):
		messages = []
		for row in self.lines():
			with self.assertRaises(Conflict) as caught:
				self.intents["validate_no_open_conflict"](self.doc, row)
			messages.append(str(caught.exception))
		return messages

	def test_all_conflict_types_block_staff_without_disclosing_hidden_request(self):
		for roles in (["MSP Technician"], ["MSP Technician", "MSP Customer Manager"]):
			self.roles = roles
			for message in self.messages():
				with self.subTest(roles=roles, message=message):
					self.assertNotIn(self.other.name, message)
					self.assertIn("another request", message)

	def test_visible_request_references_are_preserved_for_staff_customers_and_admins(self):
		for roles, status, request_type in (
			(["MSP Technician"], "Submitted", "Mixed"),
			(["MSP Customer Manager"], "Awaiting Customer Approval", "Mixed"),
			(["MSP System Admin"], "Submitted", "Billing Dispute"),
		):
			self.roles = roles
			self.other.update(status=status, request_type=request_type)
			for message in self.messages():
				with self.subTest(roles=roles, message=message):
					self.assertIn(f"request {self.other.name}", message)

	def test_foreign_conflict_reference_is_redacted_even_for_a_customer_reader(self):
		self.roles = ["MSP Customer Manager"]
		self.other.customer = "B"
		for message in self.messages():
			self.assertNotIn(self.other.name, message)

	def test_no_conflict_keeps_existing_creation_path_and_avoids_visibility_lookup(self):
		self.intents["pending_holder_request"].return_value = None
		self.intents["in_flight_requests_for"].return_value = []
		self.intents["in_flight_additions_for"].return_value = []
		for row in self.lines():
			self.intents["validate_no_open_conflict"](self.doc, row)
		self.frappe.db.get_value.assert_not_called()


if __name__ == "__main__":
	unittest.main()
