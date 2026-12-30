"""What is true of a service assignment across the app, written once."""

# a service that is still on somebody's hands, in whatever stage of its life
OPEN_ASSIGNMENT_STATUSES = ("Pending Setup", "Active", "Suspended")

# where the catalogue says a service may be provided, and so where a period of it may be
# opened. "Both" is the one entry that is not its own name: it means a person or a machine,
# never the company, which is why it cannot be read as "anywhere"
SCOPES_FOR_CATALOGUE = {
    "User": ("User",),
    "Device": ("Device",),
    "Both": ("User", "Device"),
    "Customer": ("Customer",),
}

SCOPE_PHRASE = {
    "User": "per-user",
    "Device": "per-device",
    "Both": "per-user or per-device",
    "Customer": "customer-level",
}


def scopes_allowed_for(item_scope):
    """The assignment scopes a catalogue entry permits, or None when it restricts nothing.

    An Item with no scope on file, or one carrying a scope this application does not
    recognise, is a legacy record: it is left unrestricted rather than retroactively made
    invalid.
    """
    return SCOPES_FOR_CATALOGUE.get(item_scope)


# billing follows the operational life of a service, it never runs a state machine of its own
OPERATIONAL_TO_BILLING = {
    "Draft": "Not Billable",
    "Pending Setup": "Pending",
    "Active": "Billable",
    "Suspended": "On Hold",
    "Ended": "Ended",
    "Cancelled": "Not Billable",
}


def status_as_of(status, end_date, pauses=None, on_date=None, start_date=None):
    """What a service is really doing on a given day.

    A change decided for a day to come is written the moment it is decided: the end date
    goes on the record and the status reads Ended, the pause is logged and the status
    reads Suspended. That is right for the record and wrong for today — and what may be
    asked of a service is decided by what it is doing today, not by what it will do.

    A scheduled resume is recorded as Active, with a future resumed_on. Its pause still
    covers today until that date; readers use the same dated interval rule.
    """
    import frappe

    today = frappe.utils.getdate(on_date or frappe.utils.today())

    if status in ("Active", "Suspended", "Ended") and start_date:
        if frappe.utils.getdate(start_date) > today:
            return "Pending Setup"

    if status == "Ended" and end_date and frappe.utils.getdate(end_date) > today:
        # it stops at the end of that day, so until then it is still being provided —
        # paused, if a pause of its own is in force
        return "Suspended" if _paused_on(pauses, today) else "Active"

    if status in ("Active", "Suspended"):
        return "Suspended" if _paused_on(pauses, today) else "Active"

    return status


def _paused_on(pauses, day):
    """Whether an open pause covers this day. The day of a resume is served again."""
    import frappe

    for pause in pauses or []:
        started = pause.get("suspended_on")

        if not started or frappe.utils.getdate(started) > day:
            continue

        back = pause.get("resumed_on")

        if not back or frappe.utils.getdate(back) > day:
            return True

    return False


def status_sql(alias="sa", *, date_sql=None):
    """The same dated state for SQL filters, counts and ordering.

    The date is generated for each read in the site's timezone. Module-level query
    templates must pass a bound date expression instead (for example ``%(today)s``).
    The correlated EXISTS uses the child table's parent index; it does not issue a
    query per result row. Alias and date_sql are internal SQL expressions, never input.
    """
    import frappe

    day = date_sql or f"'{frappe.utils.getdate(frappe.utils.today()).isoformat()}'"
    return f"""(case
        when {alias}.operational_status in ('Active', 'Suspended', 'Ended')
             and {alias}.effective_start_date > {day} then 'Pending Setup'
        when {alias}.operational_status in ('Active', 'Suspended')
             or ({alias}.operational_status = 'Ended' and {alias}.effective_end_date > {day})
        then case when exists (
            select 1 from `tabMSP Service Suspension` dated_pause
            where dated_pause.parent = {alias}.name
              and dated_pause.parenttype = 'MSP Service Assignment'
              and dated_pause.suspended_on <= {day}
              and (dated_pause.resumed_on is null or dated_pause.resumed_on = ''
                   or dated_pause.resumed_on > {day})
        ) then 'Suspended' else 'Active' end
        else {alias}.operational_status end)"""


