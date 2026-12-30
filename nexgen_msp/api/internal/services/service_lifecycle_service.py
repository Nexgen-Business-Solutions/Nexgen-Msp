"""What may happen to a service, from the day it is opened to the day it stops.

A service assignment is a real period of provision to a real target: a person or a machine,
never both, and never the person who happens to hold the machine today. Every act here
writes a period rather than editing one, because a period that has been provided has often
already been billed, and a bill is not rewritten by changing a record behind it.

Opening a service validates the service and its target. Contract coverage, pricing and past
invoices are billing information: they are recorded or surfaced as warnings, but never stop
the operational record from matching what happened in reality.
"""

import frappe

from nexgen_msp.api.internal.services.service_definition_service import (
    ServiceDefinitionService,
)
from nexgen_msp.utils import assignments, catalogue as msp_catalogue, pricing

from nexgen_msp.api.internal.services.contract_service import ContractService
from nexgen_msp.api.internal.services.request_service import RequestService
from nexgen_msp.api.internal.services.user_service import UserService
from nexgen_msp.utils import remarks as remarks_util
from nexgen_msp.utils import service_suspensions
from nexgen_msp.utils.assignments import OPEN_ASSIGNMENT_STATUSES
from nexgen_msp.utils.device_status import DEPLOYED_STATUSES
from nexgen_msp.utils.errors import NotFoundError, ValidationError

# where a service can actually be provided: the catalogue may allow either, a period never does
TARGET_SCOPES = ("User", "Device", "Customer")

# the field that names the target, where there is one. A customer service is held by the
# company itself: nothing stands between the assignment and the customer it already carries,
# so there is no third field and none is wanted
TARGET_FIELD = {"User": "client_user", "Device": "managed_device"}

# a machine takes a new service while it is out in the field or on the shelf, and no later
ACTIVATABLE_DEVICE_STATUSES = DEPLOYED_STATUSES + ("Stock",)

# a person is given a new service while they are expected or already here
ACTIVATABLE_USER_LIFECYCLE = ("Pending", "Active")

ENDABLE_STATUSES = ("Active", "Suspended")

CHANGEABLE_STATUSES = ("Active", "Suspended")

