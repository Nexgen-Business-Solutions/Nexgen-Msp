import frappe

from nexgen_msp.api.core.services.session_service import SessionService
from nexgen_msp.utils.wrapper_error_decorator import handle_errors


# open to a signed-out caller on purpose: a device with no session has to be told so in a
# plain answer, not refused — a refusal is what the application cannot tell from a fault.
# A guest gets nothing but "not signed in".
@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
@handle_errors
def get_session_context():
    return SessionService.get_session_context()


@frappe.whitelist(allow_guest=True, methods=["GET", "POST"])
@handle_errors
def get_csrf_token():
    """The token the current session expects on a write.

    The page carries one from the moment it was served, and a session that is renewed or
    replaced leaves it stale — every write then fails with Frappe's bare "Invalid Request".
    The client fetches this and tries once more rather than showing that to anyone.

    Open to a signed-out caller on purpose: the login page goes stale the same way, and
    this only ever hands back the token of the session already asking — the same value its
    own page was served with.
    """
    return {
        "csrf_token": frappe.session.data.csrf_token,
        "authenticated": frappe.session.user not in (None, "Guest"),
    }
