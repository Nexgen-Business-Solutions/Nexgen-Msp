"""Execute release guards with recorded framework boundaries, without a Frappe site.

These tests prove error handling and physical-schema comparison, not migration or
permission integration. The Server CI job supplies the real database checks.
"""

import importlib
import hashlib
import json
from pathlib import Path
import sys
import subprocess
import tempfile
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

    def test_billing_contact_is_part_of_required_schema_and_fresh_install_fixtures(self):
        self.assertIn('msp_billing_contact', self.schema.required_schema()['tables']['Customer'])
        fixture = json.loads((self.schema.APP_ROOT / 'fixtures' / 'custom_field.json').read_text())
        contact = [row for row in fixture if row['dt'] == 'Customer' and row['fieldname'] == 'msp_billing_contact']
        self.assertEqual(len(contact), 1)
        self.assertEqual(contact[0]['fieldtype'], 'Link')
        self.assertEqual(contact[0]['options'], 'Contact')

    def _release_fixture(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        build = root / 'nexgen_msp' / 'public' / 'frontend'
        build.mkdir(parents=True)
        (build / 'assets').mkdir()
        template = root / 'nexgen_msp' / 'www' / 'msp.html'
        template.parent.mkdir()
        html = b'<script type="module" src="/assets/nexgen_msp/frontend/assets/index-test.js"></script>'
        (build / 'index.html').write_bytes(html)
        (build / 'assets' / 'index-test.js').write_bytes(b'window.test = true;')
        template.write_bytes(html)
        manifest = {
            'manifest_version': 1, 'git_sha': 'candidate-sha', 'dirty': False,
            'artifacts': {name: hashlib.sha256((build / name).read_bytes()).hexdigest()
                          for name in ('index.html', 'assets/index-test.js')},
        }
        (build / 'release.json').write_text(json.dumps(manifest))
        release = importlib.import_module('nexgen_msp.utils.release_info')
        self.enterContext(patch.object(release, 'ROOT', root))
        self.enterContext(patch.object(release, '_git', side_effect=lambda *args: 'candidate-sha' if args[0] == 'rev-parse' else ''))
        self.enterContext(patch.object(release, 'check_schema', return_value={'ready': True}))
        return release, build, template, manifest

    def test_release_requires_the_served_template_and_matching_artifacts(self):
        release, _, _, _ = self._release_fixture()
        self.assertTrue(release.release_info()['ready'])

    def test_untracked_source_prevents_clean_release_identity(self):
        release, build, _, manifest = self._release_fixture()
        root = build.parents[2]
        subprocess.run(['git', 'init', '-q', str(root)], check=True)
        (root / '.gitignore').write_text('nexgen_msp/public/frontend/\nnexgen_msp/www/msp.html\n')
        subprocess.run(['git', '-C', str(root), 'add', '.gitignore'], check=True)
        subprocess.run(['git', '-C', str(root), '-c', 'user.name=MSP test', '-c', 'user.email=msp-test@example.invalid', 'commit', '-qm', 'Fixture'], check=True)
        manifest['git_sha'] = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
        (build / 'release.json').write_text(json.dumps(manifest))
        def actual_git(*args):
            return subprocess.check_output(['git', *args], cwd=root, text=True).strip()
        with patch.object(release, '_git', side_effect=actual_git):
            self.assertTrue(release.release_info()['ready'])
            (root / 'untracked_application.py').write_text('VALUE = 1\n')
            result = release.release_info()
            self.assertTrue(result['backend']['dirty'])
            self.assertFalse(result['ready'])

    def test_matching_sha_manifest_alone_is_not_a_usable_release(self):
        release, build, template, _ = self._release_fixture()
        (build / 'index.html').unlink()
        (build / 'assets' / 'index-test.js').unlink()
        template.unlink()
        self.assertFalse(release.release_info()['ready'])

    def test_missing_javascript_is_not_a_usable_release(self):
        release, build, _, _ = self._release_fixture()
        (build / 'assets' / 'index-test.js').unlink()
        self.assertFalse(release.release_info()['ready'])

    def test_changed_bundle_is_not_a_usable_release(self):
        release, build, _, _ = self._release_fixture()
        (build / 'assets' / 'index-test.js').write_text('old or incomplete bundle')
        self.assertFalse(release.release_info()['ready'])

    def test_stale_served_template_is_not_a_usable_release(self):
        release, _, template, _ = self._release_fixture()
        template.write_text('<script src="old.js"></script>')
        self.assertFalse(release.release_info()['ready'])

    def test_unversioned_artifact_manifest_is_not_accepted(self):
        release, build, _, manifest = self._release_fixture()
        manifest.pop('artifacts')
        (build / 'release.json').write_text(json.dumps(manifest))
        self.assertFalse(release.release_info()['ready'])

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
