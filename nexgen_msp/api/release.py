"""Administrator-only, read-only release diagnostics."""

import frappe

from nexgen_msp.utils import response
from nexgen_msp.utils.release_info import release_info
from nexgen_msp.utils.wrapper_error_decorator import handle_errors


@frappe.whitelist(methods=["GET"])
@handle_errors
def get_release_info():
    if frappe.session.user != "Administrator" and "MSP System Admin" not in frappe.get_roles():
        raise frappe.PermissionError("Only an MSP administrator can inspect release diagnostics.")
    return response.success(release=release_info())
