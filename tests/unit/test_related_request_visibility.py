"""Related-record SQL must obey the request list's audience and draft boundaries."""

import ast
import datetime
import re
import sqlite3
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]


class Row(dict):
	__getattr__ = dict.get


def production_methods(path, class_name, names, namespace):
	source = ROOT / path
	tree = ast.parse(source.read_text())
	cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
	cls.body = [node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name in names]
	constants = [node for node in tree.body if isinstance(node, ast.Assign)]
	exec(compile(ast.Module(body=[*constants, cls], type_ignores=[]), str(source), "exec"), namespace)
	return namespace[class_name]


class RelatedRequestVisibilityTests(unittest.TestCase):
	def setUp(self):
		self.connection = sqlite3.connect(":memory:")
		self.connection.row_factory = sqlite3.Row
		self.addCleanup(self.connection.close)
		self.connection.create_function(
			"field", -1, lambda value, *choices: choices.index(value) + 1 if value in choices else 0
		)
		self.connection.executescript(
			"""
            create table `tabMSP Request` (
                name text, customer text, requester text, status text,
                request_type text, refused_by_customer integer,
                priority text default 'Medium', creation text default '2026-12-30',
                modified text default '2026-12-30', source text default 'Portal'
            );
            create table `tabMSP Request Line` (
                parent text, managed_device text, requested_device text,
                client_user text, requested_for_user text, requested_client_user text,
                requested_for_requested_client_user text, operation_code text, requested_holder text
            );
            create table `tabMSP Requested Client User` (
                name text, status text, resolved_client_user text
            );
            create table `tabMSP Requested Device` (
                name text, status text, resolved_managed_device text
            );
            create table `tabUser` (name text, full_name text);
            insert into `tabMSP Request` (name, customer, requester, status, request_type, refused_by_customer)
            values
                ('own-draft', 'A', 'reader', 'Draft', 'Add', 0),
                ('other-draft', 'A', 'other', 'Draft', 'Add', 0),
                ('staff-draft', 'A', 'tech', 'Draft', 'Add', 0),
                ('sent', 'A', 'other', 'Submitted', 'Add', 0),
                ('awaiting', 'A', 'other', 'Awaiting Customer Approval', 'Add', 0),
                ('refused', 'A', 'other', 'Rejected', 'Add', 1),
                ('dispute', 'A', 'other', 'Submitted', 'Billing Dispute', 0),
                ('finished', 'A', 'other', 'Completed', 'Add', 0),
                ('foreign', 'B', 'other', 'Submitted', 'Add', 0);
            insert into `tabMSP Request Line` (parent, managed_device, client_user)
                select name, 'device', 'person' from `tabMSP Request`;
            """
		)
		self.person = Row(name="person", customer="A")
		self.roles = ["MSP Customer Manager"]
		self.frappe = types.SimpleNamespace(
			session=Row(user="reader"),
			get_roles=lambda: self.roles,
			get_all=Mock(return_value=[]),
			get_meta=lambda doctype: types.SimpleNamespace(
				get_field=lambda field: types.SimpleNamespace(options="PC")
			),
			utils=types.SimpleNamespace(
				cint=lambda value: int(value or 0),
				getdate=lambda value: datetime.date.fromisoformat(value),
			),
			db=types.SimpleNamespace(sql=self.sql, sql_list=lambda *args: [], get_value=self.get_value),
		)
		targets = {}
		source = ROOT / "nexgen_msp/utils/request_targets.py"
		tree = ast.parse(source.read_text())
		functions = [
			node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name.endswith("_sql")
		]
		exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), "exec"), targets)
		shared = {
			"frappe": self.frappe,
			"request_targets": types.SimpleNamespace(**targets),
		}
		self.requests = production_methods(
			"nexgen_msp/api/internal/services/request_service.py",
			"RequestService",
			{"_roles", "_list_conditions", "_history_scope"},
			dict(shared),
		)
		self.requests._guard_internal = Mock()
		shared.update(
			RequestService=self.requests,
			CUSTOMER_STATUS="Awaiting Customer Approval",
			OPEN_STATUSES=("Draft", "Submitted", "Under Review", "Approved", "In Progress"),
			OPEN_ASSIGNMENT_STATUSES=("Pending Setup", "Active", "Suspended"),
		)
		self.devices = production_methods(
			"nexgen_msp/api/internal/services/device_service.py",
			"DeviceService",
			{"read_device", "get_device_context", "_pending_operation"},
			{
				**shared,
				"assignments": types.SimpleNamespace(
					status_sql=lambda: "sa.operational_status", decorate_current_state=lambda rows: rows
				),
				"billing_marks": types.SimpleNamespace(BILLED_TO="null"),
				"remarks_util": types.SimpleNamespace(log=lambda *args: []),
				"holders": types.SimpleNamespace(history=lambda *args: []),
				"ServiceDefinitionService": types.SimpleNamespace(
					available_items=lambda: [], definitions_by_item=lambda names: {}
				),
				"operations": types.SimpleNamespace(
					for_device_state=lambda status: ["device.transfer"],
					get=lambda code: {"customer_requestable": True},
					offered=lambda rows: [{"code": code} for code in rows],
					label=lambda code: "Change holder",
				),
			},
		)
		self.devices.deletion_blockers = lambda device: []
		self.devices.interface_labels = lambda: []
		self.pending_operation = self.devices._pending_operation
		self.devices._pending_operation = lambda *args, **kwargs: None
		self.people = production_methods(
			"nexgen_msp/api/internal/services/user_360_service.py",
			"User360Service",
			{
				"read_user",
				"read_history",
				"_requests_touching",
				"_open_requests",
				"_closed_requests",
				"_activity",
			},
			dict(shared),
		)
		self.people._person = lambda name: self.person
		self.people._identity = lambda person, **kwargs: person
		self.people._current_devices = lambda *args, **kwargs: []
		self.people._personal_services = lambda *args, **kwargs: {"current": []}
		self.people._holdings = lambda *args: []
		self.people._service_portfolio = lambda *args, **kwargs: []
		self.people._attention = lambda *args: []
		self.people._count_by_status = lambda *args: {}
		self.people._device_history = lambda *args: []
		self.people._deletion_blockers = lambda *args: []
		self.people._notes = lambda *args: []
		self.people._request_lines = lambda *args: []
		self.people._work_progress = lambda *args: {}
		self.people._past_devices = lambda *args: []
		self.people._closed_personal_services = lambda *args: []
		self.people._device_service_events = lambda *args: []

	def get_value(self, doctype, name, fields, **kwargs):
		if doctype == "MSP Managed Device":
			return Row(name="device", customer="A", status="Active")
		return None

	def sql(self, query, params=None, as_dict=False):
		if "`tabMSP Request` sr" not in query:
			return []
		values = {}

		def bind(match):
			key = match.group(1)
			value = params[key]
			if isinstance(value, (tuple, list)):
				keys = [f"{key}_{index}" for index in range(len(value))]
				values.update(zip(keys, value, strict=True))
				return "(" + ", ".join(f":{entry}" for entry in keys) + ")"
			values[key] = value
			return f":{key}"

		rows = self.connection.execute(re.sub(r"%\((\w+)\)s", bind, query), values).fetchall()
		return [Row(row) for row in rows] if as_dict else [tuple(row) for row in rows]

	def test_portal_device_history_shows_own_draft_and_customer_visible_requests_only(self):
		rows = self.devices.read_device("device", internal=False)["requests"]
		self.assertEqual(
			{row.name for row in rows}, {"own-draft", "sent", "awaiting", "refused", "dispute", "finished"}
		)

	def test_internal_device_histories_follow_the_same_request_policy_for_mixed_staff(self):
		for roles in (["MSP Technician"], ["MSP Technician", "MSP Customer Manager"]):
			with self.subTest(roles=roles):
				self.roles = roles
				self.frappe.session["user"] = "tech"
				reading = self.devices.read_device("device", internal=True)
				for field in ("requests", "customer_requests"):
					self.assertEqual(
						{row.name for row in reading[field]}, {"staff-draft", "sent", "finished"}
					)

	def test_internal_admin_keeps_billing_disputes_in_device_history(self):
		self.roles = ["MSP System Admin"]
		self.frappe.session["user"] = "admin"
		reading = self.devices.read_device("device", internal=True)
		self.assertEqual({row.name for row in reading["requests"]}, {"sent", "dispute", "finished"})

	def test_device_service_context_does_not_offer_a_technician_private_requests(self):
		self.roles = ["MSP Technician"]
		self.frappe.session["user"] = "tech"
		reading = self.devices.get_device_context("device")
		self.assertEqual(
			{row.name for row in reading["customer_requests"]}, {"staff-draft", "sent", "finished"}
		)

	def test_person_reading_and_activity_do_not_reveal_technician_hidden_requests(self):
		self.roles = ["MSP Technician"]
		self.frappe.session["user"] = "tech"
		reading = self.people.read_user("person", internal=True)
		self.assertEqual({row.name for row in reading["open_requests"]}, {"sent"})
		self.assertEqual({row["entity"] for row in reading["recent_activity"]}, {"sent", "finished"})
		history = self.people.read_history("person")
		self.assertEqual({row.name for row in history["past_requests"]}, {"finished"})
		self.assertEqual({row["entity"] for row in history["activity"]}, {"sent", "finished"})

	def test_customer_person_history_preserves_its_own_refusals_and_disputes(self):
		reading = self.people.read_user("person", internal=False)
		self.assertEqual({row.name for row in reading["open_requests"]}, {"sent", "dispute"})
		self.assertEqual(
			{row["entity"] for row in reading["recent_activity"]}, {"sent", "refused", "dispute", "finished"}
		)

	def pending_reading(self, internal):
		from nexgen_msp import utils

		self.connection.execute(
			"update `tabMSP Request Line` set operation_code = 'device.transfer', "
			"requested_for_user = 'current-holder', requested_holder = 'future-holder' where parent = 'awaiting'"
		)
		intents = types.ModuleType("nexgen_msp.utils.request_intents")
		tree = ast.parse((ROOT / "nexgen_msp/utils/request_intents.py").read_text())
		for node in tree.body:
			if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
				name = node.targets[0].id
				if name in {"HOLDER_OPERATIONS", "IN_FLIGHT_STATUSES"}:
					setattr(intents, name, ast.literal_eval(node.value))
		self.devices._pending_operation = self.pending_operation
		with (
			patch.object(utils, "request_intents", intents, create=True),
			patch.dict(sys.modules, {"nexgen_msp.utils.request_intents": intents}),
		):
			return self.devices.read_device("device", internal=internal)

	def test_private_pending_operation_is_redacted_but_still_blocks_another_request(self):
		self.roles = ["MSP Technician"]
		self.frappe.session["user"] = "tech"
		reading = self.pending_reading(internal=True)
		pending = reading["pending_operation"]
		self.assertTrue(pending)
		self.assertIsNone(pending["request"])
		for field in (
			"status",
			"operation_code",
			"current_holder",
			"current_holder_name",
			"requested_holder",
			"requested_holder_name",
		):
			self.assertIsNone(pending[field], field)
		self.assertEqual(reading["customer_operations"], [])

	def test_customer_can_read_its_pending_approval_and_duplicate_suppression_remains(self):
		reading = self.pending_reading(internal=False)
		pending = reading["pending_operation"]
		self.assertEqual(pending["request"], "awaiting")
		self.assertEqual(pending["operation_code"], "device.transfer")
		self.assertEqual(pending["requested_holder"], "future-holder")
		self.assertEqual(reading["customer_operations"], [])

	def test_staff_can_read_a_submitted_pending_operation(self):
		self.roles = ["MSP Technician"]
		self.frappe.session["user"] = "tech"
		self.connection.execute("update `tabMSP Request` set status = 'Submitted' where name = 'awaiting'")
		reading = self.pending_reading(internal=True)
		self.assertEqual(reading["pending_operation"]["request"], "awaiting")
		self.assertEqual(reading["pending_operation"]["requested_holder"], "future-holder")
		self.assertEqual(reading["customer_operations"], [])


if __name__ == "__main__":
	unittest.main()
