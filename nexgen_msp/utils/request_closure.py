"""Record partial fulfilment without pretending that rejection undoes performed work."""

import json

import frappe

from nexgen_msp.utils.errors import ValidationError

PERFORMED = ("Completed", "Awaiting Verification")
FINISHED = ("Completed", "Cancelled")


def work_snapshot(doc, for_update=False):
    # A closure holds the parent lock. Its evidence must use current reads too:
    # an ordinary repeatable-read view can predate the work that held that lock.
    work = frappe.db.sql(
        "select name, status, activity_label, work_type, request_line_name "
        "from `tabMSP Work Order` where request = %(request)s order by creation asc for update",
        {"request": doc.name}, as_dict=True,
    ) if for_update else frappe.get_all(
        "MSP Work Order", filters={"request": doc.name},
        fields=["name", "status", "activity_label", "work_type", "request_line_name"],
        order_by="creation asc",
    )

    def describe(row):
        return {"name": row.name, "label": row.activity_label or row.work_type or row.name, "status": row.status}

    performed = [describe(row) for row in work if row.status in PERFORMED]
    remaining = [describe(row) for row in work if row.status not in FINISHED]
    represented = {row.request_line_name for row in work if row.request_line_name}
    for line in doc.get("lines") or []:
        if line.line_status == "Approved" and line.name not in represented:
            remaining.append({
                "name": line.name, "label": line.get("operation_code") or f"Request line {line.idx}",
                "status": "Not executed",
            })
    prepared = []
    for doctype, field in (("MSP Requested Client User", "full_name"), ("MSP Requested Device", "display_label")):
        rows = frappe.db.sql(
            f"select name, status, `{field}` from `tab{doctype}` "
            "where request = %(request)s and status = 'Resolved' order by name for update",
            {"request": doc.name}, as_dict=True,
        ) if for_update else frappe.get_all(
            doctype, filters={"request": doc.name, "status": "Resolved"}, fields=["name", "status", field]
        )
        for row in rows:
            prepared.append({"name": row.name, "label": row.get(field) or row.name, "status": row.status})
    return {"performed_work": performed, "prepared_entities": prepared, "remaining_work": remaining}


def prepare_closure(doc, reason, disposition=None, owner=None):
    snapshot = work_snapshot(doc, for_update=True)
    if not (snapshot["performed_work"] or snapshot["prepared_entities"]):
        return None
    disposition = (disposition or "").strip()
    if snapshot["remaining_work"] and not disposition:
        raise ValidationError(
            "Some work was already performed. Explain what will happen to the remaining work before closing.",
            "PARTIAL_CLOSURE_DISPOSITION_REQUIRED",
        )
    assigned = (owner or frappe.session.user).strip() if snapshot["remaining_work"] else None
    if assigned:
        roles = set(frappe.get_roles(assigned))
        if not frappe.db.get_value("User", assigned, "enabled") or not (
            assigned == "Administrator" or roles.intersection({"MSP System Admin", "MSP Technician"})
        ):
            raise ValidationError("The follow-up owner must be an enabled MSP staff account.", "VALIDATION_ERROR")
        if assigned != frappe.session.user and frappe.session.user != "Administrator" and (
            "MSP System Admin" not in frappe.get_roles(frappe.session.user)
        ):
            raise ValidationError("Only an MSP administrator can assign follow-up to another staff member.", "PERMISSION_DENIED", 403)
    return {
        **snapshot, "recorded_at": frappe.utils.now(), "recorded_by": frappe.session.user,
        "reason": reason,
        "remaining_work_disposition": disposition or "All performed work retained; no unfinished work recorded.",
        "follow_up_owner": assigned,
        "follow_up_owner_name": frappe.db.get_value("User", assigned, "full_name") if assigned else None,
        "rolled_back": False, "legacy": False,
    }


def read_closure(doc, public=False):
    """Explain old records from existing evidence, without rewriting them on a read."""
    if doc.status not in ("Rejected", "Cancelled"):
        return None
    raw = doc.get("closure_summary_json")
    try:
        summary = json.loads(raw) if raw else None
    except (TypeError, ValueError):
        summary = None
    if not isinstance(summary, dict):
        snapshot = work_snapshot(doc)
        if not (snapshot["performed_work"] or snapshot["prepared_entities"]):
            return None
        summary = {
            **snapshot, "rolled_back": False, "legacy": True,
            "remaining_work_disposition": None, "follow_up_owner_name": None,
        }
    if public:
        summary = {key: value for key, value in summary.items() if key not in ("recorded_by", "follow_up_owner")}
    return summary
