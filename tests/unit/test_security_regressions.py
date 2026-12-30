"""Run production security rules against recorded framework boundaries.

These tests run without bench. They do not prove database isolation, CSRF middleware,
token-auth hook ordering, delivery, or browser integration; the bench counterparts do.
"""

import ast
import importlib
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[2]

from nexgen_msp.tests.security_endpoint_cases import MUTATIONS


def endpoint_methods(area):
    path = ROOT / "nexgen_msp" / "api" / area / "endpoints" / "v1.py"
    result = {}
    for node in ast.walk(ast.parse(path.read_text())):
        if not isinstance(node, ast.FunctionDef):
            continue
        for decorator in node.decorator_list:
            if (isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)
                    and decorator.func.attr == "whitelist"):
                values = {kw.arg: ast.literal_eval(kw.value) for kw in decorator.keywords}
                result[node.name] = values.get("methods")
    return result


def hook_value(name):
    tree = ast.parse((ROOT / "nexgen_msp" / "hooks.py").read_text())
    return next(ast.literal_eval(node.value) for node in tree.body
                if isinstance(node, ast.Assign) and any(
                    isinstance(target, ast.Name) and target.id == name for target in node.targets))


class TestEndpointMethodInventory(unittest.TestCase):
    def test_mutations_are_post_only_and_reads_still_allow_get(self):
        for area, mutations in MUTATIONS.items():
            methods = endpoint_methods(area)
            self.assertTrue(mutations <= methods.keys(), (area, mutations - methods.keys()))
            for name, allowed in methods.items():
                with self.subTest(area=area, endpoint=name):
                    if name in mutations:
                        self.assertEqual(allowed, ["POST"])
                    else:
                        self.assertIsNotNone(allowed, "Classify every new endpoint deliberately")
                        self.assertIn("GET", allowed)

    def test_every_customer_bearing_document_is_guarded(self):
        doctype_root = ROOT / "nexgen_msp" / "nexgen_msp" / "doctype"
        scoped_links = {"Customer", "MSP Request", "MSP Client User", "MSP Managed Device"}
        tenant_types = set()
        for path in doctype_root.glob("*/*.json"):
            doc = json.loads(path.read_text())
            if not doc.get("istable") and any(
                field.get("fieldtype") == "Link" and field.get("options") in scoped_links
                for field in doc.get("fields", [])
            ):
                tenant_types.add(doc["name"])
        for hook in ("has_permission", "permission_query_conditions"):
            self.assertTrue(tenant_types <= hook_value(hook).keys(),
                            (hook, tenant_types - hook_value(hook).keys()))

    def test_site_and_department_have_no_customer_raw_doc_permissions(self):
        for slug in ("msp_customer_site", "msp_department"):
            path = ROOT / "nexgen_msp" / "nexgen_msp" / "doctype" / slug / (slug + ".json")
            doc = json.loads(path.read_text())
            self.assertFalse({"MSP Customer Manager", "MSP Customer Operator"}.intersection(
                row["role"] for row in doc["permissions"]), slug)


class DictRecord(dict):
    __getattr__ = dict.get
    __setattr__ = dict.__setitem__


def drop_module(name):
    module = sys.modules.pop(name, None)
    parent, _, child = name.rpartition(".")
    owner = sys.modules.get(parent)
    if owner and getattr(owner, child, None) is module:
        delattr(owner, child)


