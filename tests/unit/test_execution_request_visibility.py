"""Execution reads and writes inherit the visibility of their parent request.

The production methods run with explicit framework read/lock doubles. Native
endpoint tests exercise the same boundaries with real requested entities.
"""

import ast
import sys
import types
import unittest
from pathlib import Path
from typing import ClassVar
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]


class Row(dict):
	__getattr__ = dict.get
	__setattr__ = dict.__setitem__


class NotFound(Exception):
	pass


class Refused(Exception):
	pass


def production(path, namespace):
	tree = ast.parse((ROOT / path).read_text())
	tree.body = [node for node in tree.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
	exec(compile(tree, str(path), "exec"), namespace)
	return namespace


class ExecutionRequestVisibilityTests(unittest.TestCase):
	def setUp(self):
		self.roles = ["MSP Technician"]
		self.parent = Row(
			name="PRIVATE-REQUEST",
			customer="another-company",
			requester="customer@example.test",
			request_type="Add",
			status="Submitted",
			refused_by_customer=0,
			lines=[],
		)
		self.locked_parent = None
		self.order = Row(
			name="WORK-1",
			request=self.parent.name,
			work_type="Service Action",
			status="Open",
		)
		self.frappe = types.ModuleType("frappe")
		self.frappe.session = Row(user="tech@example.test")
		self.frappe.get_roles = lambda: self.roles
		self.frappe.db = Row(
			exists=Mock(return_value=True),
			get_value=Mock(side_effect=self.get_value),
			sql=Mock(return_value=[]),
			commit=Mock(),
		)
		self.frappe.get_doc = Mock(side_effect=self.get_doc)
		self.frappe.get_all = Mock(return_value=[])
		self.requests = production(
			"nexgen_msp/api/internal/services/request_service.py",
			{
				"frappe": self.frappe,
				"access": Row(
					is_staff=lambda: bool(set(self.roles) & {"MSP Technician", "MSP System Admin"})
				),
				"NotFoundError": NotFound,
				"ValidationError": Refused,
			},
		)["RequestService"]
		namespace = {
			"frappe": self.frappe,
			"RequestService": self.requests,
			"NotFoundError": NotFound,
			"ValidationError": Refused,
			"ClassVar": ClassVar,
		}
		self.scope = production(
			"nexgen_msp/api/internal/services/request_execution_service.py", dict(namespace)
		)
		self.execution = self.scope["RequestExecutionService"]
		self.scope["_Reading"] = Mock(return_value=Row())
		for name in (
			"_orders",
			"_people",
			"_recap",
			"_stages",
			"_action_groups",
			"_preparation",
			"_requirement_summary",
			"_outcome",
			"_summary",
			"_activity",
		):
			setattr(self.execution, name, Mock(return_value=[]))
		self.execution._context = Mock(return_value={"private": "requested context"})
		self.execution._settle_targets = Mock()
		self.presentation = types.ModuleType("nexgen_msp.api.internal.services.requested_entity_presentation")
		self.presentation.RequestedEntityPresentation = Row(
			for_request=Mock(return_value={"snapshot": "private requested entities"}),
			of=Mock(return_value={"snapshot": "private requested entity"}),
			requested_work=Mock(return_value=[{"detail": "private requested work"}]),
		)
		self.locks = types.ModuleType("nexgen_msp.utils.request_locks")
		self.locks.__dict__.update(
			production(
				"nexgen_msp/utils/request_locks.py", {"frappe": self.frappe, "NotFoundError": NotFound}
			)
		)
		modules = patch.dict(
			sys.modules,
			{
				"nexgen_msp.api.internal.services.requested_entity_presentation": self.presentation,
				"nexgen_msp.utils.request_locks": self.locks,
			},
		)
		modules.start()
		self.addCleanup(modules.stop)
		self.requested_services = [
			production(f"nexgen_msp/api/internal/services/{filename}.py", dict(namespace))[classname]
			for filename, classname in (
				("requested_client_user_service", "RequestedClientUserService"),
				("requested_device_service", "RequestedDeviceService"),
			)
		]

	def get_value(self, doctype, name, fields, as_dict=False, for_update=False):
		if doctype == "MSP Request":
			parent = self.locked_parent if for_update and self.locked_parent is not None else self.parent
			if as_dict:
				return Row({field: parent.get(field) for field in fields})
			return parent.get(fields)
		if fields == "request":
			return self.parent.name
		return name

	def get_doc(self, doctype, name, **kwargs):
		if doctype == "MSP Request":
			return self.parent
		if doctype == "MSP Work Order":
			return self.order
		return Row(name=name, request=self.parent.name)

	def private_states(self):
		return (
			{"status": "Draft"},
			{"status": "Awaiting Customer Approval"},
			{"status": "Rejected", "refused_by_customer": 1},
			{"status": "Submitted", "request_type": "Billing Dispute"},
		)

	def set_parent(self, **fields):
		self.parent.update(status="Submitted", request_type="Add", refused_by_customer=0)
		self.parent.update(fields)

	def test_private_execution_plan_is_denied_before_reading_context_or_entities(self):
		for fields in self.private_states():
			with self.subTest(fields=fields):
				self.set_parent(**fields)
				with self.assertRaises(NotFound):
					self.execution.get_execution_plan(self.parent.name)
		self.execution._orders.assert_not_called()
		self.execution._context.assert_not_called()
		self.presentation.RequestedEntityPresentation.for_request.assert_not_called()

	def test_both_requested_entity_reads_require_the_parent_to_be_visible(self):
		for fields in self.private_states():
			for kind in ("client_user", "device"):
				with self.subTest(fields=fields, kind=kind):
					self.set_parent(**fields)
					with self.assertRaises(NotFound):
						self.execution.get_requested(kind, "REQUESTED-1")
		self.presentation.RequestedEntityPresentation.of.assert_not_called()
		self.presentation.RequestedEntityPresentation.requested_work.assert_not_called()

	def test_staff_and_mixed_staff_keep_visible_work_from_other_companies(self):
		for roles in (["MSP Technician"], ["MSP Technician", "MSP Customer Manager"]):
			for status in ("Submitted", "Completed", "Draft"):
				with self.subTest(roles=roles, status=status):
					self.roles = roles
					self.set_parent(status=status, requester=self.frappe.session.user)
					plan = self.execution.get_execution_plan(self.parent.name)
					self.assertEqual(plan["customer"], "another-company")
					self.assertEqual(plan["context"], {"private": "requested context"})
					for kind in ("client_user", "device"):
						self.assertIn("snapshot", self.execution.get_requested(kind, "REQUESTED-1")["entity"])

	def test_admin_keeps_disputes_and_customer_only_accounts_cannot_use_execution_endpoints(self):
		self.roles = ["MSP System Admin"]
		self.set_parent(request_type="Billing Dispute")
		self.assertEqual(self.execution.get_execution_plan(self.parent.name)["request"], self.parent.name)
		self.assertIn("entity", self.execution.get_requested("client_user", "REQUESTED-1"))
		self.roles = ["MSP Customer Manager"]
		for call in (
			lambda: self.execution.get_execution_plan(self.parent.name),
			lambda: self.execution.get_requested("client_user", "REQUESTED-1"),
		):
			with self.assertRaises(Refused):
				call()

	def test_adjacent_requested_mutations_refuse_hidden_parent_before_preparing(self):
		prepared = Row(mark_reviewed=Mock(), resolve_existing=Mock(), cancel=Mock())
		self.execution._requested_service = Mock(return_value=prepared)
		self.execution._prepared = Mock(return_value={})
		self.set_parent(status="Draft")
		for kind in ("client_user", "device"):
			for call in (
				lambda: self.execution.save_requested(kind, "REQUESTED-1", {}),
				lambda: self.execution.resolve_requested(kind, "REQUESTED-1", "existing", target="TARGET-1"),
				lambda: self.execution.cancel_requested(kind, "REQUESTED-1", "Cancelled"),
			):
				with self.assertRaises(NotFound):
					call()
		self.execution._requested_service.assert_not_called()
		self.execution._prepared.assert_not_called()
		self.frappe.db.commit.assert_not_called()

	def test_work_order_write_guards_read_current_parent_visibility_before_child_work(self):
		self.set_parent(status="Approved")
		for fields in ({"refused_by_customer": 1}, {"request_type": "Billing Dispute"}):
			self.locked_parent = Row(self.parent, **fields)
			for call in (
				lambda: self.execution._claimed("WORK-1", "Service Action"),
				lambda: self.execution._order("WORK-1"),
			):
				with self.subTest(fields=fields, call=call), self.assertRaises(NotFound):
					call()
		self.execution._settle_targets.assert_not_called()
		self.frappe.get_doc.assert_not_called()
		self.frappe.db.sql.assert_not_called()
		self.assertTrue(
			all(
				call.kwargs.get("for_update")
				for call in self.frappe.db.get_value.call_args_list
				if call.args[0] == "MSP Request"
			)
		)

	def test_requested_domain_writes_recheck_locked_parent_before_loading_child(self):
		self.set_parent(status="Under Review")
		self.locked_parent = Row(self.parent, refused_by_customer=1)
		for service in self.requested_services:
			with self.subTest(service=service.__name__), self.assertRaises(NotFound):
				service._load("REQUESTED-1")
		self.frappe.get_doc.assert_not_called()

	def test_visible_locked_work_and_requested_entities_remain_available(self):
		self.set_parent(status="Approved")
		self.assertIs(self.execution._claimed("WORK-1", "Service Action"), self.order)
		self.assertIs(self.execution._order("WORK-1"), self.order)
		for service in self.requested_services:
			self.assertEqual(service._load("REQUESTED-1").request, self.parent.name)
		self.assertTrue(all(call.kwargs.get("for_update") for call in self.frappe.get_doc.call_args_list))


if __name__ == "__main__":
	unittest.main()