def current_state(row, pauses=None, on_date=None):
    """A read-only description; the persisted lifecycle and invoice history stay intact."""
    import frappe

    day = frappe.utils.getdate(on_date or frappe.utils.today())
    recorded = row.get("recorded_operational_status") or row.get("operational_status")
    recorded_billing = row.get("recorded_billing_status")
    if recorded_billing is None:
        recorded_billing = row.get("billing_status")
    end = frappe.utils.getdate(row.get("effective_end_date")) if row.get("effective_end_date") else None
    pauses = pauses or []
    status = status_as_of(
        recorded, end, pauses, on_date=day, start_date=row.get("effective_start_date")
    )
    changes = []

    def scheduled(action, effective_date, resulting_status):
        if not effective_date:
            return
        date = frappe.utils.getdate(effective_date)
        if date > day and (not end or date <= end):
            changes.append({
                "action": action,
                "effective_date": date.isoformat(),
                "status": resulting_status,
            })

    if recorded in ("Active", "Suspended", "Ended") and (not end or end > day):
        scheduled("activate", row.get("effective_start_date"), "Active")
        for pause in pauses:
            scheduled("suspend", pause.get("suspended_on"), "Suspended")
            scheduled("resume", pause.get("resumed_on"), "Active")
        if recorded == "Ended":
            scheduled("end", end, "Ended")

    # A service can already carry a whole dated sequence ending in its current status.
    # Comparing stored and current status alone would miss that pending work.
    order = {"activate": 0, "suspend": 1, "resume": 2, "end": 3}
    changes.sort(key=lambda change: (change["effective_date"], order[change["action"]]))
    starts = [
        pause.get("suspended_on") for pause in pauses
        if pause.get("suspended_on")
        and (not pause.get("resumed_on") or frappe.utils.getdate(pause["resumed_on"]) > day)
    ]
    return {
        "operational_status": status,
        "billing_status": OPERATIONAL_TO_BILLING.get(status, recorded_billing),
        "recorded_operational_status": recorded,
        "recorded_billing_status": recorded_billing,
        "state_as_of": day.isoformat(),
        "dated_change": bool(changes),
        "scheduled_changes": changes,
        "suspended_from": min(starts, key=frappe.utils.getdate) if starts else None,
    }


def pauses_by_assignment(names):
    """Read an entire result page's dated history in one bounded query."""
    import frappe

    names = list(dict.fromkeys(name for name in names if name))
    grouped = {}
    if names:
        for pause in frappe.get_all(
            "MSP Service Suspension",
            filters={"parenttype": "MSP Service Assignment", "parent": ("in", names)},
            fields=["parent", "suspended_on", "resumed_on"],
            order_by="parent asc, suspended_on asc",
        ):
            grouped.setdefault(pause["parent"], []).append(pause)
    return grouped


def decorate_current_state(rows, *, name_field="name", on_date=None):
    """Enrich dictionaries returned to a caller; never pass persisted Documents here."""
    import frappe

    day = on_date or frappe.utils.today()
    pauses = pauses_by_assignment([row.get(name_field) for row in rows])
    for row in rows:
        row.update(current_state(row, pauses.get(row.get(name_field)), on_date=day))
    return rows


def assert_transition_day(row, pauses, effective_date, *, within_request=False):
    """Refuse competing requests and out-of-order writes, retaining dated staff history.

    A direct staff action may append the next chronological decision (suspend, then
    resume, then end). It may not insert a second operation before a decision already
    scheduled. A new request must wait for all existing dated decisions to take effect.
    """
    import frappe
    from nexgen_msp.utils.errors import ValidationError

    changes = current_state(row, pauses)["scheduled_changes"]
    if not changes:
        return
    last = max(change["effective_date"] for change in changes)
    if within_request or frappe.utils.getdate(effective_date) < frappe.utils.getdate(last):
        raise ValidationError(
            f"This service already has a scheduled change on {last}. "
            "Wait until it takes effect before requesting another operation; "
            "direct lifecycle history must follow the recorded dates.",
            "SCHEDULED_CHANGE_PENDING",
        )
