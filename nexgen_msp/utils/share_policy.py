"""Explicit document shares must not override MSP's mandatory access boundaries.

Frappe grants DocShare permissions after both document and query permission hooks.
The MSP workspace therefore uses roles and customer permissions, never a DocShare,
for these records. Existing permission data is inventoried for review, not revoked.
"""

import json
from collections import Counter

import frappe

PROTECTED_DOCTYPES = frozenset(
	{
		"MSP Approval Authority",
		"MSP Billing Run",
		"MSP Client User",
		"MSP Contract",
		"MSP Customer Profile",
		"MSP Customer Site",
		"MSP Department",
		"MSP Managed Device",
		"MSP Request",
		"MSP Request Comment",
		"MSP Requested Client User",
		"MSP Requested Device",
		"MSP Service Assignment",
		"MSP Work Order",
	}
)
RIGHTS = ("read", "write", "share", "submit")
REVIEW_CODE = "MSP_DOCSHARES_REQUIRE_REVIEW"


def _incompatible(doc):
	return doc.get("share_doctype") in PROTECTED_DOCTYPES and (
		frappe.utils.cint(doc.get("everyone")) or doc.get("user") != "Administrator"
	)


def validate_share(doc, method=None):
	"""Refuse new/continued grants while allowing an explicit complete revocation."""
	if not _incompatible(doc):
		return
	if not doc.is_new():
		from frappe.core.doctype.permission_type.permission_type import get_doctype_ptype_map

		rights = (*RIGHTS, *get_doctype_ptype_map().get(doc.share_doctype, []))
		if not any(frappe.utils.cint(doc.get(right)) for right in rights):
			# Frappe's set_permission(read=0) saves the zeroed record before deleting it.
			# Custom permission flags must also be gone before allowing this revocation.
			return
	raise frappe.PermissionError(
		"MSP records cannot be granted through document sharing. "
		"Manage MSP access through roles and customer permissions."
	)


def _incompatible_shares():
	rows = frappe.get_all(
		"DocShare",
		filters={"share_doctype": ("in", sorted(PROTECTED_DOCTYPES))},
		fields=["name", "share_doctype", "share_name", "user", "everyone", *RIGHTS, "owner", "creation"],
		order_by="share_doctype asc, name asc",
	)
	return [row for row in rows if _incompatible(row)]


def _summary(rows):
	return {
		"ready": not rows,
		"code": REVIEW_CODE if rows else None,
		"incompatible_count": len(rows),
		"by_doctype": dict(sorted(Counter(row.share_doctype for row in rows).items())),
		"inventory_method": "nexgen_msp.utils.share_policy.inventory",
	}


def preflight():
	"""Read-only readiness metadata without private record names or account identities."""
	return _summary(_incompatible_shares())


def inventory():
	"""Administrator-only upgrade evidence for a separately reviewed remediation plan."""
	if frappe.session.user != "Administrator":
		raise frappe.PermissionError("Only the framework Administrator can inspect MSP share identities.")
	rows = _incompatible_shares()
	return {**_summary(rows), "shares": [dict(row) for row in rows]}


def assert_ready():
	"""Block release activation until incompatible legacy grants have been reviewed."""
	state = preflight()
	if not state["ready"]:
		frappe.log_error(
			title="MSP document shares require review", message=json.dumps(state, sort_keys=True)
		)
		raise frappe.ValidationError(
			"MSP release is blocked by existing document shares that bypass required access checks. "
			"Run the Administrator-only share inventory and review a remediation plan before activation."
		)
	return state
