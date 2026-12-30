import frappe

from nexgen_msp.utils import assignments

from nexgen_msp.utils.meta import select_options

from nexgen_msp.utils import access, permissions, request_targets, stamps
from nexgen_msp.utils.assignments import OPEN_ASSIGNMENT_STATUSES
from nexgen_msp.utils.errors import NotFoundError, ValidationError
from nexgen_msp.utils.mac_address import REFUSAL as MAC_REFUSAL, canonical_or_none

ADMIN_ROLES = ("MSP System Admin", "Administrator")

DISPUTE_TYPE = "Billing Dispute"
# everyone who works the floor: everything but the money
TECHNICIAN_ROLES = ("MSP Technician",) + ADMIN_ROLES

OPEN_STATUSES = (
    "Draft",
    "Submitted",
    "Under Review",
    "Approved",
    "In Progress",
)

CLOSED_STATUSES = ("Completed", "Rejected", "Cancelled")

# a request still waiting for its own company's accord has not reached us: it stays out of
# every internal queue and every count until the customer has decided
CUSTOMER_STATUS = "Awaiting Customer Approval"

REQUEST_STATUSES = OPEN_STATUSES + CLOSED_STATUSES

REQUEST_TYPES = ("Add", "Change", "Suspend", "Resume", "Remove", "Mixed")

PRIORITIES = ("Low", "Medium", "High", "Urgent")

MAX_PAGE_LENGTH = 200

ACTIONS = {
    "start_review": {
        "label": "Start work",
        "from": ("Submitted",),
        "to": "Under Review",
        "roles": TECHNICIAN_ROLES,
        "stamp": None,
    },
    "approve": {
        "label": "Approve request",
        "from": ("Under Review",),
        "to": "Approved",
        "roles": TECHNICIAN_ROLES,
        "stamp": "review",
        "requires_decided_lines": True,
        "builds_plan": True,
    },
    "start_work": {
        "label": "Start execution",
        "from": ("Approved",),
        "to": "In Progress",
        "roles": TECHNICIAN_ROLES,
        "stamp": None,
    },
    "complete": {
        "label": "Mark completed",
        "from": ("Approved", "In Progress"),
        "to": "Completed",
        "roles": TECHNICIAN_ROLES,
        "stamp": None,
        "requires_finished_work": True,
    },
    "reject": {
        "label": "Reject",
        "from": OPEN_STATUSES,
        "to": "Rejected",
        "roles": TECHNICIAN_ROLES,
        "stamp": None,
        "needs_reason": True,
    },
    "cancel": {
        "label": "Cancel",
        "from": OPEN_STATUSES,
        "to": "Cancelled",
        "roles": ADMIN_ROLES,
        "stamp": None,
        "needs_reason": True,
    },
}

LINE_STATUSES = ("Pending", "Approved", "Rejected")

# a request can end before anyone ruled on its lines
ABANDONED_STATUSES = ("Cancelled", "Rejected")


def effective_line_status(line_status, request_status):
    """What a line actually came to, rather than the mark it was left with.

    A line nobody decided on a request that was cancelled or refused is not waiting for
    anything, and showing it as pending says the opposite of what happened.
    """
    if line_status == "Pending" and request_status in ABANDONED_STATUSES:
        return request_status

    return line_status


