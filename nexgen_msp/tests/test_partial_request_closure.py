"""Real database closure of a request with performed and unfinished operations."""

import frappe

from nexgen_msp.api.internal.services.request_execution_service import RequestExecutionService
from nexgen_msp.api.internal.services.request_service import RequestService
from nexgen_msp.api.portal.services.portal_service import PortalService
from nexgen_msp.utils.errors import ValidationError

from .test_request_execution import ExecutionCase, WORK_ORDER


class TestPartialClosure(ExecutionCase):
    def test_completed_work_is_preserved_and_remaining_work_has_an_owner(self):
        first, second = self.offering("CLOSEA"), self.offering("CLOSEB")
        request = self.approved(self.line(first), self.line(second))
        orders = frappe.get_all(WORK_ORDER, filters={"request": request}, fields=["name", "service_item"])
        done = next(row.name for row in orders if row.service_item == first)
        remaining = next(row.name for row in orders if row.service_item == second)
        self.tech_does(lambda: RequestExecutionService.execute_service_action(work_order=done))
        with self.assertRaises(ValidationError):
            self.tech_does(lambda: RequestService.run_action(name=request, action="reject", reason="Vendor blocked"))
        self.assertNotEqual(frappe.db.get_value("MSP Request", request, "status"), "Rejected")
        result = self.tech_does(lambda: RequestService.run_action(
            name=request, action="reject", reason="Vendor blocked",
            remaining_work_disposition="Contact vendor and open a follow-up for the remaining action.",
        ))
        closure = result["closure_summary"]
        self.assertFalse(closure["rolled_back"])
        self.assertIn(done, [row["name"] for row in closure["performed_work"]])
        self.assertIn(remaining, [row["name"] for row in closure["remaining_work"]])
        self.assertEqual(closure["follow_up_owner"], self.tech)
        with self.assertRaises(ValidationError):
            self.tech_does(lambda: RequestExecutionService.execute_service_action(work_order=remaining))
        customer_view = self.as_user(self.asker, lambda: PortalService.get_request(request))
        self.assertIsNotNone(customer_view["closure_summary"])
        self.assertNotIn("recorded_by", customer_view["closure_summary"])
        self.sweep(request)
