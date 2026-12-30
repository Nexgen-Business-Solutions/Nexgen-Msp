"""Bench-only security regressions: real permission hooks and persisted references.

Run only on a disposable Frappe/ERPNext site with email capture enabled.
"""

import importlib
from unittest.mock import patch

import frappe
from frappe import client
from frappe.handler import is_valid_http_method

from nexgen_msp.api.internal.services.authority_service import AuthorityService
from nexgen_msp.api.internal.services.team_service import TeamService
from nexgen_msp.api.excel_import.services.excel_import_service import ExcelImportService
from nexgen_msp.utils import access, approval, permissions
from nexgen_msp.utils.errors import ValidationError

from .base import MSPTestCase
from .security_endpoint_cases import MUTATIONS
from .test_access_guards import RequestContextMixin


class TestMutationHttpMethods(RequestContextMixin, MSPTestCase):
    def test_framework_rejects_safe_verbs_before_calling_a_mutation(self):
        """Exercise Frappe's dispatch validator, not a copied model of its methods."""
        customer = self.make_customer()
        manager = self.make_account("customer", "MSP Customer Manager", customer, suffix="http-customer")
        for user in ("Administrator", manager):
            frappe.set_user(user)
            try:
                for area, names in MUTATIONS.items():
                    module = importlib.import_module(f"nexgen_msp.api.{area}.endpoints.v1")
                    for name in names:
                        endpoint = getattr(module, name)
                        self.assertEqual(frappe.allowed_http_methods_for_whitelisted_func[endpoint], ["POST"])
                        for verb in ("GET", "HEAD", "QUERY"):
                            with self.subTest(user=user, endpoint=name, method=verb):
                                self.at(f"/api/method/{endpoint.__module__}.{name}", method=verb)
                                with self.assertRaises(frappe.PermissionError):
                                    is_valid_http_method(endpoint)
                        self.at("/api/method/test", method="POST")
                        is_valid_http_method(endpoint)
            finally:
                frappe.set_user("Administrator")


class TestTenantGenericApi(MSPTestCase):
    def test_customer_site_and_department_are_closed_under_every_membership_shape(self):
        mine = self.make_customer("Raw A")
        other = self.make_customer("Raw B")
        site = frappe.get_doc({"doctype": "MSP Customer Site", "customer": other,
                               "site_name": f"ZZTEST {frappe.generate_hash(length=6)}"}).insert(ignore_permissions=True)
        department = frappe.get_doc({"doctype": "MSP Department", "customer": other,
                                     "department_name": f"ZZTEST Private {frappe.generate_hash(length=6)}"}).insert(ignore_permissions=True)
        self.track(site.doctype, site.name)
        self.track(department.doctype, department.name)
        frappe.db.commit()
        for role in permissions.CUSTOMER_ROLES:
            account = self.make_account("customer", role, mine, suffix=frappe.generate_hash(length=8))
            for membership in ("valid", "missing_permission", "missing_contact", "mismatch"):
                TeamService.resolve_access_references(email=account, customers=[mine])
                if membership in ("missing_permission", "mismatch"):
                    permissions.remove_customer_permission(account)
                if membership == "missing_contact":
                    for name in frappe.get_all("Contact", filters={"user": account}, pluck="name"):
                        doc = frappe.get_doc("Contact", name)
                        doc.links = [row for row in doc.links if row.link_doctype != "Customer"]
                        doc.save(ignore_permissions=True)
                if membership == "mismatch":
                    permissions.add_customer_permission(account, other)
                frappe.db.commit()
                frappe.clear_cache(user=account)
                frappe.set_user(account)
                try:
                    for doc in (site, department):
                        with self.subTest(role=role, membership=membership, doctype=doc.doctype):
                            try:
                                rows = client.get_list(doc.doctype, filters={"name": doc.name})
                            except frappe.PermissionError:
                                rows = []
                            self.assertEqual(rows, [])
                            with self.assertRaises(frappe.PermissionError):
                                client.get(doc.doctype, doc.name)
                            with self.assertRaises(frappe.PermissionError):
                                client.set_value(doc.doctype, doc.name, "customer", mine)
                            with self.assertRaises(frappe.PermissionError):
                                client.delete(doc.doctype, doc.name)
                            values = {"doctype": doc.doctype, "customer": mine,
                                      "site_name": "ZZTEST denied", "department_name": "ZZTEST denied"}
                            with self.assertRaises(frappe.PermissionError):
                                client.insert(values)
                finally:
                    frappe.set_user("Administrator")
                self.assertEqual(frappe.db.get_value(site.doctype, site.name, "customer"), other)
                self.assertEqual(frappe.db.get_value(department.doctype, department.name, "customer"), other)