class ProductionBoundaryCase(unittest.TestCase):
    def setUp(self):
        self.frappe = types.ModuleType("frappe")
        self.frappe.session = DictRecord(user="admin@example.invalid")
        self.frappe.flags = DictRecord()
        self.frappe.db = Mock()
        self.frappe.db.sql_list.return_value = []
        self.frappe.db.get_all.return_value = []
        self.frappe.get_doc = Mock()
        self.frappe.get_cached_doc = Mock(return_value=None)
        self.frappe.get_all = Mock(return_value=[])
        self.frappe.get_roles = Mock(return_value=["MSP Customer Manager"])
        self.frappe.parse_json = json.loads
        self.frappe._dict = DictRecord
        self.frappe._ = lambda text: text
        self.frappe.PermissionError = PermissionError
        self.frappe.throw = Mock(side_effect=PermissionError)
        self.frappe.utils = types.ModuleType("frappe.utils")
        self.frappe.utils.cint = lambda value: int(value or 0)
        self.frappe.local = DictRecord()
        contract = types.ModuleType("nexgen_msp.api.internal.services.contract_service")
        contract.ContractService = types.SimpleNamespace(_guard_admin=Mock())
        routing = types.ModuleType("werkzeug.routing")
        routing.RequestRedirect = type("RequestRedirect", (Exception,), {})
        self.start_modules = set(sys.modules)
        self.package_attributes = [(module, dict(vars(module))) for name, module in sys.modules.items()
                                   if name.startswith("nexgen_msp") and hasattr(module, "__path__")]
        self.modules = patch.dict(sys.modules, {"frappe": self.frappe,
            "frappe.utils": self.frappe.utils,
            "werkzeug.routing": routing,
            "nexgen_msp.api.internal.services.contract_service": contract})
        self.modules.start()
        # Existing standalone suites may have left imports holding a different double.
        for name in list(sys.modules):
            if name.startswith("nexgen_msp.utils.") or name in (
                "nexgen_msp.api.internal.services.team_service",
                "nexgen_msp.api.internal.services.authority_service",
                "nexgen_msp.api.internal.services.request_comment_service",
            ):
                drop_module(name)
        self.permissions = importlib.import_module("nexgen_msp.utils.permissions")
        self.access = importlib.import_module("nexgen_msp.utils.access")

    def tearDown(self):
        for name in list(sys.modules):
            if name.startswith("nexgen_msp.") and name not in self.start_modules:
                drop_module(name)
        self.modules.stop()
        for module, attributes in self.package_attributes:
            module.__dict__.clear()
            module.__dict__.update(attributes)

    def team(self):
        return importlib.import_module("nexgen_msp.api.internal.services.team_service").TeamService


class TestPermissionMaintenance(ProductionBoundaryCase):
    def test_reconciliation_never_restores_either_revoked_reference(self):
        for contacts, permissions in (({"A"}, set()), (set(), {"A"}), ({"A"}, {"B"})):
            with self.subTest(contacts=contacts, permissions=permissions), \
                 patch.object(self.permissions, "customers_from_contacts", return_value=contacts), \
                 patch.object(self.permissions, "customer_permissions_of", return_value=permissions), \
                 patch.object(self.permissions, "add_customer_permission") as grant, \
                 patch.object(self.permissions, "_declare_on_contact") as declare:
                result = self.permissions.reconcile_customer_permissions("customer@example.invalid")
                grant.assert_not_called()
                declare.assert_not_called()
                self.assertEqual(result["status"], self.permissions.CUSTOMER_REFERENCE_CONFLICT)
                self.assertEqual(result["contact_customers"], sorted(contacts))
                self.assertEqual(result["permission_customers"], sorted(permissions))

    def test_account_read_and_contact_save_remain_diagnostic_after_revocation(self):
        with patch.object(self.permissions, "customers_from_contacts", return_value={"A"}), \
             patch.object(self.permissions, "customer_permissions_of", return_value=set()), \
             patch.object(self.permissions, "add_customer_permission") as grant:
            self.team().access_integrity("customer@example.invalid")
            self.permissions.sync_contact_user_permission(DictRecord(user="customer@example.invalid"))
            grant.assert_not_called()

    def test_repeated_migration_audits_never_grant_or_commit(self):
        self.frappe.logger = Mock()
        with patch.object(self.permissions, "customer_role_accounts", return_value=["customer@example.invalid"]), \
             patch.object(self.permissions, "customers_from_contacts", return_value={"A"}), \
             patch.object(self.permissions, "customer_permissions_of", return_value=set()), \
             patch.object(self.permissions, "add_customer_permission") as grant:
            for _ in range(2):
                result = self.permissions.reconcile_all_customer_permissions()
                self.assertEqual(result, {"healthy": 0, "repaired": 0, "need_review": 1})
            grant.assert_not_called()
            self.frappe.db.commit.assert_not_called()

    def test_routine_migration_does_not_demote_existing_erp_users(self):
        self.frappe.get_all.return_value = ["erp@example.invalid"]
        for roles in (["Accounts Manager", "MSP Customer Manager"], ["Accounts Manager", "MSP Technician"]):
            self.frappe.get_roles.return_value = roles
            self.permissions.keep_technicians_off_desk()
        self.frappe.db.set_value.assert_not_called()
        self.assertNotIn("nexgen_msp.utils.permissions.keep_technicians_off_desk", hook_value("after_migrate"))

    def test_mixed_role_change_preserves_customer_and_unrelated_roles(self):
        user = Mock()
        user.roles = [DictRecord(role=role) for role in (
            "Accounts Manager", "MSP Technician", "MSP Customer Manager")]
        user.set.side_effect = lambda field, value: setattr(user, field, value)
        user.append.side_effect = lambda field, value: getattr(user, field).append(DictRecord(value))
        self.frappe.get_doc.return_value = user
        self.frappe.get_roles.return_value = [row.role for row in user.roles]
        team = self.team()
        with patch.object(team, "list_members", return_value=[]):
            team.set_role("mixed@example.invalid", "MSP System Admin")
        self.assertEqual({row.role for row in user.roles},
                         {"Accounts Manager", "MSP System Admin", "MSP Customer Manager"})

    def test_explicit_revoke_all_removes_both_references_for_mixed_account(self):
        self.frappe.get_roles.return_value = ["MSP Technician", "MSP Customer Manager"]
        team_module = importlib.import_module("nexgen_msp.api.internal.services.team_service")
        team = team_module.TeamService
        self.frappe.get_all.return_value = [DictRecord(name="perm-A", for_value="A")]
        self.frappe.delete_doc = Mock()
        with patch.object(team_module, "_drop_contact_links") as drop, \
             patch.object(team_module.approval, "withdraw_from_elsewhere") as withdraw, \
             patch.object(team, "get_member", return_value={}):
            team.resolve_access_references(email="mixed@example.invalid", customers=[])
        self.frappe.delete_doc.assert_called_once_with("User Permission", "perm-A", ignore_permissions=True)
        drop.assert_called_once_with("mixed@example.invalid", set())
        withdraw.assert_called_once_with("mixed@example.invalid", set())


