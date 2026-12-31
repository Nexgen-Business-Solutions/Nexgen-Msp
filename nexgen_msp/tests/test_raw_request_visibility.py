"""Frappe's ordinary document/list APIs inherit mandatory parent-request visibility."""

import frappe
import frappe.client

from nexgen_msp.utils import access

from .writer_case import REQUESTED_CLIENT_USER, REQUESTED_DEVICE, WriterCase


class TestRawRequestVisibility(WriterCase):
	def setUp(self):
		super().setUp()
		self.tech = self.make_account("internal", "MSP Technician", suffix=f"rvt{self.tag}")
		self.admin = self.make_account("internal", "MSP System Admin", suffix=f"rva{self.tag}")
		self.request = self.save(**self.scenario())["name"]
		self.records = {
			"MSP Request": self.request,
			REQUESTED_CLIENT_USER: frappe.db.get_value(REQUESTED_CLIENT_USER, {"request": self.request}),
			REQUESTED_DEVICE: frappe.db.get_value(REQUESTED_DEVICE, {"request": self.request}),
		}
		self.records["MSP Work Order"] = (
			frappe.get_doc(
				{
					"doctype": "MSP Work Order",
					"request": self.request,
					"customer": self.customer,
					"plan_key": f"visibility-{self.tag}",
					"work_type": "Context Action",
					"action": "",
					"activity_label": "Private context",
					"status": "Open",
					"checklist": [{"step": "Private checklist step"}],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		self.records["MSP Request Comment"] = (
			frappe.get_doc(
				{
					"doctype": "MSP Request Comment",
					"request": self.request,
					"author_user": self.manager,
					"author_side": "Customer",
					"body": "Private discussion",
					"idempotency_key": f"visibility-{self.tag}",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		frappe.db.commit()

	def tearDown(self):
		frappe.set_user("Administrator")
		# Conversation records are immutable; remove only this test's fixture directly.
		frappe.db.delete("MSP Request Comment", {"request": self.request})
		frappe.db.commit()
		super().tearDown()

	def state(self, **fields):
		frappe.db.set_value(
			"MSP Request",
			self.request,
			{
				"status": "Submitted",
				"requester": self.manager,
				"request_type": "Mixed",
				"refused_by_customer": 0,
				**fields,
			},
		)
		frappe.db.commit()

	def test_generic_reads_and_lists_hide_private_requests_and_owned_records(self):
		for fields in (
			{"status": "Draft"},
			{"status": "Awaiting Customer Approval"},
			{"status": "Rejected", "refused_by_customer": 1},
			{"request_type": "Billing Dispute"},
		):
			self.state(**fields)
			for doctype, name in self.records.items():
				with self.subTest(fields=fields, doctype=doctype):
					with self.assertRaises(frappe.PermissionError):
						self.as_user(self.tech, lambda: frappe.client.get(doctype, name))
					try:
						rows = self.as_user(
							self.tech, lambda: frappe.client.get_list(doctype, filters={"name": name})
						)
					except frappe.PermissionError:
						rows = []
					self.assertEqual(rows, [])

	def test_visible_work_and_own_drafts_keep_existing_role_permissions(self):
		for fields in ({"status": "Submitted"}, {"status": "Draft", "requester": self.tech}):
			self.state(**fields)
			for doctype, name in self.records.items():
				if doctype == "MSP Request Comment":
					# Its empty DocPerm list continues to require the scoped thread endpoint.
					continue
				with self.subTest(fields=fields, doctype=doctype):
					answer = self.as_user(self.tech, lambda: frappe.client.get(doctype, name))
					self.assertEqual(answer["name"], name)
					rows = self.as_user(
						self.tech, lambda: frappe.client.get_list(doctype, filters={"name": name})
					)
					self.assertEqual([row.name for row in rows], [name])

	def test_generic_save_cannot_make_a_private_record_appear_readable_in_its_payload(self):
		with self.assertRaises(frappe.PermissionError):
			self.as_user(
				self.tech,
				lambda: frappe.client.set_value(
					"MSP Request",
					self.request,
					{"status": "Submitted", "requester": self.tech, "details": "not saved"},
				),
			)
		frappe.db.rollback()
		self.assertEqual(frappe.db.get_value("MSP Request", self.request, "status"), "Draft")
		self.assertEqual(frappe.db.get_value("MSP Request", self.request, "requester"), self.manager)

	def test_child_table_reads_and_writes_use_the_same_parent_boundary(self):
		line = frappe.db.get_value("MSP Request Line", {"parent": self.request})
		with self.assertRaises(frappe.PermissionError):
			self.as_user(self.tech, lambda: frappe.client.get("MSP Request Line", line))
		rows = self.as_user(
			self.tech,
			lambda: frappe.client.get_list(
				"MSP Request Line",
				filters={"parent": self.request},
				parent="MSP Request",
			),
		)
		self.assertEqual(rows, [])
		with self.assertRaises(frappe.PermissionError):
			self.as_user(
				self.tech,
				lambda: frappe.client.set_value(
					"MSP Request Line", line, "requested_effective_date", frappe.utils.today()
				),
			)

	def test_explicit_permission_user_is_checked_without_impersonation(self):
		self.state(request_type="Billing Dispute")
		doc = frappe.get_doc("MSP Request", self.request)
		self.assertFalse(frappe.has_permission("MSP Request", "read", doc=doc, user=self.tech))
		self.assertTrue(frappe.has_permission("MSP Request", "read", doc=doc, user=self.admin))
		self.assertEqual(frappe.session.user, "Administrator")
		self.state(status="Awaiting Customer Approval")
		doc = frappe.get_doc("MSP Request", self.request)
		self.assertFalse(access.has_raw_msp_permission(doc, "read", self.admin))
		self.assertTrue(frappe.has_permission("MSP Request", "read", doc=doc, user="Administrator"))

	def child_parent_cases(self):
		visible = self.save(**self.scenario())["name"]
		frappe.db.set_value("MSP Request", visible, "requester", self.tech)
		order = frappe.get_doc(
			{
				"doctype": "MSP Work Order",
				"request": visible,
				"customer": self.customer,
				"plan_key": f"visible-child-{self.tag}",
				"work_type": "Context Action",
				"action": "",
				"activity_label": "Visible context",
				"status": "Open",
				"checklist": [{"step": "Visible checklist step"}],
			}
		).insert(ignore_permissions=True)
		frappe.db.commit()
		return [
			("MSP Request", field, visible, self.request) for field in ("lines", "subjects", "action_groups")
		] + [("MSP Work Order", "checklist", order.name, self.records["MSP Work Order"])]

	def test_generic_child_save_cannot_reparent_a_hidden_existing_row(self):
		for parenttype, field, visible, hidden in self.child_parent_cases():
			with self.subTest(parenttype=parenttype, field=field):
				candidate = frappe.get_doc(parenttype, visible).get(field)[0].as_dict()
				foreign = frappe.get_doc(parenttype, hidden).get(field)[0]
				candidate.update(name=foreign.name, modified=foreign.modified)
				with self.assertRaises(frappe.PermissionError) as caught:
					self.as_user(self.tech, lambda: frappe.client.save(candidate))
				frappe.db.rollback()
				self.assertIn("cannot be moved between parent documents", str(caught.exception))
				self.assertNotIn(hidden, str(caught.exception))
				self.assertEqual(frappe.db.get_value(foreign.doctype, foreign.name, "parent"), hidden)

	def test_generic_parent_save_cannot_graft_hidden_child_names_even_if_marked_new(self):
		for parenttype, field, visible, hidden in self.child_parent_cases():
			with self.subTest(parenttype=parenttype, field=field):
				candidate = frappe.get_doc(parenttype, visible).as_dict()
				foreign = frappe.get_doc(parenttype, hidden).get(field)[0]
				own = candidate[field][0].name
				candidate[field][0].update(name=foreign.name, __islocal=1)
				with self.assertRaises(frappe.PermissionError) as caught:
					self.as_user(self.tech, lambda: frappe.client.save(candidate))
				frappe.db.rollback()
				self.assertIn("cannot be moved between parent documents", str(caught.exception))
				self.assertNotIn(hidden, str(caught.exception))
				self.assertEqual(frappe.db.get_value(foreign.doctype, foreign.name, "parent"), hidden)
				self.assertEqual(frappe.db.get_value(foreign.doctype, own, "parent"), visible)

	def test_generic_child_and_parent_saves_preserve_normal_owned_row_edits(self):
		for parenttype, field, visible, _hidden in self.child_parent_cases():
			with self.subTest(parenttype=parenttype, field=field):
				child = frappe.get_doc(parenttype, visible).get(field)[0].as_dict()
				child.idx += 1
				answer = self.as_user(self.tech, lambda: frappe.client.save(child))
				self.assertEqual(answer["name"], child.name)
				self.assertEqual(frappe.db.get_value(child.doctype, child.name, "idx"), child.idx)
				parent = frappe.get_doc(parenttype, visible).as_dict()
				answer = self.as_user(self.tech, lambda: frappe.client.save(parent))
				self.assertEqual(answer["name"], visible)
				self.assertEqual(frappe.db.get_value(child.doctype, child.name, "parent"), visible)

	def test_portal_draft_recomposition_keeps_its_normal_child_creation_path(self):
		before = frappe.db.count("MSP Request Line", {"parent": self.request})
		answer = self.save(name=self.request, **self.scenario())
		self.assertEqual(answer["name"], self.request)
		self.assertEqual(frappe.db.count("MSP Request Line", {"parent": self.request}), before)