class TestDurableMembershipRevocation(MSPTestCase):
    def test_revocation_survives_reads_contact_saves_and_repeated_maintenance(self):
        customer = self.make_customer()
        user = self.make_account("customer", "MSP Customer Manager", customer, suffix="durable-revoke")
        permissions.remove_customer_permission(user)
        frappe.db.commit()
        for _ in range(2):
            TeamService.get_member(user)
            for contact in frappe.get_all("Contact", filters={"user": user}, pluck="name"):
                frappe.get_doc("Contact", contact).save(ignore_permissions=True)
            permissions.reconcile_all_customer_permissions()
            frappe.db.commit()
            frappe.clear_cache(user=user)
            self.assertEqual(permissions.customer_permissions_of(user), set())
            self.assertEqual(access.allowed_customers(user), [])

    def test_explicit_revoke_clears_both_references_and_keeps_the_account(self):
        customer = self.make_customer()
        user = self.make_account("customer", "MSP Customer Operator", customer, suffix="revoke-both")
        for _ in range(2):
            TeamService.resolve_access_references(email=user, customers=[])
            permissions.reconcile_all_customer_permissions()
            self.assertTrue(frappe.db.exists("User", user))
            self.assertEqual(permissions.customers_from_contacts(user), set())
            self.assertEqual(permissions.customer_permissions_of(user), set())
            self.assertEqual(access.allowed_customers(user), [])


class TestRightsForSeveralCompanies(MSPTestCase):
    def test_each_relationship_and_its_dates_remain_independent(self):
        first = self.make_customer("Rights A")
        second = self.make_customer("Rights B")
        user = self.make_account("customer", "MSP Customer Operator", first, suffix="rights-both")
        TeamService.resolve_access_references(email=user, customers=[first, second])
        self.track(approval.AUTHORITY, first)
        self.track(approval.AUTHORITY, second)
        AuthorityService.save_authority(first, approvers=[{"user": user, "can_submit": 1}])
        AuthorityService.save_authority(second, approvers=[{"user": user, "can_approve": 1,
            "status": "Inactive", "effective_from": "2030-01-01", "effective_to": "2030-12-31"}])
        selection = AuthorityService.get_account_rights(user)
        self.assertIsNone(selection["customer"])
        self.assertEqual(selection["customers"], sorted([first, second]))
        with self.assertRaises(ValidationError):
            AuthorityService.set_account_rights(user, {"can_submit": 1})
        with self.assertRaises(ValidationError):
            AuthorityService.set_account_rights(user, {"can_submit": 1}, customer="not-a-member")
        before = AuthorityService.get_account_rights(user, customer=first)
        edited = AuthorityService.set_account_rights(user, {"can_submit": 1, "can_approve": 1}, customer=second)
        self.assertEqual(AuthorityService.get_account_rights(user, customer=first), before)
        self.assertEqual(edited["status"], "Inactive")
        self.assertEqual(str(edited["effective_from"]), "2030-01-01")
        self.assertEqual(str(edited["effective_to"]), "2030-12-31")
        self.assertFalse(edited["deciding"])
        AuthorityService.set_account_rights(user, {}, customer=second)
        self.assertFalse(AuthorityService.get_account_rights(user, customer=second)["named"])
        self.assertTrue(frappe.db.exists("User", user))


class TestPrivateImportFileAuthorization(MSPTestCase):
    def test_msp_admin_must_have_file_read_permission_before_path_resolution(self):
        admin = self.make_account("internal", "MSP System Admin", suffix="private-import")
        doc = frappe.get_doc({"doctype": "File", "file_name": "synthetic.xlsx", "is_private": 1,
                              "content": "synthetic test content"}).insert(ignore_permissions=True)
        self.track("File", doc.name)
        frappe.db.commit()
        frappe.set_user(admin)
        try:
            self.assertFalse(frappe.has_permission("File", "read", doc=doc))
            with self.assertRaises(frappe.PermissionError):
                ExcelImportService._resolve_path(doc.file_url)
        finally:
            frappe.set_user("Administrator")
        with patch.object(type(doc), "get_full_path", return_value="synthetic-allowed.xlsx") as path:
            self.assertEqual(ExcelImportService._resolve_path(doc.file_url), "synthetic-allowed.xlsx")
            path.assert_called_once()
