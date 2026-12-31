"""A related device or person cannot reveal requests hidden by the request list."""

import frappe

from nexgen_msp.api.internal.services.device_service import DeviceService
from nexgen_msp.api.internal.services.user_360_service import User360Service
from nexgen_msp.api.portal.services.portal_service import PortalService
from nexgen_msp.utils.errors import NotFoundError, ValidationError

from .base import MSPTestCase


class TestRelatedRequestVisibility(MSPTestCase):
	def setUp(self):
		super().setUp()
		tag = frappe.generate_hash(length=6)
		self.customer = self.make_customer(tag)
		self.person = self.make_person(self.customer, "Request subject")
		self.device = self.make_device(self.customer, hostname=f"RV-{tag}", holder=self.person)
		self.service = self.make_service(f"RV{tag}", scope="Both")
		self.author = self.make_account("customer", "MSP Customer Manager", self.customer, suffix=f"rva{tag}")
		self.reader = self.make_account("customer", "MSP Customer Manager", self.customer, suffix=f"rvb{tag}")
		self.tech = self.make_account("internal", "MSP Technician", suffix=f"rvt{tag}")
		self.grant(self.author)
		self.grant(self.reader)

	def as_user(self, user, read):
		frappe.set_user(user)
		try:
			return read()
		finally:
			frappe.set_user("Administrator")

	def draft(self, user, **line_fields):
		result = self.as_user(
			user,
			lambda: PortalService.save_draft(
				customer=self.customer,
				request_type="Add",
				lines=[
					{
						"operation_code": "service.add",
						"action": "Add",
						"target_scope": "Device",
						"managed_device": self.device,
						"requested_for_user": self.person,
						"requested_service": self.service,
						**line_fields,
					}
				],
			),
		)
		return self.track("MSP Request", result["name"])

	def test_portal_device_history_keeps_only_the_readers_own_draft(self):
		other = self.draft(self.author)
		own = self.draft(self.reader)
		reading = self.as_user(self.reader, lambda: PortalService.get_device_detail(self.device))
		self.assertEqual({row.name for row in reading["requests"]}, {own})
		listed = self.as_user(self.reader, lambda: PortalService.list_requests(customer=self.customer))
		self.assertEqual({row.name for row in listed["rows"]}, {own})
		with self.assertRaises(NotFoundError):
			self.as_user(self.reader, lambda: PortalService.get_request(other))

	def test_internal_device_detail_and_context_hide_another_authors_draft(self):
		other = self.draft(self.author)
		for read in (DeviceService.get_device, DeviceService.get_device_context):
			with self.subTest(reader=read.__name__):
				reading = self.as_user(self.tech, lambda read=read: read(self.device))
				self.assertNotIn(other, {row.name for row in reading["customer_requests"]})
				self.assertNotIn(other, {row.name for row in reading.get("requests", [])})

	def test_person_history_keeps_customer_refusal_on_the_customer_side(self):
		request = self.draft(self.author)
		# This fixture is a settled refusal. The test exercises reading, not lifecycle writes.
		frappe.db.set_value("MSP Request", request, {"status": "Rejected", "refused_by_customer": 1})
		frappe.db.commit()
		portal = self.as_user(self.reader, lambda: PortalService.get_user_history(self.person))
		internal = self.as_user(self.tech, lambda: User360Service.get_user_history(self.person))
		self.assertIn(request, {row.name for row in portal["past_requests"]})
		self.assertIn(request, {row["entity"] for row in portal["activity"] if row["kind"] == "request"})
		self.assertNotIn(request, {row.name for row in internal["past_requests"]})
		self.assertNotIn(request, {row["entity"] for row in internal["activity"] if row["kind"] == "request"})

	def test_a_private_pending_operation_keeps_its_block_without_exposing_its_request(self):
		wanted = self.make_person(self.customer, "Future holder")
		request = self.draft(
			self.author,
			operation_code="device.transfer",
			requested_holder=wanted,
			requested_service=None,
		)
		frappe.db.set_value("MSP Request", request, "status", "Awaiting Customer Approval")
		frappe.db.commit()
		internal = self.as_user(self.tech, lambda: DeviceService.get_device(self.device))
		portal = self.as_user(self.reader, lambda: PortalService.get_device_detail(self.device))
		self.assertTrue(internal["pending_operation"])
		self.assertIsNone(internal["pending_operation"]["request"])
		self.assertIsNone(internal["pending_operation"]["operation_code"])
		self.assertIsNone(internal["pending_operation"]["requested_holder"])
		self.assertIsNone(internal["pending_operation"]["requested_holder_name"])
		self.assertEqual(portal["pending_operation"]["request"], request)
		self.assertEqual(portal["pending_operation"]["requested_holder"], wanted)
		self.assertEqual(internal["customer_operations"], [])
		self.assertEqual(portal["customer_operations"], [])

	def test_duplicate_holder_change_blocks_staff_without_revealing_private_request_id(self):
		wanted = self.make_person(self.customer, "Future holder")
		fields = {
			"operation_code": "device.transfer",
			"requested_holder": wanted,
			"requested_service": None,
		}
		request = self.draft(self.author, **fields)
		frappe.db.set_value("MSP Request", request, "status", "Awaiting Customer Approval")
		frappe.db.commit()
		for user, visible in ((self.tech, False), (self.reader, True)):
			with self.subTest(user=user):
				with self.assertRaises(ValidationError) as caught:
					# Open-conflict validation runs when sent, not while a draft is incomplete.
					self.as_user(
						user,
						lambda: PortalService.create_request(
							customer=self.customer,
							lines=[
								{
									"target_scope": "Device",
									"managed_device": self.device,
									"requested_for_user": self.person,
									"current_holder": self.person,
									**fields,
								}
							],
						),
					)
				frappe.db.rollback()
				self.assertEqual(caught.exception.code, "DEVICE_REQUEST_CONFLICT")
				self.assertIn("pending holder change", str(caught.exception))
				if visible:
					self.assertIn(request, str(caught.exception))
				else:
					self.assertNotIn(request, str(caught.exception))
					self.assertIn("another request", str(caught.exception))
		self.assertEqual(frappe.db.count("MSP Request", {"customer": self.customer}), 1)