class TestCompanyOnlyMentions(ProductionBoundaryCase):
    def test_only_linked_enabled_readers_are_eligible(self):
        service = importlib.import_module(
            "nexgen_msp.api.internal.services.request_comment_service").RequestCommentService
        doc = DictRecord(customer="A", requester="revoked@example.invalid", status="Submitted")
        self.frappe.get_all.side_effect = lambda doctype, **kw: (
            ["global-tech@example.invalid"] if doctype == "Has Role"
            else list(kw.get("filters", {}).get("name", ("in", []))[1]))
        with patch.object(service, "_linked_to", return_value={"member@example.invalid", "no-role@example.invalid"}), \
             patch.object(self.access, "is_staff", return_value=False), \
             patch.object(self.access, "customer_memberships", return_value=[]), \
             patch.object(self.access, "can_view_customer_operations", side_effect=lambda customer, user=None: user == "member@example.invalid"):
            self.assertEqual(service._eligible(doc), {"member@example.invalid"})


class TestExplicitAccountCompany(ProductionBoundaryCase):
    def setUp(self):
        super().setUp()
        self.service = importlib.import_module(
            "nexgen_msp.api.internal.services.authority_service").AuthorityService

    def test_multi_company_read_requires_selection_and_lists_all_companies(self):
        with patch.object(self.access, "customer_memberships", return_value=["A", "B"]):
            result = self.service.get_account_rights("customer@example.invalid")
        self.assertIsNone(result["customer"])
        self.assertEqual(result["customers"], ["A", "B"])

    def test_multi_company_write_without_explicit_company_is_refused(self):
        with patch.object(self.access, "customer_memberships", return_value=["A", "B"]), \
             patch.object(self.service, "_authority_for", return_value=Mock(approvers=[])), \
             patch.object(self.service, "get_account_rights", return_value={}), \
             patch("nexgen_msp.utils.approval.warn_admins_of_gaps"):
            with self.assertRaises(self.permissions.ValidationError):
                self.service.set_account_rights("customer@example.invalid", {"can_approve": 1})

    def test_explicit_company_write_leaves_other_matrix_and_dates_alone(self):
        row = DictRecord(user="customer@example.invalid", can_submit=0, can_approve=0,
                         department=None, status="Inactive", effective_from="2030-01-01", effective_to="2030-12-31")
        doc = Mock(approvers=[row])
        with patch.object(self.access, "customer_memberships", return_value=["A", "B"]), \
             patch.object(self.service, "_authority_for", return_value=doc) as matrix, \
             patch.object(self.service, "get_account_rights", return_value={}) as read, \
             patch("nexgen_msp.utils.approval.warn_admins_of_gaps"):
            self.service.set_account_rights("customer@example.invalid", {"can_approve": 1}, customer="B")
        matrix.assert_called_once_with("B")
        read.assert_called_once_with("customer@example.invalid", customer="B")
        self.assertEqual(row.status, "Inactive")
        self.assertEqual(row.effective_from, "2030-01-01")
        self.assertEqual(row.effective_to, "2030-12-31")

    def test_disabled_customer_matrix_is_visible_but_grants_nothing(self):
        row = DictRecord(user="customer@example.invalid", can_submit=1, can_approve=1,
                         status="Active", department=None)
        self.frappe.get_doc.return_value = DictRecord(enabled=0, approvers=[row])
        with patch.object(self.access, "customer_memberships", return_value=["A", "B"]):
            result = self.service.get_account_rights("customer@example.invalid", customer="B")
        self.assertTrue(result["named"])
        self.assertTrue(result["can_approve"])
        self.assertFalse(result["authority_enabled"])
        self.assertFalse(result["deciding"])

    def test_an_unlinked_company_cannot_be_selected(self):
        with patch.object(self.access, "customer_memberships", return_value=["A", "B"]):
            for action in (
                lambda: self.service.get_account_rights("customer@example.invalid", customer="C"),
                lambda: self.service.set_account_rights("customer@example.invalid", {"can_approve": 1}, customer="C"),
            ):
                with self.assertRaises(self.permissions.ValidationError):
                    action()
        self.frappe.db.commit.assert_not_called()