class RequestService:
    @staticmethod
    def _roles():
        return set(frappe.get_roles())

    @staticmethod
    def _guard_internal():
        if not access.is_staff():
            raise ValidationError(
                "This workspace is reserved for Nexgen staff.", "PERMISSION_DENIED", 403
            )

    @staticmethod
    def _can(action):
        return bool(RequestService._roles().intersection(ACTIONS[action]["roles"]))

    @staticmethod
    def _guard_request(doc):
        """The record-level rules apply to direct writes as well as list visibility."""
        private = (
            doc.status == CUSTOMER_STATUS
            or doc.get("refused_by_customer")
            or (doc.status == "Draft" and doc.requester != frappe.session.user)
            or (doc.request_type == DISPUTE_TYPE and not RequestService._roles().intersection(ADMIN_ROLES))
        )
        if private:
            raise NotFoundError(f"Request {doc.name} not found.", "NOT_FOUND")

    @staticmethod
    def _allowed_actions(status):
        return [
            {"action": key, "label": spec["label"], "needs_reason": bool(spec.get("needs_reason"))}
            for key, spec in ACTIONS.items()
            if status in spec["from"] and RequestService._can(key)
        ]

    @staticmethod
    def get_filter_options():
        """Everything the request list filter bar needs to render itself."""
        RequestService._guard_internal()

        customers = frappe.get_all(
            "MSP Request", distinct=True, pluck="customer", order_by="customer asc"
        )

        return {
            "customers": [customer for customer in customers if customer],
            "statuses": [
                status
                for status in select_options("MSP Request", "status")
                if status != CUSTOMER_STATUS
            ],
            "open_statuses": list(OPEN_STATUSES),
            # only an administrator handles disputes, so only they can filter on them
            "request_types": (
                [*REQUEST_TYPES, DISPUTE_TYPE]
                if RequestService._roles().intersection(ADMIN_ROLES)
                else list(REQUEST_TYPES)
            ),
            "priorities": select_options("MSP Request", "priority"),
            "is_admin": bool(RequestService._roles().intersection(ADMIN_ROLES)),
        }

    @staticmethod
    def _list_conditions(search, status, priority, request_type, customer, scope):
        conditions = []
        params = {}

        # not ours until the customer has agreed to it
        conditions.append("sr.status != %(customer_status)s")
        params["customer_status"] = CUSTOMER_STATUS

        # a draft has not been sent: it belongs to whoever is still writing it
        conditions.append("(sr.status != 'Draft' or sr.requester = %(me)s)")
        params["me"] = frappe.session.user

        # turned down inside the company, before it was ever ours to look at
        conditions.append("ifnull(sr.refused_by_customer, 0) = 0")

        # a billing dispute is a commercial matter, so it stays out of the technician queue
        if not RequestService._roles().intersection(ADMIN_ROLES):
            conditions.append("sr.request_type != %(dispute_type)s")
            params["dispute_type"] = DISPUTE_TYPE

        if status:
            conditions.append("sr.status = %(status)s")
            params["status"] = status
        elif scope == "open":
            conditions.append("sr.status in %(open_statuses)s")
            params["open_statuses"] = OPEN_STATUSES
        elif scope == "closed":
            conditions.append("sr.status in %(closed_statuses)s")
            params["closed_statuses"] = CLOSED_STATUSES
        # the two cards on the queue header: what needs attention first, and what has waited
        # too long — the very predicates their counters are made of
        elif scope == "attention":
            conditions.append("sr.status in %(open_statuses)s and sr.priority in ('Urgent', 'High')")
            params["open_statuses"] = OPEN_STATUSES
        elif scope == "ageing":
            conditions.append(
                "sr.status in %(open_statuses)s and timestampdiff(hour, sr.creation, now()) > 48"
            )
            params["open_statuses"] = OPEN_STATUSES
        elif scope == "to_execute":
            # approved work nobody has delivered yet: the dashboard's card, as a queue
            person = request_targets.line_person_sql("srl")
            conditions.append(
                f"""sr.status in ('Approved', 'In Progress')
                   and exists (
                       select 1 from `tabMSP Request Line` srl
                       where srl.parent = sr.name and srl.line_status = 'Approved'
                         and not exists (
                             select 1 from `tabMSP Service Assignment` sa
                             left join `tabMSP Managed Device` sad on sad.name = sa.managed_device
                             where sa.source_request = srl.parent
                               and sa.service_item = srl.requested_service
                               and ({person} is null
                                    or sa.client_user = {person}
                                    or sad.assigned_client_user = {person})
                         )
                   )"""
            )

        if priority:
            conditions.append("sr.priority = %(priority)s")
            params["priority"] = priority

        if request_type:
            conditions.append("sr.request_type = %(request_type)s")
            params["request_type"] = request_type

        if customer:
            conditions.append("sr.customer = %(customer)s")
            params["customer"] = customer

        if search:
            conditions.append(
                f"""(
                    sr.name like %(search)s
                    or sr.customer like %(search)s
                    or exists (
                        select 1 from `tabMSP Request Line` srl
                        left join `tabMSP Client User` cu on cu.name = {request_targets.line_person_sql("srl")}
                        left join `tabMSP Client User` wanted on wanted.name = srl.requested_holder
                        left join `tabMSP Client User` forwhom on forwhom.name = srl.requested_for_user
                        left join `tabMSP Managed Device` device on device.name = {request_targets.line_device_sql("srl")}
                        left join `tabMSP Requested Client User` rcu
                            on rcu.name = coalesce(srl.requested_client_user, srl.requested_for_requested_client_user)
                        left join `tabMSP Requested Device` rdev on rdev.name = srl.requested_device
                        where srl.parent = sr.name
                          and (
                              cu.full_name like %(search)s
                              or rcu.full_name like %(search)s
                              -- a Device request is found by the machine, not only by the person
                              or wanted.full_name like %(search)s
                              -- a machine asked for somebody names them here, not as a holder
                              or forwhom.full_name like %(search)s
                              or device.hostname like %(search)s
                              or device.serial_number like %(search)s
                              or rdev.display_label like %(search)s
                              or rdev.hostname like %(search)s
                              or rdev.serial_number like %(search)s
                          )
                    )
                )"""
            )
            params["search"] = f"%{search}%"

        return (" where " + " and ".join(conditions)) if conditions else "", params

    @staticmethod
    def list_requests(
        search=None,
        status=None,
        priority=None,
        request_type=None,
        customer=None,
        scope=None,
        start=0,
        page_length=20,
    ):
        """Request queue, ranked so the work that waits longest surfaces first."""
        RequestService._guard_internal()

        start = max(frappe.utils.cint(start), 0)
        page_length = min(max(frappe.utils.cint(page_length) or 20, 1), MAX_PAGE_LENGTH)

        where, params = RequestService._list_conditions(
            search, status, priority, request_type, customer, scope
        )

        total = frappe.db.sql(f"select count(*) from `tabMSP Request` sr {where}", params)[0][0]

        person = request_targets.line_person_sql("srl")
        rows = frappe.db.sql(
            f"""
            select
                sr.name,
                sr.customer,
                sr.request_type,
                sr.status,
                sr.priority,
                sr.source,
                sr.requester,
                sr.billing_run,
                sr.creation,
                -- the day it reached us, which is not the day it was opened: a request
                -- waits inside the company until somebody there agrees to it, and a
                -- draft can sit for a week. Where nobody had to agree, it reached us as
                -- it was written — and one that never reached us has no such day at all,
                -- a refusal by the customer included, which stamps the same field
                case
                    when sr.status in ('Draft', 'Awaiting Customer Approval') then null
                    when ifnull(sr.refused_by_customer, 0) = 1 then null
                    -- the stamp for everything written since, and for the rest the best
                    -- the record can still say: the accord that sent it, else its making
                    else coalesce(sr.submitted_on, sr.customer_approved_at, sr.creation)
                end as submitted_on,
                sr.modified,
                (select count(*) from `tabMSP Request Line` srl where srl.parent = sr.name)
                    as line_count,
                (select count(*) from `tabMSP Request Line` srl
                    where srl.parent = sr.name and srl.line_status = 'Pending') as pending_lines,
                coalesce(
                    (select group_concat(distinct coalesce(
                            cu.full_name, forwhom.full_name, rcu.full_name)
                        order by srl.idx separator ', ')
                        from `tabMSP Request Line` srl
                        left join `tabMSP Client User` cu on cu.name = {person}
                        -- a machine line carries no service holder: the person it is wanted
                        -- for is who the request is about
                        left join `tabMSP Client User` forwhom
                            on forwhom.name = srl.requested_for_user
                        left join `tabMSP Requested Client User` rcu
                            on rcu.name = coalesce(srl.requested_client_user, srl.requested_for_requested_client_user)
                        where srl.parent = sr.name),
                    -- a dispute carries no service line, so whoever raised it is the person
                    (select u.full_name from `tabUser` u where u.name = sr.requester)
                ) as users,
                timestampdiff(hour, sr.creation, now()) as age_hours
            from `tabMSP Request` sr
            {where}
            order by sr.creation desc
            limit {page_length} offset {start}
            """,
            params,
            as_dict=True,
        )

        # with the site's offset on it, so a reader anywhere places the same instant
        for row in rows:
            row["submitted_on"] = stamps.stamped(row.get("submitted_on"))

        return {
            "rows": rows,
            "start": start,
            "page_length": page_length,
            "total": total,
            "has_more": start + len(rows) < total,
        }

    @staticmethod
    def get_stats(
        search=None, status=None, priority=None, request_type=None, customer=None, scope=None
    ):
        """Counters for the queue header, over the same scope the list is showing."""
        RequestService._guard_internal()

        where, params = RequestService._list_conditions(
            search, status, priority, request_type, customer, scope
        )

        rows = frappe.db.sql(
            f"""
            select sr.status, sr.priority, count(*) as total,
                   sum(timestampdiff(hour, sr.creation, now()) > 48) as ageing
            from `tabMSP Request` sr
            {where}
            group by sr.status, sr.priority
            """,
            params,
            as_dict=True,
        )

        by_status = {}
        open_total = 0
        urgent_open = 0
        ageing_open = 0

        for row in rows:
            by_status[row.status] = by_status.get(row.status, 0) + row.total
            if row.status in OPEN_STATUSES:
                open_total += row.total
                ageing_open += frappe.utils.cint(row.ageing)
                if row.priority in ("Urgent", "High"):
                    urgent_open += row.total

        return {
            "open": open_total,
            "urgent_open": urgent_open,
            "ageing_open": ageing_open,
            "under_review": by_status.get("Under Review", 0),
            "awaiting_review": by_status.get("Submitted", 0),
            "in_progress": by_status.get("In Progress", 0),
            "completed": by_status.get("Completed", 0),
            "by_status": by_status,
        }

    @staticmethod
    def get_request(name=None):
        RequestService._guard_internal()

        if not name:
            raise ValidationError("name is required.", "VALIDATION_ERROR")

        if not frappe.db.exists("MSP Request", name):
            raise NotFoundError(f"Request {name} not found.", "NOT_FOUND")

        doc = frappe.get_doc("MSP Request", name)

        RequestService._guard_request(doc)

        lines = frappe.db.sql(
            """
            select
                srl.idx, srl.action, srl.operation_code,
                srl.subject_key, srl.action_group_key,
                coalesce(srl.operation_label_snapshot, srl.action) as action_label,
                srl.operation_payload, srl.state_snapshot,
                srl.selection_origin, srl.selection_group_key, srl.selection_label,
                srl.requested_holder,
                coalesce(wanted.full_name, holder_rcu.full_name) as requested_holder_name,
                srl.target_scope,
                srl.client_user, srl.requested_for_user,
                srl.requested_client_user, srl.requested_for_requested_client_user,
                srl.requested_holder_requested_client_user,
                coalesce(cu.full_name, rfu.full_name, rcu.full_name, holder.full_name) as client_user_name,
                coalesce(cu.department, rfu.department, rcu.department, holder.department)
                    as client_user_department,
                rcu.full_name as requested_client_user_name,
                rcu.status as requested_client_user_status,
                rcu.resolved_client_user as requested_client_user_resolved,
                holder_rcu.full_name as requested_holder_requested_client_user_name,
                srl.requested_device, rdev.display_label as requested_device_label,
                rdev.status as requested_device_status,
                rdev.resolved_managed_device as requested_device_resolved,
                srl.managed_device, device.hostname as device_hostname,
                device.serial_number as device_serial, device.device_type as device_type,
                -- the person a device line is really about, so their profile stays one click away
                device.assigned_client_user as device_holder,
                coalesce(cu.username, rfu.username, holder.username) as client_username,
                srl.requested_service, item.item_name as requested_service_name,
                srl.requested_quantity, srl.requested_effective_date,
                srl.comment, srl.line_status, srl.rejection_reason
            from `tabMSP Request Line` srl
            left join `tabMSP Client User` cu on cu.name = srl.client_user
            -- a machine still to be prepared names its person here rather than as the line's own
            left join `tabMSP Client User` rfu on rfu.name = srl.requested_for_user
            left join `tabMSP Managed Device` device on device.name = srl.managed_device
            left join `tabMSP Client User` holder on holder.name = device.assigned_client_user
            left join `tabItem` item on item.name = srl.requested_service
            left join `tabMSP Client User` wanted on wanted.name = srl.requested_holder
            left join `tabMSP Requested Client User` rcu
                on rcu.name = coalesce(srl.requested_client_user, srl.requested_for_requested_client_user)
            left join `tabMSP Requested Client User` holder_rcu
                on holder_rcu.name = srl.requested_holder_requested_client_user
            left join `tabMSP Requested Device` rdev on rdev.name = srl.requested_device
            where srl.parent = %(parent)s
            order by srl.idx asc
            """,
            {"parent": name},
            as_dict=True,
        )

        for line in lines:
            line["line_status"] = effective_line_status(line.get("line_status"), doc.status)

            # said per line so the technician sees what is still owed before being refused
            # a closure for it. A personal service is owed a username, a machine service a
            # serial, and a 'Both' service landing on a machine somebody holds is owed both.
            line["service_scope"] = RequestService._service_scope(line.get("requested_service"))
            target_scope = line.get("target_scope")
            line["needs_serial"] = bool(
                target_scope == "Device"
                and line.get("managed_device")
                and not (line.get("device_serial") or "").strip()
            )
            line["needs_username"] = bool(
                not (line.get("client_username") or "").strip()
                and (
                    (target_scope == "User" and line.get("client_user"))
                    or (
                        target_scope == "Device"
                        and line["service_scope"] == "Both"
                        and line.get("device_holder")
                    )
                )
            )

        return {
            "name": doc.name,
            "customer": doc.customer,
            "billing_run": doc.billing_run,
            "request_type": doc.request_type,
            "status": doc.status,
            "priority": doc.priority,
            "details": doc.details,
            "source": doc.source,
            "requester": doc.requester,
            "requester_name": frappe.db.get_value("User", doc.requester, "full_name")
            if doc.requester
            else None,
            "creation": doc.creation,
            "modified": doc.modified,
            "reviewed_by": frappe.db.get_value("User", doc.technical_approved_by, "full_name")
            if doc.technical_approved_by
            else None,
            "reviewed_at": doc.technical_approved_at,
            "rejection_reason": doc.rejection_reason,
            "closure_summary": RequestService._closure_summary(doc),
            "lines": lines,
            # the acts the customer built, so review reads their intent and not our lines
            "subjects": [
                {
                    "subject_key": row.subject_key,
                    "kind": "new" if row.requested_client_user else "existing",
                    "client_user": row.client_user,
                    "requested_client_user": row.requested_client_user,
                    "full_name": row.full_name_snapshot,
                    "department": row.department_snapshot,
                    "email": row.email_snapshot,
                    "username": row.username_snapshot,
                    "added_via": row.added_via,
                    "selection_label": row.selection_label,
                }
                for row in doc.get("subjects") or []
            ],
            "action_groups": [
                {
                    "group_key": row.group_key,
                    "operation_code": row.operation_code,
                    "operation_label_snapshot": row.operation_label_snapshot,
                    "domain": row.domain,
                    "service_item": row.service_item,
                    "group_origin": row.group_origin,
                    "source_scope_type": row.source_scope_type,
                    "source_scope_key": row.source_scope_key,
                    "source_scope_label": row.source_scope_label,
                    "selected_subject_count": row.selected_subject_count,
                    "applicable_target_count": row.applicable_target_count,
                    "excluded_subject_count": row.excluded_subject_count,
                    "impact": frappe.parse_json(row.impact_snapshot_json or "[]"),
                    "configuration": frappe.parse_json(row.configuration_snapshot_json or "{}"),
                }
                for row in doc.get("action_groups") or []
            ],
            "available_actions": RequestService._allowed_actions(doc.status),
            "can_decide_lines": doc.status == "Under Review" and RequestService._can("approve"),
            "can_start": doc.status in ACTIONS["start_review"]["from"]
            and RequestService._can("start_review"),
            "review": RequestService._review_checks(doc),
            "people": RequestService._people_facts(
                doc.name,
                (
                    {
                        line.get("client_user") or line.get("requested_for_user") or line.get("device_holder")
                        for line in lines
                    }
                    | {line.get("requested_holder") for line in lines}
                    | set(
                        frappe.get_all(
                            "MSP Requested Client User",
                            filters={"request": doc.name, "status": "Resolved"},
                            pluck="resolved_client_user",
                        )
                    )
                )
                - {None, ""},
            ),
        }

    @staticmethod
    def _people_facts(request, people):
        """What is worth knowing about each person a request speaks of, read once for all of them.

        Their record, the machines in their hands, the services they already hold and any other
        request still open about them — so a decision on a line is taken knowing who it is for.
        """
        if not people:
            return {}

        people = tuple(people)
        facts = {
            row.name: {**row, "devices": [], "services": [], "open_requests": []}
            for row in frappe.get_all(
                "MSP Client User",
                filters={"name": ("in", people)},
                fields=[
                    "name", "full_name", "department", "email", "username",
                    "lifecycle_status", "start_date", "disabled_date",
                ],
            )
        }

        for row in frappe.db.sql(
            """
            select holder.client_user, device.name, device.hostname, device.serial_number,
                   device.device_type, holder.from_date
            from `tabMSP Device Holder` holder
            join `tabMSP Managed Device` device on device.name = holder.parent
            where holder.parenttype = 'MSP Managed Device' and holder.is_current = 1
              and holder.client_user in %(people)s
            order by device.hostname
            """,
            {"people": people},
            as_dict=True,
        ):
            if row.client_user in facts:
                facts[row.client_user]["devices"].append(
                    {k: row[k] for k in ("name", "hostname", "serial_number", "device_type", "from_date")}
                )

        for row in frappe.db.sql(
            f"""
            select coalesce(sa.client_user, holder.client_user) as client_user,
                   sa.name, sa.assignment_scope, sa.managed_device, device.hostname,
                   {assignments.status_sql()} as operational_status,
                   coalesce(item.item_name, sa.service_item) as service_name
            from `tabMSP Service Assignment` sa
            left join `tabItem` item on item.name = sa.service_item
            left join `tabMSP Managed Device` device on device.name = sa.managed_device
            left join `tabMSP Device Holder` holder
              on holder.parent = sa.managed_device
             and holder.parenttype = 'MSP Managed Device'
             and holder.is_current = 1
            where coalesce(sa.client_user, holder.client_user) in %(people)s
              and {assignments.status_sql()} in ('Active', 'Suspended', 'Pending Setup')
            order by service_name
            """,
            {"people": people},
            as_dict=True,
        ):
            if row.client_user in facts:
                facts[row.client_user]["services"].append(
                    {
                        "name": row.name,
                        "service_name": row.service_name,
                        "status": row.operational_status,
                        "assignment_scope": row.assignment_scope,
                        "managed_device": row.managed_device,
                        "hostname": row.hostname,
                    }
                )

        for row in frappe.db.sql(
            f"""
            select distinct person.name as person, sr.name, sr.status
            from `tabMSP Request Line` srl
            join `tabMSP Request` sr on sr.name = srl.parent
            join `tabMSP Client User` person
              on person.name in %(people)s and {request_targets.line_of_person_sql("srl", "person.name")}
            where sr.name != %(request)s
              and sr.status in ('Submitted', 'Under Review', 'Approved', 'In Progress')
            """,
            {"people": people, "request": request},
            as_dict=True,
        ):
            if row.person in facts:
                facts[row.person]["open_requests"].append({"name": row.name, "status": row.status})

        return facts

    @staticmethod
    def run_action(name=None, action=None, reason=None, remaining_work_disposition=None, follow_up_owner=None):
        """Move a request along its lifecycle, refusing transitions the role may not perform."""
        RequestService._guard_internal()

        if not name:
            raise ValidationError("name is required.", "VALIDATION_ERROR")

        spec = ACTIONS.get(action)
        if not spec:
            raise ValidationError(f"Unknown action '{action}'.", "VALIDATION_ERROR")

        if not RequestService._can(action):
            raise ValidationError(
                f"Your role cannot {spec['label'].lower()}.", "PERMISSION_DENIED", 403
            )

        if not frappe.db.exists("MSP Request", name):
            raise NotFoundError(f"Request {name} not found.", "NOT_FOUND")

        frappe.db.get_value("MSP Request", name, "name", for_update=True)
        doc = frappe.get_doc("MSP Request", name, for_update=True)
        RequestService._guard_request(doc)

        if doc.status not in spec["from"]:
            raise ValidationError(
                f"A request in status '{doc.status}' cannot be moved to '{spec['to']}'.",
                "INVALID_TRANSITION",
            )

        reason = (reason or "").strip()
        if spec.get("needs_reason") and not reason:
            raise ValidationError("A reason is required.", "VALIDATION_ERROR")

        if spec.get("requires_decided_lines"):
            pending = [row.idx for row in doc.lines if row.line_status == "Pending"]
            if pending:
                raise ValidationError(
                    f"Decide every line first. Still pending: {', '.join(str(i) for i in pending)}.",
                    "VALIDATION_ERROR",
                )

        if spec.get("requires_finished_work"):
            from nexgen_msp.api.internal.services.request_execution_service import (
                RequestExecutionService,
            )

            RequestExecutionService.guard_completion(doc)

        if action in ("reject", "cancel"):
            from nexgen_msp.utils.request_closure import prepare_closure

            closure = prepare_closure(
                doc, reason, disposition=remaining_work_disposition, owner=follow_up_owner
            )
            if closure:
                doc.closure_summary_json = frappe.as_json(closure)

        doc.status = spec["to"]

        # a request that ends without a ruling leaves its undecided lines nowhere: they
        # close on the outcome the request itself came to, and a line already decided
        # keeps the verdict someone gave it
        if doc.status in ABANDONED_STATUSES:
            for row in doc.lines:
                if row.line_status == "Pending":
                    row.line_status = doc.status

        if spec["stamp"] == "review":
            doc.technical_approved_by = frappe.session.user
            doc.technical_approved_at = frappe.utils.now()

        if reason:
            doc.rejection_reason = reason

        doc.save()
        doc.add_comment("Comment", f"{spec['label']}{': ' + reason if reason else ''}")

        # approving is not a paper decision: the work it calls for exists from that moment,
        # and the technician finds it waiting rather than having to ask for it. It is written
        # under the lock this operation already holds and committed with the approval, so a
        # request never reads approved with the work it calls for missing
        if spec.get("builds_plan"):
            from nexgen_msp.api.internal.services.request_execution_service import (
                RequestExecutionService,
            )

            RequestExecutionService.build_execution_plan(doc.name)

        frappe.db.commit()

        RequestService._notify_requester(doc, action, reason)

        return RequestService.get_request(name)

    @staticmethod
    def _guard_work_started(doc):
        """Refuse a decision on a line before somebody started the work on its request."""
        if doc.status in ("Submitted", "Draft"):
            raise ValidationError(
                "Start work on this request before deciding its lines.", "WORK_NOT_STARTED"
            )

    @staticmethod
    def _guard_lines_open(doc):
        """Refuse a decision on a line once the review of its request is over."""
        if doc.status != "Under Review":
            raise ValidationError(
                "The lines of this request have already been decided.", "LINES_DECIDED"
            )

    @staticmethod
    def set_line_status(name=None, idx=None, line_status=None, reason=None):
        """Approve or reject one line without touching the others."""
        RequestService._guard_internal()

        if not RequestService._can("approve"):
            raise ValidationError("Your role cannot decide request lines.", "PERMISSION_DENIED", 403)

        if not name or not idx:
            raise ValidationError("name and idx are required.", "VALIDATION_ERROR")

        if line_status not in LINE_STATUSES:
            raise ValidationError(f"Unknown line status '{line_status}'.", "VALIDATION_ERROR")

        if not frappe.db.exists("MSP Request", name):
            raise NotFoundError(f"Request {name} not found.", "NOT_FOUND")

        frappe.db.get_value("MSP Request", name, "name", for_update=True)
        doc = frappe.get_doc("MSP Request", name, for_update=True)
        RequestService._guard_request(doc)

        RequestService._guard_work_started(doc)

        if doc.status in CLOSED_STATUSES:
            raise ValidationError(
                f"Request {name} is {doc.status.lower()} and can no longer be edited.",
                "INVALID_TRANSITION",
            )

        RequestService._guard_lines_open(doc)

        idx = frappe.utils.cint(idx)
        row = next((line for line in doc.lines if line.idx == idx), None)

        if not row:
            raise NotFoundError(f"Line {idx} not found on {name}.", "NOT_FOUND")

        reason = (reason or "").strip()
        if line_status == "Rejected" and not reason:
            raise ValidationError("A reason is required to reject a line.", "VALIDATION_ERROR")

        row.line_status = line_status
        row.rejection_reason = reason or None

        doc.save()
        frappe.db.commit()

        return RequestService.get_request(name)

    @staticmethod
    def set_line_statuses(name=None, idxs=None, line_status=None, reason=None):
        """The same decision for several lines, still written line by line.

        Each line is decided on its own and can be refused on its own, so the answer says,
        line by line, which ones took the decision and why any did not.
        """
        RequestService._guard_internal()

        idxs = frappe.parse_json(idxs) if isinstance(idxs, str) else (idxs or [])

        if not idxs:
            raise ValidationError("Name the lines to decide.", "VALIDATION_ERROR")

        status = frappe.db.get_value("MSP Request", name, "status") if name else None

        if status in ("Submitted", "Draft"):
            RequestService._guard_work_started(frappe._dict(status="Submitted"))

        if status in ("Approved", "In Progress"):
            RequestService._guard_lines_open(frappe._dict(status=status))

        results = []

        for idx in idxs:
            try:
                RequestService.set_line_status(
                    name=name, idx=idx, line_status=line_status, reason=reason
                )
                results.append({"idx": frappe.utils.cint(idx), "ok": True, "message": None})
            except (ValidationError, NotFoundError) as error:
                frappe.db.rollback()
                results.append(
                    {"idx": frappe.utils.cint(idx), "ok": False, "message": error.message}
                )

        return {
            "results": results,
            "decided": len([row for row in results if row["ok"]]),
            "failed": len([row for row in results if not row["ok"]]),
            "request": RequestService.get_request(name),
        }

    @staticmethod
    def list_customer_requests(customer=None, limit=30):
        """The recent requests of one company, for a form that wants to cite one.

        Asked for by the screens that need it rather than carried along with every reading
        of a person or a machine that has nothing to do with them.
        """
        RequestService._guard_internal()

        if not customer:
            raise ValidationError("customer is required.", "VALIDATION_ERROR")

        return frappe.db.sql(
            """
            select sr.name, sr.request_type, sr.status, sr.priority, sr.source,
                   coalesce(requester.full_name, sr.requester) as requester,
                   sr.creation, sr.customer
            from `tabMSP Request` sr
            left join `tabUser` requester on requester.name = sr.requester
            where sr.customer = %(customer)s and sr.status != %(customer_status)s
            order by field(sr.status, 'Completed', 'Rejected', 'Cancelled') asc,
                     sr.creation desc
            limit %(limit)s
            """,
            {
                "customer": customer,
                "customer_status": CUSTOMER_STATUS,
                "limit": min(max(frappe.utils.cint(limit) or 30, 1), 100),
            },
            as_dict=True,
        )

    @staticmethod
    def _service_scope(service_item):
        """Declared by the MSP definition; a service with none may go to a person or a machine."""
        from nexgen_msp.api.internal.services.service_definition_service import (
            ServiceDefinitionService,
        )

        return ServiceDefinitionService.scope_of(service_item)

    @staticmethod
    def _find_open_assignment(
        customer, service_item, assignment_scope, client_user=None, managed_device=None
    ):
        """The open assignment a Change/Suspend/Resume/Remove line acts upon.

        A period belongs to exactly one target, and is looked up by that target alone: the
        person a user service was issued to, or the machine a device service runs on. The
        person who happens to hold the machine today owns nothing of it.
        """
        if assignment_scope not in ("User", "Device"):
            return None

        field = "client_user" if assignment_scope == "User" else "managed_device"
        target = client_user if assignment_scope == "User" else managed_device

        if not target:
            return None

        found = frappe.get_all(
            "MSP Service Assignment",
            filters={
                "customer": customer,
                "service_item": service_item,
                "assignment_scope": assignment_scope,
                field: target,
                "operational_status": ("in", OPEN_ASSIGNMENT_STATUSES),
            },
            order_by="effective_start_date desc",
            pluck="name",
            limit=1,
        )

        return found[0] if found else None

    @staticmethod
    def _resolve_device(
        customer,
        client_user,
        device_mode,
        managed_device,
        hostname,
        device_type,
        interfaces,
        serial_number=None,
    ):
        if device_mode == "existing":
            if not managed_device:
                raise ValidationError("Select a device.", "VALIDATION_ERROR")

            device = frappe.get_doc("MSP Managed Device", managed_device)

            if device.customer != customer:
                raise ValidationError(
                    f"Device {managed_device} does not belong to {customer}.", "VALIDATION_ERROR"
                )

            if client_user and device.assigned_client_user != client_user:
                from nexgen_msp.api.internal.services.device_lifecycle_service import (
                    DeviceLifecycleService,
                )

                DeviceLifecycleService.assign(device=device.name, client_user=client_user)
                device.reload()

            if device_type:
                device.device_type = device_type

            if interfaces:
                # one card is one card whatever the punctuation: held and offered are
                # compared canonically, and the DocType saves them that way
                known = {
                    canonical_or_none(interface.mac_address) or (interface.mac_address or "").upper()
                    for interface in device.network_interfaces
                }
                for interface in interfaces:
                    mac = canonical_or_none(interface.get("mac_address"))

                    if not mac:
                        raise ValidationError(
                            f"{interface.get('mac_address')}: {MAC_REFUSAL}", "VALIDATION_ERROR"
                        )

                    if mac not in known:
                        device.append(
                            "network_interfaces",
                            {
                                "interface_type": interface.get("interface_type") or "Other",
                                "mac_address": mac,
                            },
                        )
                        known.add(mac)

            device.save()
            return device.name

        if device_mode == "new":
            if not hostname:
                raise ValidationError("A hostname is required for a new device.", "VALIDATION_ERROR")

            # the serial number is what tells two machines apart, whatever the door the
            # machine comes in through
            serial_number = (serial_number or "").strip()

            if not serial_number:
                raise ValidationError(
                    "A serial number is required: it is what identifies the machine.",
                    "VALIDATION_ERROR",
                )

            twin = frappe.db.get_value(
                "MSP Managed Device",
                {"serial_number": serial_number},
                ["hostname", "customer"],
                as_dict=True,
            )

            if twin:
                raise ValidationError(
                    f"Serial number {serial_number} is already on {twin.hostname} "
                    f"({twin.customer}).",
                    "VALIDATION_ERROR",
                )

            device = frappe.get_doc(
                {
                    "doctype": "MSP Managed Device",
                    "customer": customer,
                    "holder_log": (
                        [{
                            "client_user": client_user,
                            "full_name": frappe.db.get_value(
                                "MSP Client User", client_user, "full_name"
                            ),
                            "from_date": frappe.utils.today(),
                        }]
                        if client_user
                        else []
                    ),
                    "hostname": hostname.strip().upper(),
                    "serial_number": serial_number,
                    "device_type": device_type or "Other",
                    "status": "Active" if client_user else "Stock",
                    "assigned_date": frappe.utils.today() if client_user else None,
                    "network_interfaces": [
                        {
                            "interface_type": interface.get("interface_type") or "Other",
                            "mac_address": canonical_or_none(interface.get("mac_address"))
                            or interface.get("mac_address"),
                        }
                        for interface in interfaces
                    ],
                }
            ).insert()

            return device.name

        return None


    @staticmethod
    def _review_checks(doc):
        """The commercial half of a review: contract, rate, duplicates — per line."""
        if doc.status not in ("Submitted", "Under Review"):
            return None

        from nexgen_msp.api.internal.services.contract_service import ContractService

        is_admin = bool(RequestService._roles().intersection(ADMIN_ROLES))

        # the live contract is what says a service is covered, and Item Price what it costs
        contract = frappe.db.sql(
            """
            select name, title, status, currency
            from `tabMSP Contract`
            where customer = %(customer)s and status in ('Active', 'Suspended')
            order by
                (start_date <= %(today)s and ifnull(end_date, '9999-12-31') >= %(today)s) desc,
                (status = 'Active') desc, start_date desc
            limit 1
            """,
            {"customer": doc.customer, "today": frappe.utils.today()},
            as_dict=True,
        )
        contract = contract[0] if contract else None

        covered = set()
        if contract:
            covered = set(
                frappe.get_all(
                    "MSP Contract Service", filters={"parent": contract.name}, pluck="service_item"
                )
            )

        lines = []

        for row in doc.lines:
            in_contract = row.requested_service in covered
            rate_row = (
                ContractService.current_rate(doc.customer, row.requested_service)
                if in_contract
                else None
            )
            priced = bool(rate_row and (rate_row.price_list_rate or 0) > 0)

            duplicate = None
            if row.action == "Add":
                if row.managed_device:
                    duplicate = frappe.db.get_value(
                        "MSP Service Assignment",
                        {
                            "managed_device": row.managed_device,
                            "service_item": row.requested_service,
                            "operational_status": (
                                "in",
                                ("Pending Setup", "Active", "Suspended"),
                            ),
                        },
                        "name",
                    )
                elif row.client_user:
                    duplicate = RequestService._find_open_assignment(
                        doc.customer, row.requested_service, "User", client_user=row.client_user
                    )

            lines.append(
                {
                    "idx": row.idx,
                    "in_contract": in_contract,
                    "priced": priced,
                    "rate": rate_row.price_list_rate if (priced and is_admin) else None,
                    "duplicate": duplicate,
                }
            )

        return {
            "has_contract": bool(contract),
            "contract": contract.name if contract else None,
            "contract_status": contract.status if contract else None,
            "contract_active": bool(contract and contract.status == "Active"),
            "currency": contract.currency if contract else None,
            "shows_rates": is_admin,
            "lines": lines,
        }


    @staticmethod
    def _people_to_tell(doc):
        """Who at the customer should hear what became of this request.

        Whoever raised it from the portal, and the people it is actually about — a request
        we opened on a customer's behalf still has to reach them, and that is most of them.

        Our own staff are left out: they are the ones deciding, and telling them by email
        what they have just done in front of them is noise.
        """
        addresses = []

        if doc.source == "Portal" and doc.requester:
            addresses.append(doc.requester)

        # the people a request is about no longer sign in — a seat we service and a login
        # are separate things — so the company hears through the accounts it holds
        addresses.extend(
            frappe.db.sql_list(
                """
                select distinct up.user
                from `tabUser Permission` up
                join `tabUser` u on u.name = up.user
                where up.allow = 'Customer' and up.for_value = %(customer)s and u.enabled = 1
                """,
                {"customer": doc.customer},
            )
        )

        return [
            address
            for address in dict.fromkeys(addresses)
            if address and not permissions.is_internal(address)
        ]

    @staticmethod
    def _closure_summary(doc):
        from nexgen_msp.utils.request_closure import read_closure

        return read_closure(doc)

    @staticmethod
    def _notify_requester(doc, action, reason=None):
        """Tell the customer what became of their request. Never let mail break the transition."""
        from nexgen_msp.utils import notifications

        people = RequestService._people_to_tell(doc)

        if not people:
            return

        decided = {
            "approve": ("approved", "Your request has been approved and is now being carried out."),
            "reject": ("declined", "After review, we are not able to carry out this request."),
            "cancel": ("cancelled", "This request has been cancelled."),
        }

        if action not in decided and action != "complete":
            return

        approved = sum(1 for row in doc.lines if row.line_status == "Approved")
        declined = sum(1 for row in doc.lines if row.line_status == "Rejected")

        summary = notifications.summary_table(
            [
                ("Request", doc.name),
                ("Services requested", str(len(doc.lines))),
                ("Approved", str(approved)),
                ("Declined", str(declined)),
            ]
        )

        context = {
            "request": doc.name,
            "summary": summary,
            "link": notifications.portal_url(f"/requests/{doc.name}"),
        }

        def tell(template):
            # one mail each, so everyone is greeted by their own name
            for address in people:
                notifications.send(
                    template,
                    [address],
                    {
                        **context,
                        "full_name": frappe.db.get_value("User", address, "full_name") or address,
                    },
                    reference_doctype="MSP Request",
                    reference_name=doc.name,
                )

        if action == "complete":
            tell("MSP Request Completed")
            return

        outcome, headline = decided[action]
        closure = RequestService._closure_summary(doc)
        if closure:
            headline = "This request is closed after work was performed. Completed changes remain in place."
            outcome = "closed after partial fulfilment"
            follow_up = closure.get("remaining_work_disposition")
            if follow_up:
                reason = f"{reason or ''}\nRemaining work: {follow_up}".strip()
        context["outcome"] = outcome
        context["headline"] = headline
        context["reason_block"] = (
            f'<div style="margin:16px 0;padding:12px 14px;background:#fef2f2;'
            f'border:1px solid #fecaca;border-radius:10px;color:#991b1b;font-size:13px;">'
            f"<strong>Why:</strong> {frappe.utils.escape_html(reason)}</div>"
            if reason
            else ""
        )

        tell("MSP Request Decision")
