"""Execute device-counter SQL against holder and unassigned-device search fixtures."""

import ast
import datetime
import importlib.util
import re
import sqlite3
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]


class DeviceSearchCountTests(unittest.TestCase):
	def setUp(self):
		self.connection = sqlite3.connect(":memory:")
		self.addCleanup(self.connection.close)
		self.connection.executescript(
			"""
            create table `tabMSP Managed Device` (
                name text, customer text, hostname text, serial_number text,
                status text, assigned_client_user text
            );
            create table `tabMSP Client User` (name text, full_name text, username text);
            create table `tabMSP Network Interface` (parent text, mac_address text);
            create table `tabMSP Service Assignment` (
                name text, managed_device text, operational_status text,
                effective_start_date text, effective_end_date text
            );
            create table `tabMSP Service Suspension` (
                parent text, parenttype text, suspended_on text, resumed_on text
            );
            insert into `tabMSP Client User` values ('alice', 'Alice', 'alice.login');
            insert into `tabMSP Client User` values ('bob', 'Bob', 'bob.login');
            insert into `tabMSP Managed Device` values
                ('held', 'A', 'LAPTOP', 'SN-1', 'Active', 'alice'),
                ('idle', 'A', 'UNSERVED', 'SN-2', 'Active', 'bob'),
                ('stock', 'A', 'SHELF', 'SN-3', 'Stock', null),
                ('other', 'B', 'OTHER', 'SN-4', 'Active', 'alice');
            insert into `tabMSP Network Interface` values ('held', '00:11:22:33:44:55');
            insert into `tabMSP Service Assignment` values
                ('service', 'held', 'Active', '2026-01-01', null);
            """
		)
		self.frappe = types.ModuleType("frappe")
		self.frappe.utils = types.SimpleNamespace(
			getdate=lambda value: datetime.date.fromisoformat(value), today=lambda: "2026-12-30"
		)
		self.frappe.db = types.SimpleNamespace(sql=self.sql)
		environment = patch.dict(sys.modules, {"frappe": self.frappe})
		environment.start()
		self.addCleanup(environment.stop)
		spec = importlib.util.spec_from_file_location(
			"device_counter_assignments", ROOT / "nexgen_msp/utils/assignments.py"
		)
		assignments = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(assignments)
		source = ROOT / "nexgen_msp/api/internal/services/device_service.py"
		tree = ast.parse(source.read_text())
		cls = next(node for node in tree.body if isinstance(node, ast.ClassDef))
		cls.body = [
			node
			for node in cls.body
			if isinstance(node, ast.FunctionDef) and node.name in {"get_stats", "_conditions"}
		]
		self.guard = Mock()
		namespace = {
			"frappe": self.frappe,
			"assignments": assignments,
			"OPEN_ASSIGNMENT_STATUSES": assignments.OPEN_ASSIGNMENT_STATUSES,
			"RequestService": types.SimpleNamespace(_guard_internal=self.guard),
			"canonical_or_none": lambda value: None,
		}
		exec(compile(ast.Module(body=[cls], type_ignores=[]), str(source), "exec"), namespace)
		self.service = namespace["DeviceService"]

	def sql(self, query, params):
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

		return self.connection.execute(re.sub(r"%\((\w+)\)s", bind, query), values).fetchall()

	def test_holder_name_and_username_search_keep_customer_and_service_counts(self):
		for search in ("Alice", "alice.login"):
			with self.subTest(search=search):
				self.assertEqual(
					self.service.get_stats(customer="A", search=search),
					{
						"active_devices": 1,
						"devices_without_services": 0,
						"devices_in_stock": 0,
						"unassigned_devices": 0,
						"devices_without_mac": 0,
					},
				)
		self.assertEqual(self.guard.call_count, 2)

	def test_hostname_search_includes_a_device_without_a_holder(self):
		counts = self.service.get_stats(customer="A", search="SHELF")
		self.assertEqual(counts["active_devices"], 0)
		self.assertEqual(counts["devices_in_stock"], 1)
		self.assertEqual(counts["unassigned_devices"], 1)

	def test_search_remains_a_bound_value(self):
		counts = self.service.get_stats(customer="A", search="' OR 1=1 --")
		self.assertEqual(set(counts.values()), {0})


if __name__ == "__main__":
	unittest.main()