class TestImportFileBoundary(ProductionBoundaryCase):
    def test_file_permission_is_checked_before_path_resolution(self):
        path = ROOT / "nexgen_msp/api/excel_import/services/excel_import_service.py"
        tree = ast.parse(path.read_text())
        function = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == "_resolve_path")
        function.decorator_list = []
        namespace = {"frappe": self.frappe}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), "exec"), namespace)
        doc = Mock()
        doc.check_permission.side_effect = PermissionError("not readable")
        self.frappe.get_doc.return_value = doc
        self.frappe.db.get_value.return_value = "private-ERP-file"
        with self.assertRaises(PermissionError):
            namespace["_resolve_path"]("/private/files/synthetic.xlsx")
        doc.get_full_path.assert_not_called()
        doc.reset_mock()
        doc.check_permission.side_effect = None
        doc.get_full_path.return_value = "owned-import.xlsx"
        self.assertEqual(namespace["_resolve_path"]("/private/files/synthetic.xlsx"), "owned-import.xlsx")
        self.assertEqual([call[0] for call in doc.mock_calls], ["check_permission", "get_full_path"])


class TestMfaScope(ProductionBoundaryCase):
    def test_non_msp_generic_document_integration_keeps_its_own_auth_policy(self):
        gatekeeper = importlib.import_module("nexgen_msp.utils.gatekeeper")
        for path in ("/api/resource/Customer", "/api/v2/document/Sales%20Invoice/INV-TEST"):
            with self.subTest(path=path):
                self.assertFalse(gatekeeper._is_protected_api(path))
        for path in ("/api/resource/MSP%20Request/REQ-TEST", "/api/v2/document/MSP%20Client%20User",
                     "/api/method/nexgen_msp.api.internal.endpoints.v1.list_requests"):
            self.assertTrue(gatekeeper._is_protected_api(path))

    def test_all_owned_doctypes_and_version_one_aliases_stay_gated(self):
        gatekeeper = importlib.import_module("nexgen_msp.utils.gatekeeper")
        for path in (ROOT / "nexgen_msp/nexgen_msp/doctype").glob("*/*.json"):
            doctype = json.loads(path.read_text())["name"].replace(" ", "%20")
            self.assertTrue(gatekeeper._is_protected_api(f"/api/v1/resource/{doctype}"), doctype)
        self.assertTrue(gatekeeper._is_protected_api("/api/v1/method/nexgen_msp.api.internal.endpoints.v1.list_requests"))


if __name__ == "__main__":
    unittest.main()
