"""Prove the native DocShare override and require review before release activation."""

from unittest.mock import patch

import frappe
import frappe.client
import frappe.share

from nexgen_msp.utils import access, schema_health, share_policy

from .writer_case import WriterCase


class TestMspSharePolicy(WriterCase):
	def setUp(self):
		super().setUp()
		self.tech = self.make_account("internal", "MSP Technician", suffix=f"dsp{self.tag}")
		self.request = self.save(**self.scenario())["name"]
		self.shares = []

	def tearDown(self):
		frappe.set_user("Administrator")
		for name in self.shares:
			# Only explicitly constructed fixtures are removed; the production preflight is read-only.
			frappe.db.delete("DocShare", {"name": name})
		frappe.db.commit()
		super().tearDown()

	def legacy_share(self, doctype, name, user):
		"""Model pre-upgrade permission data without calling the new validation hook."""
		share = frappe.get_doc(
			{
				"doctype": "DocShare",
				"name": frappe.generate_hash(length=16),
				"share_doctype": doctype,
				"share_name": name,
				"user": user,
				"read": 1,
				"write": 0,
				"share": 0,
				"submit": 0,
				"everyone": 0,
				"notify_by_email": 0,
			}
		)
		share.db_insert()
		self.shares.append(share.name)
		frappe.db.commit()
		return share.name

	def test_new_raw_msp_shares_are_refused_even_when_the_parent_is_currently_visible(self):
		frappe.db.set_value("MSP Request", self.request, "status", "Submitted")
		frappe.db.commit()
		for doctype, name, user, everyone in (
			("MSP Request", self.request, self.tech, 0),
			("MSP Client User", self.helen, self.manager, 0),
			("MSP Client User", self.helen, None, 1),
		):
			with self.subTest(doctype=doctype, user=user, everyone=everyone):
				with self.assertRaises(frappe.PermissionError):
					frappe.share.add(doctype, name, user=user, everyone=everyone, notify=0)
				frappe.db.rollback()
				self.assertFalse(frappe.db.exists("DocShare", {"share_doctype": doctype, "share_name": name}))

	def test_legacy_share_really_overrides_request_hooks_and_blocks_readiness_without_revocation(self):
		legacy = self.legacy_share("MSP Request", self.request, self.tech)
		doc = frappe.get_doc("MSP Request", self.request)
		self.assertFalse(access.has_raw_msp_permission(doc, "read", self.tech))
		# Frappe checks DocShare after the controller denies; this is the upgrade hazard.
		self.assertTrue(frappe.has_permission("MSP Request", "read", doc=doc, user=self.tech))
		rows = self.as_user(
			self.tech, lambda: frappe.client.get_list("MSP Request", filters={"name": self.request})
		)
		self.assertEqual([row.name for row in rows], [self.request])
		inventory = share_policy.inventory()
		self.assertIn(legacy, {row["name"] for row in inventory["shares"]})
		with patch.object(schema_health, "check_schema", return_value={"ready": True}):
			with self.assertRaises(frappe.ValidationError):
				schema_health.assert_ready()
		self.assertEqual(frappe.db.get_value("DocShare", legacy, "read"), 1)

	def test_legacy_customer_share_also_overrides_the_non_request_raw_deny(self):
		legacy = self.legacy_share("MSP Client User", self.helen, self.manager)
		doc = frappe.get_doc("MSP Client User", self.helen)
		self.assertFalse(access.has_raw_msp_permission(doc, "read", self.manager))
		self.assertTrue(frappe.has_permission("MSP Client User", "read", doc=doc, user=self.manager))
		rows = self.as_manager(
			lambda: frappe.client.get_list("MSP Client User", filters={"name": self.helen})
		)
		self.assertEqual([row.name for row in rows], [self.helen])
		self.assertIn(legacy, {row["name"] for row in share_policy.inventory()["shares"]})
		self.assertFalse(share_policy.preflight()["ready"])
		self.assertTrue(frappe.db.exists("DocShare", legacy))

	def test_unrelated_erp_sharing_and_framework_administrator_target_are_unchanged(self):
		admin_share = frappe.share.add("MSP Request", self.request, user="Administrator", notify=0)
		self.shares.append(admin_share.name)
		todo = frappe.get_doc({"doctype": "ToDo", "description": f"ZZTEST Share {self.tag}"}).insert()
		self.track("ToDo", todo.name)
		erp_share = frappe.share.add("ToDo", todo.name, user=self.tech, notify=0)
		self.shares.append(erp_share.name)
		self.assertTrue(frappe.has_permission("ToDo", "read", doc=todo, user=self.tech))
		self.assertTrue(share_policy.preflight()["ready"])

	def test_private_share_inventory_is_only_for_framework_administrator(self):
		self.legacy_share("MSP Request", self.request, self.tech)
		with self.assertRaises(frappe.PermissionError):
			self.as_user(self.tech, share_policy.inventory)
		state = share_policy.preflight()
		self.assertEqual(state["code"], "MSP_DOCSHARES_REQUIRE_REVIEW")
		self.assertNotIn(self.request, frappe.as_json(state))
		self.assertNotIn(self.tech, frappe.as_json(state))

	def test_an_explicit_native_revocation_can_remove_the_reviewed_legacy_fixture(self):
		legacy = self.legacy_share("MSP Request", self.request, self.tech)
		self.assertFalse(share_policy.preflight()["ready"])
		frappe.share.set_permission("MSP Request", self.request, self.tech, "read", 0)
		frappe.db.commit()
		self.assertFalse(frappe.db.exists("DocShare", legacy))
		self.assertTrue(share_policy.preflight()["ready"])
