"""Registered DocShare validation and release readiness enforce raw MSP boundaries.

The native suite separately proves Frappe's share fallback. These tests execute
the configured hook and readiness entrypoint without modifying permission data.
"""

import ast
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]


class Row(dict):
	__getattr__ = dict.get
	__setattr__ = dict.__setitem__


class Refused(Exception):
	pass


def hook_value(name):
	tree = ast.parse((ROOT / "nexgen_msp/hooks.py").read_text())
	node = next(
		node
		for node in tree.body
		if isinstance(node, ast.Assign)
		and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)
	)
	return ast.literal_eval(node.value)


def production_module(name, path):
	spec = importlib.util.spec_from_file_location(name, ROOT / path)
	module = importlib.util.module_from_spec(spec)
	sys.modules[name] = module
	spec.loader.exec_module(module)
	return module


class MspSharePolicyTests(unittest.TestCase):
	def setUp(self):
		self.rows = []
		self.frappe = types.ModuleType("frappe")
		self.frappe.session = Row(user="Administrator")
		self.frappe.PermissionError = Refused
		self.frappe.ValidationError = Refused
		self.frappe.utils = Row(cint=lambda value: int(value or 0))
		self.frappe.get_all = Mock(side_effect=lambda *args, **kwargs: self.rows)
		self.frappe.log_error = Mock()
		self.frappe.db = Row(delete=Mock(), set_value=Mock(), commit=Mock(), rollback=Mock())
		self.permission_types = types.ModuleType("frappe.core.doctype.permission_type.permission_type")
		self.permission_types.get_doctype_ptype_map = Mock(return_value={})
		modules = patch.dict(
			sys.modules, {"frappe": self.frappe, self.permission_types.__name__: self.permission_types}
		)
		modules.start()
		self.addCleanup(modules.stop)
		self.protected = set(hook_value("has_permission"))
		self.sharing = None
		if (ROOT / "nexgen_msp/utils/share_policy.py").exists():
			self.sharing = production_module(
				"nexgen_msp.utils.share_policy", "nexgen_msp/utils/share_policy.py"
			)
		self.schema = production_module("msp_sharing_schema_test", "nexgen_msp/utils/schema_health.py")
		self.schema.check_schema = Mock(return_value={"ready": True})

	def share(self, doctype="MSP Request", user="staff@example.test", **fields):
		return Row(
			name="SHARE-1",
			share_doctype=doctype,
			share_name="PRIVATE-REQUEST",
			user=user,
			everyone=0,
			read=1,
			write=0,
			share=0,
			submit=0,
			is_new=lambda: True,
			**fields,
		)

	def validate_registered_hook(self, doc):
		method = hook_value("doc_events").get("DocShare", {}).get("validate")
		if method:
			module, name = method.rsplit(".", 1)
			getattr(sys.modules[module], name)(doc, "validate")

	def test_new_staff_customer_and_everyone_grants_are_blocked_for_exact_raw_boundary(self):
		self.assertEqual(len(self.protected), 14)
		for doctype in self.protected:
			for user, everyone in (
				("staff@example.test", 0),
				("customer@example.test", 0),
				("Administrator", 1),
			):
				with self.subTest(doctype=doctype, user=user, everyone=everyone):
					doc = self.share(doctype, user)
					doc.everyone = everyone
					with self.assertRaises(Refused):
						self.validate_registered_hook(doc)

	def test_framework_administrator_target_and_unrelated_erp_sharing_are_preserved(self):
		self.validate_registered_hook(self.share(user="Administrator"))
		for doctype in ("ToDo", "Customer", "Sales Invoice"):
			self.validate_registered_hook(self.share(doctype))

	def test_an_existing_share_can_be_zeroed_for_an_explicit_revocation(self):
		doc = self.share()
		doc.update(is_new=lambda: False, read=0, write=0, share=0, submit=0)
		self.validate_registered_hook(doc)

	def test_a_remaining_custom_permission_is_still_a_grant(self):
		doc = self.share()
		doc.update(is_new=lambda: False, read=0, custom_approve=1)
		self.permission_types.get_doctype_ptype_map.return_value = {"MSP Request": ["custom_approve"]}
		with self.assertRaises(Refused):
			self.validate_registered_hook(doc)

	def test_valid_schema_cannot_report_ready_with_incompatible_legacy_permission_data(self):
		self.rows = [self.share()]
		with self.assertRaises(Refused) as caught:
			self.schema.assert_ready()
		self.assertNotIn("PRIVATE-REQUEST", str(caught.exception))
		self.frappe.db.delete.assert_not_called()
		self.frappe.db.set_value.assert_not_called()
		self.frappe.db.commit.assert_not_called()
		self.frappe.db.rollback.assert_not_called()

	def test_preflight_is_an_exact_read_only_inventory_without_public_private_identifiers(self):
		self.rows = [
			self.share(),
			self.share("MSP Contract", "customer@example.test"),
			self.share(user="Administrator"),
			self.share("ToDo"),
		]
		self.assertEqual(set(self.sharing.PROTECTED_DOCTYPES), self.protected)
		state = self.sharing.preflight()
		self.assertFalse(state["ready"])
		self.assertEqual(state["incompatible_count"], 2)
		self.assertEqual(state["by_doctype"], {"MSP Contract": 1, "MSP Request": 1})
		self.assertNotIn("PRIVATE-REQUEST", str(state))
		self.assertNotIn("customer@example.test", str(state))
		inventory = self.sharing.inventory()
		self.assertEqual(len(inventory["shares"]), 2)
		self.assertEqual(inventory["shares"][0]["share_name"], "PRIVATE-REQUEST")
		self.assertEqual(len(self.rows), 4)
		self.frappe.db.delete.assert_not_called()
		self.frappe.db.set_value.assert_not_called()
		self.assertEqual(
			set(self.frappe.get_all.call_args.kwargs["filters"]["share_doctype"][1]), self.protected
		)

	def test_only_framework_administrator_can_inventory_private_identities(self):
		self.frappe.session.user = "msp-admin@example.test"
		with self.assertRaises(Refused):
			self.sharing.inventory()
		self.frappe.get_all.assert_not_called()

	def test_ready_state_includes_share_policy_metadata(self):
		state = self.schema.assert_ready()
		self.assertTrue(state["ready"])
		self.assertEqual(state["sharing"]["incompatible_count"], 0)
		self.assertTrue(state["sharing"]["ready"])


if __name__ == "__main__":
	unittest.main()
