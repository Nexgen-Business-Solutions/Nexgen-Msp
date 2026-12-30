"""Partial closure must preserve performed work and name the remaining disposition."""

import importlib
import sys
import types
import unittest
from unittest.mock import Mock, patch


class Row(dict):
    def __getattr__(self, key):
        return self.get(key)


class PartialClosureTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(sys.modules)
        self.environment.start()
        self.addCleanup(self.environment.stop)
        for name in list(sys.modules):
            if name == "frappe" or name.startswith(("frappe.", "nexgen_msp.")):
                sys.modules.pop(name)
        self.frappe = types.ModuleType("frappe")
        self.frappe.session = Row(user="technician@example.invalid")
        self.frappe.utils = types.SimpleNamespace(now=lambda: "2026-12-30 12:00:00")
        self.frappe.db = types.SimpleNamespace(get_value=Mock(return_value=1))
        self.frappe.get_roles = Mock(return_value=["MSP Technician"])
        self.rows = [
            Row(name="WORK-1", status="Completed", activity_label="Install service", request_line_name="LINE-1"),
            Row(name="WORK-2", status="Blocked", activity_label="Suspend service", request_line_name="LINE-2"),
        ]
        self.frappe.get_all = lambda doctype, **kwargs: self.rows if doctype == "MSP Work Order" else []
        self.frappe.db.sql = lambda sql, *args, **kwargs: self.frappe.get_all(
            next(doctype for doctype in ("MSP Work Order", "MSP Requested Client User", "MSP Requested Device") if f"tab{doctype}" in sql)
        )
        sys.modules["frappe"] = self.frappe
        self.service = importlib.import_module("nexgen_msp.utils.request_closure")
        self.doc = Row(name="REQUEST-1", status="In Progress", lines=[])

    def test_partial_closure_requires_remaining_action_disposition(self):
        with self.assertRaisesRegex(Exception, "remaining work"):
            self.service.prepare_closure(self.doc, reason="Cannot continue")

    def test_partial_closure_retains_both_performed_and_unfinished_work(self):
        result = self.service.prepare_closure(
            self.doc, reason="Cannot continue", disposition="Open follow-up with vendor"
        )
        self.assertEqual([row["name"] for row in result["performed_work"]], ["WORK-1"])
        self.assertEqual([row["name"] for row in result["remaining_work"]], ["WORK-2"])
        self.assertEqual(result["follow_up_owner"], self.frappe.session.user)
        self.assertEqual(result["remaining_work_disposition"], "Open follow-up with vendor")
        self.assertFalse(result["rolled_back"])
        self.assertEqual(self.rows[0].status, "Completed")

    def test_follow_up_owner_must_be_enabled_msp_staff(self):
        self.frappe.get_roles.return_value = ["MSP Customer Manager"]
        with self.assertRaisesRegex(Exception, "staff"):
            self.service.prepare_closure(
                self.doc, reason="Cannot continue", disposition="Follow up", owner="customer@example.invalid"
            )

    def test_plain_rejection_with_no_performed_work_remains_supported(self):
        self.rows = []
        self.assertIsNone(self.service.prepare_closure(self.doc, reason="Not approved"))

    def test_resolved_device_also_counts_as_performed_work(self):
        self.rows = []
        self.frappe.get_all = lambda doctype, **kwargs: (
            [Row(name="DEVICE-REQUEST-1", status="Resolved", display_label="Laptop")]
            if doctype == "MSP Requested Device" else []
        )
        self.doc["lines"] = [Row(name="LINE-1", line_status="Approved", operation_code="service.add")]
        with self.assertRaisesRegex(Exception, "remaining work"):
            self.service.prepare_closure(self.doc, reason="Cannot continue")


if __name__ == "__main__":
    unittest.main()
