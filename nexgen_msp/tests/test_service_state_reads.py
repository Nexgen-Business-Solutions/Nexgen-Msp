"""The same dated service is read consistently by every operational surface (bench)."""

from unittest.mock import patch

import frappe

from nexgen_msp.api.internal.services.catalogue_service import CatalogueService
from nexgen_msp.api.internal.services.contract_service import ContractService
from nexgen_msp.api.internal.services.dashboard_service import DashboardService
from nexgen_msp.api.internal.services.device_service import DeviceService
from nexgen_msp.api.internal.services.service_availability_service import ServiceAvailabilityService
from nexgen_msp.api.internal.services.service_lifecycle_service import ServiceLifecycleService
from nexgen_msp.api.internal.services.user_360_service import User360Service
from nexgen_msp.api.internal.services.user_service import UserService
from nexgen_msp.api.portal.services.portal_service import PortalService
from nexgen_msp.utils import device_holders, request_intents
from nexgen_msp.utils.errors import ValidationError

from .base import MSPTestCase


class TestDatedServiceReads(MSPTestCase):
    def setUp(self):
        super().setUp()
        self.tag = frappe.generate_hash(length=6)
        self.customer = self.make_customer(f"DATED{self.tag}")
        self.person = self.make_person(self.customer, "Dated service reader")
        self.device = self.make_device(self.customer)
        doc = frappe.get_doc("MSP Managed Device", self.device)
        device_holders.hand_over(doc, self.person, on_date=self.day(-60))
        doc.status = "Active"
        doc.save(ignore_permissions=True)
        self.services = {}
        self.assignments = {}
        for scope in ("User", "Device", "Customer"):
            item = self.make_service(f"DATED{scope[0]}{self.tag}", scope=scope)
            self.services[scope] = item
            self.cover_service(self.customer, item)
            outcome = ServiceLifecycleService.activate(
                customer=self.customer, service_item=item, target_scope=scope,
                client_user=self.person if scope == "User" else None,
                managed_device=self.device if scope == "Device" else None,
                effective_date=self.day(-30),
            )
            name = self.track("MSP Service Assignment", outcome["name"])
            self.assignments[scope] = name
            ServiceLifecycleService.suspend(assignment=name, effective_date=self.day(-10))
            ServiceLifecycleService.resume(assignment=name, effective_date=self.day(5))
        frappe.db.commit()

    def day(self, offset):
        return frappe.utils.add_days(frappe.utils.today(), offset)

    def assert_suspended(self, row):
        self.assertEqual(row["operational_status"], "Suspended")
        self.assertEqual(row["billing_status"], "On Hold")
        self.assertEqual(row["recorded_operational_status"], "Active")
        self.assertTrue(row["dated_change"])
        self.assertEqual(row["scheduled_changes"], [
            {"action": "resume", "effective_date": str(self.day(5)), "status": "Active"}
        ])

    def test_person_device_and_customer_details_share_the_same_state(self):
        reading = User360Service.get_user(self.person)
        for row in reading["services"]:
            self.assert_suspended(row)
            self.assertEqual(row["allowed_actions"], [])
        self.assertEqual(reading["summary"]["active_personal_services"], 0)
        self.assertEqual(reading["summary"]["active_device_services"], 0)
        self.assert_suspended(DeviceService.read_device(self.device)["services"][0])
        self.assert_suspended(PortalService.get_device_detail(self.device)["services"][0])
        self.assert_suspended(ServiceAvailabilityService.read_customer(self.customer)["current"][0])
        # Reading the present never changes the recorded decision or its pause interval.
        for name in self.assignments.values():
            doc = frappe.get_doc("MSP Service Assignment", name)
            self.assertEqual((doc.operational_status, doc.billing_status), ("Active", "Billable"))
            self.assertEqual(str(doc.suspension_log[0].resumed_on), str(self.day(5)))

    def test_user_and_device_list_counts_do_not_call_a_future_resume_active(self):
        person = next(row for row in UserService.list_users(customer=self.customer)["rows"] if row.name == self.person)
        self.assertEqual((person.active_services, person.suspended_services), (0, 2))
        device = DeviceService.list_devices(customer=self.customer)["rows"][0]
        self.assertEqual(device.active_services, 0)
        portal_people = PortalService.list_client_users(customer=self.customer)["rows"]
        self.assertEqual(portal_people[0]["active_services"], 0)
        self.assertEqual(portal_people[0]["suspended_services"], 2)
        self.assertEqual(PortalService.list_devices(customer=self.customer)["rows"][0]["active_services"], 0)

    def test_service_filters_totals_and_portfolio_counts_use_the_dated_state(self):
        for reader in (PortalService.list_service_assignments, PortalService.list_service_rows):
            with self.subTest(reader=reader.__name__):
                result = reader(customer=self.customer, status="Suspended", page_length=2)
                self.assertEqual(result["total"], 3)
                self.assertTrue(result["has_more"])
                self.assertEqual(len(result["rows"]), 2)
                for row in result["rows"]:
                    self.assert_suspended(row)
                self.assertEqual(reader(customer=self.customer, status="Active")["total"], 0)
        for row in PortalService.service_portfolio(self.customer)["rows"]:
            self.assertEqual((row["active"], row["suspended"]), (0, 1))
        self.assertEqual(PortalService._count_kpi("active_services", self.customer), 0)
        self.assertEqual(PortalService.list_kpi_rows("active_services", self.customer)["total"], 0)

    def test_customer_catalogue_and_dashboard_billable_counts_use_today(self):
        customer = next(row for row in ContractService.list_contracts() if row.customer == self.customer)
        self.assertEqual(customer.billable_assignments, 0)
        for item in self.services.values():
            card = CatalogueService.get_service(item)
            customer_row = next(row for row in card["customers"] if row.customer == self.customer)
            self.assertEqual(customer_row.billable_assignments, 0)
        labels = {frappe.db.get_value("Item", item, "item_name") for item in self.services.values()}
        rows = [row for row in DashboardService._portfolio()["by_service"] if row.service in labels]
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row.billable == 0 for row in rows))

    def test_resume_day_recomputes_read_state_without_rewriting_history(self):
        day = str(self.day(5))
        with patch("frappe.utils.today", return_value=day):
            result = PortalService.list_service_assignments(customer=self.customer, status="Active")
            self.assertEqual(result["total"], 3)
            for row in result["rows"]:
                self.assertEqual(row["billing_status"], "Billable")
                self.assertFalse(row["dated_change"])
                self.assertEqual(row["scheduled_changes"], [])

    def test_pending_resume_refuses_duplicate_requests_and_out_of_order_lifecycle_writes(self):
        name = self.assignments["User"]
        row = frappe._dict(idx=1, action="Suspend", source_service_assignment=name,
                           target_scope="User", client_user=self.person,
                           requested_service=self.services["User"])
        with self.assertRaisesRegex(frappe.ValidationError, "scheduled change"):
            request_intents.validate_action_against_state(frappe._dict(customer=self.customer), row)
        with self.assertRaisesRegex(ValidationError, "scheduled change"):
            ServiceLifecycleService.suspend(assignment=name, effective_date=frappe.utils.today())
        self.assertEqual(len(frappe.get_doc("MSP Service Assignment", name).suspension_log), 1)
        # An explicit chronological staff sequence remains valid after the scheduled resume.
        ServiceLifecycleService.suspend(assignment=name, effective_date=self.day(8))
        self.assertEqual(len(frappe.get_doc("MSP Service Assignment", name).suspension_log), 2)
