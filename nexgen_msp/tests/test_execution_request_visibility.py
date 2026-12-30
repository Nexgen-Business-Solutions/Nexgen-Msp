"""Execution endpoints cannot reveal a parent request hidden from the same reader."""

import frappe

from nexgen_msp.api.internal.endpoints import v1
from nexgen_msp.api.internal.services.request_execution_service import RequestExecutionService
from nexgen_msp.api.internal.services.requested_client_user_service import RequestedClientUserService
from nexgen_msp.api.internal.services.requested_device_service import RequestedDeviceService
from nexgen_msp.utils.errors import NotFoundError

from .writer_case import REQUESTED_CLIENT_USER, REQUESTED_DEVICE, WriterCase


class TestExecutionRequestVisibility(WriterCase):
	def setUp(self):
		super().setUp()
		self.tech = self.make_account("internal", "MSP Technician", suffix=f"evt{self.tag}")
		self.admin = self.make_account("internal", "MSP System Admin", suffix=f"eva{self.tag}")
		self.request = self.save(**self.scenario())["name"]
		self.person = frappe.db.get_value(REQUESTED_CLIENT_USER, {"request": self.request}, "name")
		self.device = frappe.db.get_value(REQUESTED_DEVICE, {"request": self.request}, "name")
		self.assertTrue(self.person)
		self.assertTrue(self.device)

	def state(self, **fields):
		# These fixtures isolate read/authorization states without performing lifecycle work.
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

	def reads(self):
		return (
			("plan", lambda: v1.get_request_execution_plan(name=self.request)),
			("person", lambda: v1.get_requested_client_user(name=self.person)),
			("device", lambda: v1.get_requested_device(name=self.device)),
		)

	def test_private_states_are_not_found_by_any_execution_read_endpoint(self):
		for fields in (
			{"status": "Draft"},
			{"status": "Awaiting Customer Approval"},
			{"status": "Rejected", "refused_by_customer": 1},
			{"request_type": "Billing Dispute"},
		):
			self.state(**fields)
			for label, call in self.reads():
				with self.subTest(fields=fields, endpoint=label):
					answer = self.as_user(self.tech, call)
					self.assertEqual(answer.get("code"), "NOT_FOUND")
					self.assertNotIn("entity", answer)
					self.assertNotIn("requested_work", answer)
					self.assertNotIn("context", answer)

	def test_staff_can_read_submitted_work_and_their_own_draft_without_customer_permissions(self):
		self.assertFalse(frappe.db.exists("User Permission", {"user": self.tech, "allow": "Customer"}))
		for fields in ({"status": "Submitted"}, {"status": "Draft", "requester": self.tech}):
			self.state(**fields)
			plan = self.as_user(self.tech, self.reads()[0][1])
			self.assertEqual((plan["request"], plan["customer"]), (self.request, self.customer))
			for label, call in self.reads()[1:]:
				with self.subTest(fields=fields, endpoint=label):
					answer = self.as_user(self.tech, call)
					self.assertTrue(answer["entity"]["requested_snapshot"])
					self.assertTrue(answer["requested_work"])

	def test_msp_admin_retains_dispute_access(self):
		self.state(request_type="Billing Dispute")
		for label, call in self.reads():
			with self.subTest(endpoint=label):
				answer = self.as_user(self.admin, call)
				self.assertNotIn("code", answer)
				self.assertTrue(answer.get("request") or answer.get("entity"))

	def test_customer_draft_composition_and_portal_reading_still_work(self):
		self.assertEqual(self.reopen(self.request)["name"], self.request)
		for label, call in self.reads():
			with self.subTest(endpoint=label):
				self.assertEqual(self.as_manager(call).get("code"), "PERMISSION_DENIED")

	def test_requested_preparation_checks_the_current_parent_before_writing(self):
		self.state(status="Under Review", refused_by_customer=1)
		for service, name, doctype, field in (
			(RequestedClientUserService, self.person, REQUESTED_CLIENT_USER, "email"),
			(RequestedDeviceService, self.device, REQUESTED_DEVICE, "hostname"),
		):
			before = frappe.db.get_value(doctype, name, field)
			with self.subTest(doctype=doctype), self.assertRaises(NotFoundError):
				self.as_user(self.tech, lambda: service.mark_reviewed(name, {field: "not-saved"}))
			self.assertEqual(frappe.db.get_value(doctype, name, field), before)

	def test_private_plan_cannot_be_built_by_a_direct_staff_call(self):
		self.state(status="Approved", request_type="Billing Dispute")
		with self.assertRaises(NotFoundError):
			self.as_user(self.tech, lambda: RequestExecutionService.build_execution_plan(self.request))
		self.assertFalse(frappe.db.exists("MSP Work Order", {"request": self.request}))