class ServiceLifecycleService:
    # ------------------------------------------------------------------ the acts
    @staticmethod
    def activate(
        customer=None,
        service_item=None,
        target_scope=None,
        client_user=None,
        managed_device=None,
        effective_date=None,
        quantity=1,
        source_request=None,
        notes=None,
        agreed_rate=None,
        rate_override_reason=None,
        _commit=True,
        _within_request=None,
    ):
        """Open a service for a target, from a stated day, and start billing it."""
        RequestService._guard_internal()

        return ServiceLifecycleService._open(
            "Active",
            customer=customer,
            service_item=service_item,
            target_scope=target_scope,
            client_user=client_user,
            managed_device=managed_device,
            effective_date=effective_date,
            quantity=quantity,
            source_request=source_request,
            notes=notes,
            agreed_rate=agreed_rate,
            rate_override_reason=rate_override_reason,
            _commit=_commit,
            _within_request=_within_request,
        )

    @staticmethod
    def create_pending(
        customer=None,
        service_item=None,
        target_scope=None,
        client_user=None,
        managed_device=None,
        effective_date=None,
        quantity=1,
        source_request=None,
        notes=None,
        agreed_rate=None,
        rate_override_reason=None,
    ):
        """Approve a service that is not provisioned yet: everything checked, nothing billed."""
        RequestService._guard_internal()

        return ServiceLifecycleService._open(
            "Pending Setup",
            customer=customer,
            service_item=service_item,
            target_scope=target_scope,
            client_user=client_user,
            managed_device=managed_device,
            effective_date=effective_date,
            quantity=quantity,
            source_request=source_request,
            notes=notes,
            agreed_rate=agreed_rate,
            rate_override_reason=rate_override_reason,
        )

    @staticmethod
    def activate_pending(assignment=None, effective_date=None, notes=None):
        """Put a prepared service into service, once it is really provisioned.

        The target and the rate are asked again: the record was written on an earlier day,
        and a person can have left or a machine been retired since.
        """
        RequestService._guard_internal()

        doc = ServiceLifecycleService._assignment(assignment)

        if doc.operational_status != "Pending Setup":
            raise ValidationError(
                f"This service is {doc.operational_status.lower()}, not waiting for setup.",
                "INVALID_TRANSITION",
            )

        on_date = ServiceLifecycleService._day(effective_date)

        target = ServiceLifecycleService._target(
            doc.customer, doc.assignment_scope, doc.client_user, doc.managed_device
        )
        ServiceLifecycleService._confirm_rate(doc, on_date)

        doc.effective_start_date = doc.effective_start_date or on_date
        doc.operational_status = "Active"

        ServiceLifecycleService._write(
            doc,
            "Activated",
            f"{ServiceLifecycleService._label(doc.service_item)} in service for {target.label} "
            f"on {frappe.utils.formatdate(doc.effective_start_date)}",
            notes,
        )

        return ServiceLifecycleService._outcome(doc)

    @staticmethod
    def suspend(
        assignment=None,
        effective_date=None,
        source_request=None,
        notes=None,
        confirm_billed=0,
        _commit=True,
        _within_request=None,
    ):
        """Pause a running service from a stated day, and write the days down.

        The pause is the only record of what was not provided, so it is kept beside the
        period rather than replacing it.
        """
        RequestService._guard_internal()

        doc = ServiceLifecycleService._assignment(assignment)

        if doc.operational_status != "Active":
            raise ValidationError(
                f"This service is {doc.operational_status.lower()} and cannot be suspended.",
                "INVALID_TRANSITION",
            )

        on_date = ServiceLifecycleService._day(effective_date, _within_request)
        assignments.assert_transition_day(
            doc, doc.get("suspension_log"), on_date, within_request=bool(_within_request)
        )
        ServiceLifecycleService._after_start(doc, on_date)
        notes = ServiceLifecycleService._after_invoices(doc, on_date, confirm_billed, notes)

        request = UserService._checked_request(source_request, doc.customer)

        doc.append(
            "suspension_log",
            {
                "suspended_on": on_date,
                "suspended_by": frappe.session.user,
                "source_request": request,
                "note": notes or None,
            },
        )
        doc.operational_status = "Suspended"
        doc.flags.dated_by_lifecycle = True

        ServiceLifecycleService._write(
            doc,
            "Suspended",
            f"Paused from {frappe.utils.formatdate(on_date)}"
            + (f" in reference to {request}" if request else ""),
            notes,
            commit=_commit,
        )

        return ServiceLifecycleService._outcome(doc)

    @staticmethod
    def resume(
        assignment=None,
        effective_date=None,
        source_request=None,
        notes=None,
        confirm_billed=0,
        _commit=True,
        _within_request=None,
    ):
        """Start a paused service again, closing the pause on the day it becomes billable."""
        RequestService._guard_internal()

        doc = ServiceLifecycleService._assignment(assignment)

        if doc.operational_status != "Suspended":
            raise ValidationError(
                f"This service is {doc.operational_status.lower()} and is not suspended.",
                "INVALID_TRANSITION",
            )

        running = service_suspensions.open_row(doc)

        if not running:
            raise ValidationError(
                "This service carries no open suspension to resume.", "INVALID_TRANSITION"
            )

        on_date = ServiceLifecycleService._day(effective_date, _within_request)
        assignments.assert_transition_day(
            doc, doc.get("suspension_log"), on_date, within_request=bool(_within_request)
        )
        suspended_on = frappe.utils.getdate(running.suspended_on)

        if on_date < suspended_on:
            raise ValidationError(
                f"The service was suspended on {frappe.utils.formatdate(suspended_on)}; "
                "it cannot resume before that day.",
                "VALIDATION_ERROR",
            )

        notes = ServiceLifecycleService._after_invoices(doc, on_date, confirm_billed, notes)

        request = UserService._checked_request(source_request, doc.customer)

        running.resumed_on = on_date
        running.resumed_by = frappe.session.user
        doc.operational_status = "Active"

        ServiceLifecycleService._write(
            doc,
            "Resumed",
            f"Billable again from {frappe.utils.formatdate(on_date)}"
            + (f" in reference to {request}" if request else ""),
            notes,
            commit=_commit,
        )

        return ServiceLifecycleService._outcome(doc)

    @staticmethod
    def end(
        assignment=None,
        effective_date=None,
        source_request=None,
        notes=None,
        _commit=True,
        _replaced=False,
        _within_request=None,
    ):
        """Close a service for good, on the day it really stopped.

        A service closed while it was suspended keeps that suspension open: Billing clips it
        to the end date, and inventing a resume day would invent billable days with it.
        """
        RequestService._guard_internal()

        doc = ServiceLifecycleService._assignment(assignment)

        if doc.operational_status not in ENDABLE_STATUSES:
            raise ValidationError(
                f"This service is {doc.operational_status.lower()} and cannot be closed.",
                "INVALID_TRANSITION",
            )

        # a change closes the old period the day before the new one opens; that day is part of
        # the change, whose own date is what the backdating rule is read against
        end_on = UserService._end_date_for(
            doc, effective_date, allow_past=_replaced, within_request=_within_request
        )
        assignments.assert_transition_day(
            doc, doc.get("suspension_log"), end_on, within_request=bool(_within_request)
        )
        request = UserService._checked_request(source_request, doc.customer)

        doc.effective_end_date = end_on
        doc.operational_status = "Ended"

        ServiceLifecycleService._write(
            doc,
            "Closed",
            f"Stopped on {frappe.utils.formatdate(end_on)}"
            + (f" in reference to {request}" if request else ""),
            notes,
            commit=_commit,
        )

        return ServiceLifecycleService._outcome(doc)

    @staticmethod
    def cancel(assignment=None, notes=None):
        """Drop a prepared service that was never provided. Nothing was ever billable."""
        RequestService._guard_internal()

        doc = ServiceLifecycleService._assignment(assignment)

        if doc.operational_status != "Pending Setup":
            raise ValidationError(
                f"This service is {doc.operational_status.lower()}; only a service waiting "
                "for setup can be cancelled.",
                "INVALID_TRANSITION",
            )

        doc.operational_status = "Cancelled"

        ServiceLifecycleService._write(doc, "Cancelled", "Dropped before it was ever provided", notes)

        return ServiceLifecycleService._outcome(doc)

    @staticmethod
    def change(
        assignment=None,
        effective_date=None,
        quantity=None,
        service_item=None,
        notes=None,
        source_request=None,
        agreed_rate=None,
        rate_override_reason=None,
        _commit=True,
        _within_request=None,
    ):
        """Move a service onto new terms from a stated day, without touching the old period.

        The running period is closed the day before and a replacement opens on the day, so
        each invoice keeps reading the terms that were really in force over its days.

        A rate somebody put on the record by hand is one of those terms. Changing how many
        units are held says nothing about what they were agreed to cost, so the override
        carries over unless a new one is given — the alternative was a quantity change that
        quietly re-priced the service off the price list.
        """
        RequestService._guard_internal()

        doc = ServiceLifecycleService._assignment(assignment)

        if doc.operational_status not in CHANGEABLE_STATUSES:
            raise ValidationError(
                f"This service is {doc.operational_status.lower()} and has no running period "
                "to change.",
                "INVALID_TRANSITION",
            )

        on_date = ServiceLifecycleService._day(effective_date, _within_request)
        assignments.assert_transition_day(
            doc, doc.get("suspension_log"), on_date, within_request=bool(_within_request)
        )

        wanted_item = service_item or doc.service_item
        wanted_quantity = doc.quantity if quantity is None else frappe.utils.flt(quantity)
        held_over = doc.price_source == "Manual Override" and agreed_rate in (None, "")
        wanted_rate = doc.agreed_rate if held_over else agreed_rate
        wanted_reason = doc.rate_override_reason if held_over else rate_override_reason
        # where the rate comes from is part of the terms, not only the number: a service
        # priced off the contract and then agreed at nothing has no rate on file to differ
        # from, and reading that as "nothing would change" refused the change outright
        repriced = (
            not held_over
            and wanted_rate not in (None, "")
            and (
                doc.price_source != "Manual Override"
                or frappe.utils.flt(wanted_rate) != frappe.utils.flt(doc.agreed_rate)
            )
        )

        if (
            wanted_item == doc.service_item
            and wanted_quantity == frappe.utils.flt(doc.quantity)
            and not repriced
        ):
            raise ValidationError(
                "Nothing about this service would change.", "VALIDATION_ERROR"
            )

        if doc.effective_start_date and on_date <= frappe.utils.getdate(doc.effective_start_date):
            raise ValidationError(
                f"This service started on {frappe.utils.formatdate(doc.effective_start_date)}; "
                "a change takes effect after the day it began.",
                "VALIDATION_ERROR",
            )

        savepoint = "service_assignment_change"
        frappe.db.savepoint(savepoint)
        try:
            ServiceLifecycleService.end(
                assignment=doc.name,
                effective_date=frappe.utils.add_days(on_date, -1),
                source_request=source_request,
                notes=notes,
                _commit=False,
                _replaced=True,
                _within_request=_within_request,
            )

            outcome = ServiceLifecycleService.activate(
                customer=doc.customer,
                service_item=wanted_item,
                target_scope=doc.assignment_scope,
                client_user=doc.client_user,
                managed_device=doc.managed_device,
                effective_date=on_date,
                quantity=wanted_quantity,
                source_request=source_request or doc.source_request,
                notes=notes,
                agreed_rate=wanted_rate,
                rate_override_reason=wanted_reason,
                _commit=False,
                _within_request=_within_request,
            )
        except Exception:
            frappe.db.rollback(save_point=savepoint)
            raise

        # the replacement says which period it took over from. Billing has to tell a change
        # of terms from a service that stopped and was later sold again: the two leave the
        # same shape on the calendar — one period ending, another starting the next day —
        # and only one of them means the service never stopped being provided
        frappe.db.set_value(
            "MSP Service Assignment",
            outcome["name"],
            "replaces_assignment",
            doc.name,
            update_modified=False,
        )

        if _commit:
            frappe.db.commit()

        outcome["replaced"] = doc.name

        return outcome

    # --------------------------------------------------------------- what they share
    @staticmethod
    def _open(
        status,
        customer=None,
        service_item=None,
        target_scope=None,
        client_user=None,
        managed_device=None,
        effective_date=None,
        quantity=1,
        source_request=None,
        notes=None,
        agreed_rate=None,
        rate_override_reason=None,
        _commit=True,
        _within_request=None,
    ):
        """Validate the operational facts and record the new service period."""
        if not customer:
            raise ValidationError("customer is required.", "VALIDATION_ERROR")

        if not frappe.db.exists("Customer", customer):
            raise NotFoundError(f"Customer {customer} not found.", "NOT_FOUND")

        item = ServiceLifecycleService._service(service_item)
        scope = ServiceLifecycleService._scope(item, target_scope)
        target = ServiceLifecycleService._target(customer, scope, client_user, managed_device)
        on_date = ServiceLifecycleService._day(effective_date, _within_request)
        wanted = ServiceLifecycleService._quantity(quantity)

        contract = ServiceLifecycleService._contract(customer, item.name, on_date)
        pricing = ServiceLifecycleService._rate(
            customer, item.name, on_date, agreed_rate, rate_override_reason
        )

        # The duplicate check and insert must be one serial operation. Without this lock,
        # two technicians can both observe no open assignment and create the same service
        # for the same target. Locking the owning target also works before the first
        # assignment row exists, when there is nothing in the assignment table to lock.
        ServiceLifecycleService._lock_target(scope, target.name)
        running = ServiceLifecycleService._open_assignment(
            customer, item.name, scope, target.name, on_date
        )

        if running:
            raise ValidationError(
                f"{target.label} already holds an open {item.name} assignment ({running}).",
                "VALIDATION_ERROR",
            )

        doc = frappe.get_doc(
            {
                "doctype": "MSP Service Assignment",
                "customer": customer,
                "service_item": item.name,
                "assignment_scope": scope,
                "client_user": target.name if scope == "User" else None,
                "managed_device": target.name if scope == "Device" else None,
                "quantity": wanted,
                "uom": item.stock_uom or "Unit",
                "operational_status": status,
                "effective_start_date": on_date
                if status == "Active"
                else (frappe.utils.getdate(effective_date) if effective_date else None),
                "source_request": UserService._checked_request(source_request, customer),
                "internal_notes": notes or None,
                **pricing,
            }
        )

        line = (
            f"{ServiceLifecycleService._label(item.name)} for {target.label}"
            f" from {frappe.utils.formatdate(on_date)}"
            + (f" under {contract}" if contract else "")
        )

        ServiceLifecycleService._write(
            doc, "Opened" if status == "Active" else "Prepared", line, notes, commit=_commit
        )

        return ServiceLifecycleService._outcome(doc)

    @staticmethod
    def _lock_target(scope, target):
        doctype = {
            "User": "MSP Client User",
            "Device": "MSP Managed Device",
            "Customer": "Customer",
        }[scope]
        frappe.db.sql(f"select name from `tab{doctype}` where name = %s for update", target)

    @staticmethod
    def _assignment(assignment):
        if not assignment:
            raise ValidationError("assignment is required.", "VALIDATION_ERROR")

        if not frappe.db.exists("MSP Service Assignment", assignment):
            raise NotFoundError(f"Service Assignment {assignment} not found.", "NOT_FOUND")

        # A locking/current read includes the parent and suspension children; a separate
        # name lock followed by a plain read could reuse an older transaction snapshot.
        return frappe.get_doc("MSP Service Assignment", assignment, for_update=True)

    @staticmethod
    def _day(effective_date, within_request=None):
        """The day the act takes effect, which may be one still to come.

        An act is the same act whether a request asked for it or somebody carried it out
        directly. A request cannot name a day before it was made; outside one, the past
        records what was already true in the world and the future what has been decided.
        """
        if within_request:
            return UserService._request_day(effective_date, within_request)

        return frappe.utils.getdate(effective_date or frappe.utils.today())

    @staticmethod
    def _planned_day(doc, effective_date):
        """The day something is meant to happen, which may well be ahead of us."""
        planned = frappe.utils.getdate(effective_date or frappe.utils.today())

        if doc.effective_start_date and planned < frappe.utils.getdate(doc.effective_start_date):
            raise ValidationError(
                f"This service started on {frappe.utils.formatdate(doc.effective_start_date)}; "
                "it cannot be removed before it began.",
                "VALIDATION_ERROR",
            )

        return planned

    @staticmethod
    def _quantity(quantity):
        wanted = frappe.utils.flt(1 if quantity is None else quantity)

        if wanted <= 0:
            raise ValidationError("Quantity must be greater than zero.", "VALIDATION_ERROR")

        return wanted

    @staticmethod
    def _service(service_item):
        """A catalogue entry a new service may be sold from."""
        if not service_item:
            raise ValidationError("service_item is required.", "VALIDATION_ERROR")

        item = frappe.db.get_value(
            "Item",
            service_item,
            ["name", "item_name", "disabled", "is_stock_item", "stock_uom"],
            as_dict=True,
        )

        if not item:
            raise NotFoundError(f"Service {service_item} not found.", "NOT_FOUND")

        definition = ServiceDefinitionService.for_item(item.name)

        # what may be opened for somebody new is the one question the MSP definition answers;
        # a service already running is never re-checked against it
        if not ServiceDefinitionService.is_ready(item.name, definition=definition):
            blockers = ServiceDefinitionService.blockers(item.name, definition=definition)
            code = blockers[0] if blockers else "MSP_SERVICE_NOT_AVAILABLE"
            raise ValidationError(
                msp_catalogue.BLOCKERS.get(
                    code,
                    f"{item.item_name or item.name} is not available in Nexgen MSP.",
                ),
                code,
            )

        item.service_scope = (definition.service_scope if definition else None) or "Both"

        return item

    @staticmethod
    def _scope(item, target_scope):
        """Where this period is really provided, which the catalogue has to allow."""
        scope = target_scope or (
            item.service_scope if item.service_scope in TARGET_SCOPES else None
        )

        if not scope:
            raise ValidationError(
                f"{item.item_name or item.name} can be sold to a user, to a device or to the "
                "company itself; say which one.",
                "VALIDATION_ERROR",
            )

        if scope not in TARGET_SCOPES:
            raise ValidationError(
                f"'{scope}' is not a target a service can be provided to.", "VALIDATION_ERROR"
            )

        allowed = assignments.scopes_allowed_for(item.service_scope)

        if allowed and scope not in allowed:
            raise ValidationError(
                f"{item.name} is a {assignments.SCOPE_PHRASE[item.service_scope]} service and "
                f"cannot be assigned at {scope} scope.",
                "VALIDATION_ERROR",
            )

        return scope

    @staticmethod
    def _target(customer, scope, client_user, managed_device):
        """What the service is for: a person, a machine, or the company itself.

        A customer service has no third record to point at. The company is already on the
        assignment, so the target is that company — which is also what makes it the row to
        lock, and the row the duplicate check reads.
        """
        if scope == "Customer":
            if client_user or managed_device:
                raise ValidationError(
                    "A customer service carries no user and no device.", "VALIDATION_ERROR"
                )

            company = frappe.db.get_value(
                "Customer", customer, ["name", "customer_name", "disabled"], as_dict=True
            )

            if not company:
                raise NotFoundError(f"Customer {customer} not found.", "NOT_FOUND")

            company.label = company.customer_name or company.name

            # the catalogue already refuses to offer anything to a disabled company, and the
            # screen is not the only way in: a direct call has to meet the same answer
            if frappe.utils.cint(company.disabled):
                raise ValidationError(
                    f"{company.label} is disabled and cannot be sold a new service.",
                    "VALIDATION_ERROR",
                )

            return company

        if scope == "User":
            if managed_device:
                raise ValidationError(
                    "A user service carries no device.", "VALIDATION_ERROR"
                )

            if not client_user:
                raise ValidationError(
                    "client_user is required for a user service.", "VALIDATION_ERROR"
                )

            person = frappe.db.get_value(
                "MSP Client User",
                client_user,
                ["name", "customer", "lifecycle_status", "full_name"],
                as_dict=True,
            )

            if not person:
                raise NotFoundError(f"Client User {client_user} not found.", "NOT_FOUND")

            if person.customer != customer:
                raise ValidationError(
                    f"{client_user} belongs to {person.customer}, not {customer}.",
                    "VALIDATION_ERROR",
                )

            if person.lifecycle_status not in ACTIVATABLE_USER_LIFECYCLE:
                raise ValidationError(
                    f"{person.full_name or client_user} is {person.lifecycle_status.lower()} "
                    "and cannot be given a new service.",
                    "VALIDATION_ERROR",
                )

            person.label = person.full_name or person.name

            return person

        if client_user:
            raise ValidationError("A device service carries no user.", "VALIDATION_ERROR")

        if not managed_device:
            raise ValidationError(
                "managed_device is required for a device service.", "VALIDATION_ERROR"
            )

        device = frappe.db.get_value(
            "MSP Managed Device",
            managed_device,
            ["name", "customer", "status", "hostname"],
            as_dict=True,
        )

        if not device:
            raise NotFoundError(f"Managed Device {managed_device} not found.", "NOT_FOUND")

        if device.customer != customer:
            raise ValidationError(
                f"{managed_device} belongs to {device.customer}, not {customer}.",
                "VALIDATION_ERROR",
            )

        if device.status not in ACTIVATABLE_DEVICE_STATUSES:
            raise ValidationError(
                f"{device.hostname or managed_device} is {device.status.lower()} and cannot "
                "take a new service.",
                "VALIDATION_ERROR",
            )

        device.label = device.hostname or device.name

        return device

    @staticmethod
    def _contract(customer, service_item, on_date=None):
        """The active contract covering this service on that day, when one exists.

        Coverage informs billing but never decides whether an operational service period may
        be recorded. ``None`` therefore means "review billing", not "refuse the action".
        """
        on_date = frappe.utils.getdate(on_date or frappe.utils.today())

        rows = frappe.db.sql(
            """
            select c.name, c.title, c.status, c.start_date, c.end_date
            from `tabMSP Contract` c
            join `tabMSP Contract Service` cs on cs.parent = c.name
            where c.customer = %(customer)s and cs.service_item = %(item)s
            order by c.start_date desc
            """,
            {"customer": customer, "item": service_item},
            as_dict=True,
        )

        def holds(row):
            return frappe.utils.getdate(row.start_date) <= on_date and (
                not row.end_date or frappe.utils.getdate(row.end_date) >= on_date
            )

        live = next((row for row in rows if row.status == "Active" and holds(row)), None)

        if live:
            return live.title or live.name

        legacy = ServiceLifecycleService._profile_offer(customer, service_item)

        if legacy:
            return legacy

        return None

    @staticmethod
    def _profile_offer(customer, service_item):
        """What a customer older than contracts is offered, read off their profile."""
        profile = frappe.db.get_value(
            "MSP Customer Profile",
            {"customer": customer},
            ["name", "contract_status"],
            as_dict=True,
        )

        if not profile or profile.contract_status != "Active":
            return None

        eligible = frappe.db.exists(
            "MSP Service Eligibility",
            {
                "parenttype": "MSP Customer Profile",
                "parent": profile.name,
                "service_item": service_item,
                "is_eligible": 1,
            },
        )

        return profile.name if eligible else None

    @staticmethod
    def _rate(customer, service_item, on_date, agreed_rate=None, rate_override_reason=None):
        """What this service is sold at, and where that number comes from.

        A rate the customer negotiated wins, then the rate in force on the contract's price
        list, then a price written for this customer alone. An administrator may override all
        three, but only out loud: the reason is stored with the number, because it is the one
        rate Billing takes literally.
        """
        if agreed_rate not in (None, ""):
            rate = frappe.utils.flt(agreed_rate)

            if rate < 0:
                raise ValidationError("Agreed Rate cannot be negative.", "VALIDATION_ERROR")

            if not (rate_override_reason or "").strip():
                raise ValidationError(
                    "A manual rate needs a reason on file.", "VALIDATION_ERROR"
                )

            return {
                "price_source": "Manual Override",
                "agreed_rate": rate,
                "rate_override_reason": rate_override_reason.strip(),
            }

        if ServiceLifecycleService._negotiated_rate(customer, service_item, on_date):
            return {"price_source": "Contract"}

        price = ContractService.current_rate(customer, service_item, on_date)

        if price and frappe.utils.flt(price.price_list_rate):
            return {"price_source": "Contract"}

        if ServiceLifecycleService._customer_price(customer, service_item, on_date):
            return {"price_source": "Item Price"}

        # Operations must reflect reality even before the commercial setup is complete.
        # Billing will flag this assignment as missing a rate when somebody prepares a run.
        return {"price_source": "Unpriced"}

    @staticmethod
    def _negotiated_rate(customer, service_item, on_date):
        """A rate written into the customer's own eligibility grid, if there is one."""
        rows = frappe.db.sql(
            """
            select se.negotiated_rate
            from `tabMSP Service Eligibility` se
            join `tabMSP Customer Profile` profile on profile.name = se.parent
            where profile.customer = %(customer)s
              and se.parenttype = 'MSP Customer Profile'
              and se.service_item = %(item)s
              and se.is_eligible = 1
              and ifnull(se.negotiated_rate, 0) > 0
              and (se.valid_from is null or se.valid_from <= %(on_date)s)
              and (se.valid_upto is null or se.valid_upto >= %(on_date)s)
            """,
            {"customer": customer, "item": service_item, "on_date": on_date},
            pluck=True,
        )

        return frappe.utils.flt(rows[0]) if rows else None

    @staticmethod
    def _customer_price(customer, service_item, on_date):
        """A selling price written for this customer and still in force on the day.

        Narrowed to the list and the money the contract is drawn in, so that opening a
        service and billing it ask the same question and get the same number.
        """
        return pricing.customer_price(
            customer,
            service_item,
            on_date,
            price_list=ContractService._price_list(customer, service_item, on_date),
        )

    @staticmethod
    def _confirm_rate(doc, on_date):
        """A prepared service still has to be sellable on the day it really starts."""
        if doc.price_source == "Manual Override":
            if doc.agreed_rate is None or not (doc.rate_override_reason or "").strip():
                raise ValidationError(
                    "This service carries a manual rate without a number or a reason.",
                    "VALIDATION_ERROR",
                )

            return

        ServiceLifecycleService._rate(doc.customer, doc.service_item, on_date)

    @staticmethod
    def _open_assignment(customer, service_item, scope, target, on_date=None):
        """The period this exact service already has on this exact target on a given day.

        The target is the whole question: the same service runs on two machines of the same
        person at once, and a device service never answers for the person holding the device.

        The day is the other half of it. A period closed for a day still to come is being
        provided until that day, and its status says Ended from the moment somebody dates
        the close — so reading the status alone let a second period open over the tail of
        the first. A period that really ran out is no longer in the way, which is how a
        legitimate follow-on period is still opened.
        """
        day = frappe.utils.getdate(on_date or frappe.utils.today())
        params = {
            "customer": customer,
            "service_item": service_item,
            "scope": scope,
            "open": OPEN_ASSIGNMENT_STATUSES,
            "on_date": day,
        }
        conditions = [
            "customer = %(customer)s",
            "service_item = %(service_item)s",
            "assignment_scope = %(scope)s",
            "(operational_status in %(open)s "
            "or (operational_status = 'Ended' and effective_end_date >= %(on_date)s))",
        ]
        if scope in TARGET_FIELD:
            conditions.append(f"{TARGET_FIELD[scope]} = %(target)s")
            params["target"] = target

        # _open holds the owning target lock first, including when no assignment exists.
        # Use a current/locking read after any wait: pricing may already have established
        # a repeatable-read snapshot which predates the other opener's committed insert.
        found = frappe.db.sql(
            f"select name from `tabMSP Service Assignment` "
            f"where {' and '.join(conditions)} limit 1 for update",
            params,
        )
        return found[0][0] if found else None

    @staticmethod
    def _after_start(doc, on_date):
        if doc.effective_start_date and on_date < frappe.utils.getdate(doc.effective_start_date):
            raise ValidationError(
                f"This service started on {frappe.utils.formatdate(doc.effective_start_date)}; "
                "nothing can be dated before that day.",
                "VALIDATION_ERROR",
            )

    @staticmethod
    def _after_invoices(doc, on_date, confirm_billed=0, notes=None):
        """Record that an act crossed an invoice boundary without stopping the act.

        ``confirm_billed`` remains accepted for older API callers but is deliberately ignored:
        an issued invoice is never rewritten, and an operational change is never refused.
        """
        billed_to = UserService._billed_to(doc.name)

        if not billed_to or on_date > frappe.utils.getdate(billed_to):
            return notes

        remark = f"Recorded behind an invoice covering up to {frappe.utils.formatdate(billed_to)}."

        return f"{notes} — {remark}" if notes else remark

    @staticmethod
    def _label(service_item):
        return frappe.db.get_value("Item", service_item, "item_name") or service_item

    @staticmethod
    def _write(doc, action, line, note, *, commit=True):
        """Save the act, and leave it readable where people actually look.

        The note goes to the person or the machine, never over the assignment's own note:
        what was written when the service was opened stays what it was.
        """
        doc.flags.via_service_lifecycle = True
        doc.save(ignore_permissions=True)
        doc.add_comment("Comment", f"{action} by {frappe.session.user} — {line}.")
        remarks_util.on_assignment(doc, action, note)
        if commit:
            frappe.db.commit()

    @staticmethod
    def _outcome(doc):
        return {
            "name": doc.name,
            "customer": doc.customer,
            "service_item": doc.service_item,
            "assignment_scope": doc.assignment_scope,
            "client_user": doc.client_user,
            "managed_device": doc.managed_device,
            **assignments.current_state(doc, doc.get("suspension_log")),
            "quantity": doc.quantity,
            "effective_start_date": doc.effective_start_date,
            "effective_end_date": doc.effective_end_date,
        }
