from functools import wraps
from uuid import uuid4

import frappe

from nexgen_msp.utils import response, schema_health
from nexgen_msp.utils.errors import NexgenError


def handle_errors(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except NexgenError as e:
            frappe.db.rollback()
            detail = getattr(e, "detail", None)

            return response.error(
                e.message,
                code=e.code,
                fallback_status=getattr(e, "http_status_code", None),
                **({"detail": detail} if detail else {}),
            )
        except frappe.PermissionError as e:
            frappe.db.rollback()
            return response.error(
                str(e) or frappe._("Not permitted"), code="PERMISSION_DENIED", http_status=403
            )
        except frappe.AuthenticationError as e:
            frappe.db.rollback()
            return response.error(
                str(e) or frappe._("Authentication failed"),
                code="AUTHENTICATION_FAILED",
                http_status=401,
            )
        except frappe.ValidationError as e:
            frappe.db.rollback()
            return response.error(
                str(e) or frappe._("Validation error"), code="VALIDATION_ERROR", http_status=400
            )
        except Exception:
            frappe.db.rollback()
            reference = uuid4().hex[:12]
            traceback = frappe.get_traceback()
            # Failed diagnostics must not replace the original failure. Details stay in
            # the server log; customers receive only a support reference and safe message.
            try:
                behind = schema_health.warning()
            except Exception:
                behind = None
            try:
                frappe.log_error(
                    title=f"Nexgen MSP API error [{reference}]",
                    message=traceback + (f"\n\nSchema diagnostic: {behind}" if behind else ""),
                )
            except Exception:
                # Logging can also fail while the database is unavailable.
                pass

            return response.error(
                (
                    "The application needs a database update. Contact your administrator."
                    if behind else
                    "This action could not be completed. Try again or contact your administrator."
                ) + f" Reference: {reference}.",
                code="SCHEMA_BEHIND" if behind else "INTERNAL_ERROR",
                http_status=500,
                reference=reference,
            )

    return wrapper
