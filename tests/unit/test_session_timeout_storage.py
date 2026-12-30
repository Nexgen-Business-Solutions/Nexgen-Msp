"""Session timeout refresh preserves the framework's stored key and cache shape."""

import ast
import copy
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]


class SessionTimeoutStorageTests(unittest.TestCase):
	def run_refresh(self, cached):
		customer_data = {
			"user": "customer",
			"session_expiry": "08:00:00",
			"last_updated": "2026-12-30 10:00:00",
		}
		rows = [
			types.SimpleNamespace(
				sid="stored-customer-key", user="customer", sessiondata=json.dumps(customer_data)
			),
			types.SimpleNamespace(sid="stored-staff-key", user="staff", sessiondata="{}"),
		]
		frappe = types.ModuleType("frappe")
		frappe.db = Mock()
		frappe.db.sql.side_effect = [rows, None]
		frappe.cache = Mock()
		frappe.cache.hget.return_value = cached
		frappe.parse_json = json.loads
		sessions = types.ModuleType("frappe.sessions")
		sessions.get_expiry_period = Mock(return_value="168:00:00")
		source = ROOT / "nexgen_msp/utils/session_timeout.py"
		tree = ast.parse(source.read_text())
		functions = [
			node
			for node in tree.body
			if isinstance(node, ast.FunctionDef) and node.name in {"as_period", "refresh_live_sessions"}
		]
		namespace = {
			"frappe": frappe,
			"customer_timeout_seconds": lambda: 2 * 60 * 60,
			"is_customer_account": lambda user: user == "customer",
		}
		exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), "exec"), namespace)
		with patch.dict(sys.modules, {"frappe": frappe, "frappe.sessions": sessions}):
			touched = namespace["refresh_live_sessions"]()
		return touched, frappe

	def test_flat_and_legacy_cache_records_keep_their_shape_and_idle_timestamp(self):
		data = {"user": "customer", "session_expiry": "08:00:00", "last_updated": "2026-12-30 10:00:00"}
		for original in (data, {"user": "customer", "data": data}):
			with self.subTest(shape="legacy" if "data" in original else "flat"):
				cached = copy.deepcopy(original)
				touched, frappe = self.run_refresh(cached)
				self.assertEqual(touched, 1, "Only the customer session may be changed")
				frappe.cache.hget.assert_called_once_with("session", "stored-customer-key")
				frappe.cache.hset.assert_called_once_with("session", "stored-customer-key", cached)
				self.assertEqual(
					set(cached), set(original), "Do not wrap or unwrap the framework cache record"
				)
				payload = cached["data"] if "data" in original else cached
				self.assertEqual(payload["session_expiry"], "02:00:00")
				self.assertEqual(payload["last_updated"], data["last_updated"])
				written, stored_key = frappe.db.sql.call_args.args[1]
				self.assertEqual(stored_key, "stored-customer-key")
				self.assertEqual(json.loads(written)["session_expiry"], "02:00:00")
				self.assertEqual(frappe.db.sql.call_count, 2, "The staff session must not be updated")
				frappe.db.commit.assert_called_once()

	def test_a_cache_miss_updates_the_persisted_customer_session(self):
		touched, frappe = self.run_refresh(None)
		self.assertEqual(touched, 1)
		frappe.cache.hset.assert_not_called()
		written, stored_key = frappe.db.sql.call_args.args[1]
		self.assertEqual(stored_key, "stored-customer-key")
		self.assertEqual(json.loads(written)["session_expiry"], "02:00:00")


if __name__ == "__main__":
	unittest.main()
