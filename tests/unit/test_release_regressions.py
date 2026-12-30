"""Execute release guards with recorded framework boundaries, without a Frappe site.

These tests prove error handling and physical-schema comparison, not migration or
permission integration. The Server CI job supplies the real database checks.
"""

import importlib
import sys
import types
import unittest
from unittest.mock import Mock, patch


class ReleaseGuardTests(unittest.TestCase):
    def setUp(self):
        self.modules = patch.dict(sys.modules)
        self.modules.start()
        self.addCleanup(self.modules.stop)
        for name in list(sys.modules):
            if name == "frappe" or name.startswith(("frappe.", "nexgen_msp.")):
                sys.modules.pop(name)
        self.frappe = types.ModuleType("frappe")
        self.frappe._ = lambda value: value
        self.frappe.PermissionError = type("PermissionError", (Exception,), {})
        self.frappe.AuthenticationError = type("AuthenticationError", (Exception,), {})
        self.frappe.ValidationError = type("ValidationError", (Exception,), {})
        self.frappe.local = types.SimpleNamespace(site="test.invalid", response={})
        self.frappe.db = types.SimpleNamespace(rollback=Mock(), get_table_columns=Mock())
        self.frappe.db.TableMissingError = type("TableMissingError", (Exception,), {})
        self.frappe.client_cache = types.SimpleNamespace(delete_value=Mock())
        self.frappe.get_all = Mock(return_value=[])
        self.frappe.get_traceback = Mock(return_value="Synthetic server traceback")
        self.frappe.log_error = Mock()
        sys.modules["frappe"] = self.frappe
        self.schema = importlib.import_module("nexgen_msp.utils.schema_health")

    def test_matching_version_does_not_hide_missing_physical_column(self):
        manifest = {"tables": {"MSP Request": ["name", "required_by"]}, "single_fields": {}}
        self.frappe.db.get_table_columns.return_value = ["name"]
        with patch.object(self.schema, "required_schema", return_value=manifest):
            result = self.schema.check_schema()
        self.assertFalse(result["ready"])
        self.assertEqual(result["missing_columns"], {"MSP Request": ["required_by"]})

    def test_missing_physical_table_is_not_a_healthy_schema(self):
        manifest = {"tables": {"MSP Request": ["name"]}, "single_fields": {}}
        self.frappe.db.get_table_columns.side_effect = self.frappe.db.TableMissingError()
        with patch.object(self.schema, "required_schema", return_value=manifest):
            result = self.schema.check_schema()
        self.assertFalse(result["ready"])
        self.assertEqual(result["missing_tables"], ["MSP Request"])

    def test_schema_matches_physical_columns(self):
        manifest = {"tables": {"MSP Request": ["name", "required_by"]}, "single_fields": {}}
        self.frappe.db.get_table_columns.return_value = ["name", "required_by", "extra_custom_field"]
        with patch.object(self.schema, "required_schema", return_value=manifest):
            self.assertTrue(self.schema.check_schema()["ready"])

    def test_unexpected_error_is_sanitized_and_has_log_reference(self):
        wrapper = importlib.import_module("nexgen_msp.utils.wrapper_error_decorator")

        @wrapper.handle_errors
        def endpoint():
            raise RuntimeError("Unknown column secret_column in SELECT private_table")

        with patch.object(self.schema, "warning", return_value=None):
            result = endpoint()
        self.assertEqual(result["code"], "INTERNAL_ERROR")
        self.assertNotIn("secret_column", result["error"])
        self.assertNotIn("private_table", result["error"])
        self.assertRegex(result["reference"], r"^[a-f0-9]{12}$")
        self.assertIn(result["reference"], result["error"])
        self.assertIn(result["reference"], str(self.frappe.log_error.call_args))
        self.frappe.db.rollback.assert_called_once()

    def test_diagnostic_failure_cannot_replace_original_error(self):
        wrapper = importlib.import_module("nexgen_msp.utils.wrapper_error_decorator")

        @wrapper.handle_errors
        def endpoint():
            raise RuntimeError("private database detail")

        with patch.object(self.schema, "warning", side_effect=RuntimeError("database offline")):
            result = endpoint()
        self.assertEqual(result["code"], "INTERNAL_ERROR")
        self.assertNotIn("database", result["error"])

    def test_schema_diagnostic_details_are_not_returned_to_customer(self):
        wrapper = importlib.import_module("nexgen_msp.utils.wrapper_error_decorator")

        @wrapper.handle_errors
        def endpoint():
            raise RuntimeError("missing table")

        with patch.object(self.schema, "warning", return_value="Private table and site details"):
            result = endpoint()
        self.assertEqual(result["code"], "SCHEMA_BEHIND")
        self.assertNotIn("Private", result["error"])
        self.assertIn("administrator", result["error"])


if __name__ == "__main__":
    unittest.main()
