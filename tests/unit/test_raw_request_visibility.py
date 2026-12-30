"""Raw document/list hooks apply request visibility to the explicit permission user."""

import ast
import inspect
import sqlite3
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
FAMILY = (
	"MSP Request",
	"MSP Requested Client User",
	"MSP Requested Device",
	"MSP Work Order",
	"MSP Request Comment",
)


class Row(dict):
	__getattr__ = dict.get
	__setattr__ = dict.__setitem__


class NotFound(Exception):
	pass


def production(path, namespace):
	tree = ast.parse((ROOT / path).read_text())
	tree.body = [node for node in tree.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
	exec(compile(tree, str(path), "exec"), namespace)
	return namespace


class RawRequestVisibilityTests(unittest.TestCase):
	def setUp(self):
		self.db = sqlite3.connect(":memory:")
		self.db.row_factory = sqlite3.Row
		self.addCleanup(self.db.close)
		self.db.executescript("""
			create table `tabMSP Request` (
				name text, customer text, status text, requester text, request_type text, refused_by_customer integer
			);
			insert into `tabMSP Request` values
				('other-draft', 'A', 'Draft', 'other', 'Add', 0),
				('own-draft', 'A', 'Draft', 'tech', 'Add', 0),
				('awaiting', 'A', 'Awaiting Customer Approval', 'other', 'Add', 0),
				('refused', 'A', 'Rejected', 'other', 'Add', 1),
				('dispute', 'A', 'Submitted', 'other', 'Billing Dispute', 0),
				('visible', 'B', 'Submitted', 'other', 'Add', 0),
				('finished', 'B', 'Completed', 'other', 'Add', 0);
		""")
		for doctype in FAMILY[1:]:
			self.db.execute(f"create table `tab{doctype}` (name text, request text)")
			self.db.execute(f"insert into `tab{doctype}` select name, name from `tabMSP Request`")
		self.roles = {
			"tech": ["MSP Technician"],
			"mixed": ["MSP Technician", "MSP Customer Manager"],
			"admin": ["MSP System Admin"],
			"customer": ["MSP Customer Manager"],
			"erp": ["Accounts Manager"],
			"Administrator": ["Administrator", "System Manager"],
		}
		self.frappe = types.SimpleNamespace(
			session=Row(user="Administrator"),
			get_roles=lambda user=None: self.roles.get(user or self.frappe.session.user, []),
			set_user=Mock(),
			_dict=Row,
			db=Row(
				get_value=Mock(side_effect=self.get_value),
				escape=lambda value, **kwargs: "'" + str(value).replace("'", "''") + "'",
			),
		)
		self.access = types.ModuleType("nexgen_msp.utils.access")
		self.access.__dict__.update(
			production("nexgen_msp/utils/access.py", {"frappe": self.frappe, "NotFoundError": NotFound})
		)
		self.requests = types.ModuleType("nexgen_msp.api.internal.services.request_service")
		self.requests.RequestService = production(
			"nexgen_msp/api/internal/services/request_service.py",
			{"frappe": self.frappe, "access": self.access, "NotFoundError": NotFound},
		)["RequestService"]
		modules = patch.dict(sys.modules, {"nexgen_msp.api.internal.services.request_service": self.requests})
		modules.start()
		self.addCleanup(modules.stop)

	def get_value(self, doctype, name, fields, as_dict=False, **kwargs):
		row = self.db.execute(f"select * from `tab{doctype}` where name = ?", (name,)).fetchone()
		if row is None:
			return None
		if as_dict:
			return Row({field: row[field] for field in fields})
		return row[fields]

	def document(self, doctype, name):
		return Row(
			self.db.execute(f"select * from `tab{doctype}` where name = ?", (name,)).fetchone(),
			doctype=doctype,
		)

	def listed(self, doctype, user):
		# frappe.call discards unsupported keyword arguments in the baseline hook.
		kwargs = (
			{"doctype": doctype}
			if "doctype" in inspect.signature(self.access.raw_msp_query_condition).parameters
			else {}
		)
		condition = self.access.raw_msp_query_condition(user, **kwargs)
		query = f"select name from `tab{doctype}`" + (f" where {condition}" if condition else "")
		return {row[0] for row in self.db.execute(query)}

	def test_staff_raw_document_reads_and_writes_refuse_hidden_parent_records(self):
		for user in ("tech", "mixed", "admin"):
			for name in ("other-draft", "awaiting", "refused", "dispute"):
				if user == "admin" and name == "dispute":
					continue
				for doctype in FAMILY:
					for ptype in ("read", "write", "delete"):
						with self.subTest(user=user, name=name, doctype=doctype, ptype=ptype):
							self.assertFalse(
								self.access.has_raw_msp_permission(self.document(doctype, name), ptype, user)
							)

	def test_staff_lists_keep_only_visible_parents_across_companies(self):
		for doctype in FAMILY:
			with self.subTest(doctype=doctype):
				self.assertEqual(self.listed(doctype, "tech"), {"own-draft", "visible", "finished"})
				self.assertEqual(self.listed(doctype, "mixed"), {"visible", "finished"})
				self.assertEqual(self.listed(doctype, "admin"), {"dispute", "visible", "finished"})

	def test_visible_documents_remain_available_to_their_existing_staff_roles(self):
		for doctype in FAMILY:
			for user, names in (
				("tech", ("own-draft", "visible", "finished")),
				("admin", ("dispute", "visible")),
			):
				for name in names:
					with self.subTest(doctype=doctype, user=user, name=name):
						self.assertTrue(
							self.access.has_raw_msp_permission(self.document(doctype, name), "read", user)
						)

	def test_permission_user_is_explicit_and_never_changes_the_session(self):
		self.frappe.session.user = "Administrator"
		self.assertFalse(
			self.access.has_raw_msp_permission(self.document("MSP Request", "dispute"), "read", "tech")
		)
		self.assertTrue(
			self.access.has_raw_msp_permission(self.document("MSP Request", "own-draft"), "read", "tech")
		)
		self.assertEqual(self.listed("MSP Request", "tech"), {"own-draft", "visible", "finished"})
		self.frappe.set_user.assert_not_called()
		self.assertEqual(self.frappe.session.user, "Administrator")

	def test_input_payload_cannot_rewrite_hidden_request_into_apparent_permission(self):
		candidate = self.document("MSP Request", "other-draft")
		candidate.update(status="Submitted", requester="tech", request_type="Add", refused_by_customer=0)
		self.assertFalse(self.access.has_raw_msp_permission(candidate, "write", "tech"))
		for doctype in FAMILY[1:]:
			with self.subTest(doctype=doctype):
				candidate = self.document(doctype, "other-draft")
				candidate.request = "visible"
				self.assertFalse(self.access.has_raw_msp_permission(candidate, "write", "tech"))
				candidate = self.document(doctype, "visible")
				candidate.request = "other-draft"
				self.assertFalse(self.access.has_raw_msp_permission(candidate, "write", "tech"))

	def test_customer_raw_deny_and_unrelated_msp_metadata_behavior_are_preserved(self):
		for user in ("customer", "erp"):
			for doctype in FAMILY:
				with self.subTest(user=user, doctype=doctype):
					self.assertFalse(
						self.access.has_raw_msp_permission(self.document(doctype, "visible"), "read", user)
					)
					self.assertEqual(self.listed(doctype, user), set())
		for doctype in ("MSP Client User", "MSP Contract"):
			self.assertTrue(self.access.has_raw_msp_permission(Row(doctype=doctype), "read", "tech"))
		for doctype in FAMILY:
			self.assertTrue(self.access.has_raw_msp_permission(Row(doctype=doctype), "read", "tech"))

	def test_framework_administrator_remains_an_explicit_superuser_boundary(self):
		for doctype in FAMILY:
			self.assertEqual(len(self.listed(doctype, "Administrator")), 7)
			self.assertTrue(
				self.access.has_raw_msp_permission(
					self.document(doctype, "other-draft"), "read", "Administrator"
				)
			)

	def test_quoted_username_is_a_literal_in_list_conditions(self):
		user = "tech' OR 1=1 --"
		self.roles[user] = ["MSP Technician"]
		self.db.execute("update `tabMSP Request` set requester = ? where name = 'own-draft'", (user,))
		self.assertEqual(self.listed("MSP Request", user), {"own-draft", "visible", "finished"})


if __name__ == "__main__":
	unittest.main()
