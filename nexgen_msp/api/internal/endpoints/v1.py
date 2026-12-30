import frappe

from nexgen_msp.utils import device_holders as holders
from nexgen_msp.utils import remarks as remarks_util

from nexgen_msp.api.internal.services.request_comment_service import RequestCommentService
from nexgen_msp.api.internal.services.request_presentation_service import (
    RequestPresentationService,
)
from nexgen_msp.api.internal.services.request_service import RequestService
from nexgen_msp.utils.errors import NotFoundError
from nexgen_msp.utils.wrapper_error_decorator import handle_errors


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_request_filter_options():
    return RequestService.get_filter_options()


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_request_stats(
    search=None, status=None, priority=None, request_type=None, customer=None, scope=None
):
    return RequestService.get_stats(
        search=search,
        status=status,
        priority=priority,
        request_type=request_type,
        customer=customer,
        scope=scope,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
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
    return RequestService.list_requests(
        search=search,
        status=status,
        priority=priority,
        request_type=request_type,
        customer=customer,
        scope=scope,
        start=start,
        page_length=page_length,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_request(name=None):
    return RequestService.get_request(name=name)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_request_presentation(name=None):
    return RequestPresentationService.for_internal(name=name)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_request_comments(request=None, limit=None, before=None):
    return RequestCommentService.thread(request=request, limit=limit, before=before)


@frappe.whitelist(methods=["POST"])
@handle_errors
def post_request_comment(request=None, body=None, idempotency_key=None, mentions=None):
    return RequestCommentService.post(
        request=request, body=body, idempotency_key=idempotency_key, mentions=mentions
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_request_mentionable(request=None, search=None):
    return RequestCommentService.mentionable(request=request, search=search)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_customer_requests(customer=None, limit=30):
    return RequestService.list_customer_requests(customer=customer, limit=limit)


@frappe.whitelist(methods=["POST"])
@handle_errors
def run_request_action(name=None, action=None, reason=None, remaining_work_disposition=None, follow_up_owner=None):
    return RequestService.run_action(
        name=name, action=action, reason=reason,
        remaining_work_disposition=remaining_work_disposition, follow_up_owner=follow_up_owner,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def set_request_line_status(name=None, idx=None, line_status=None, reason=None):
    return RequestService.set_line_status(
        name=name, idx=idx, line_status=line_status, reason=reason
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def set_request_line_statuses(name=None, idxs=None, line_status=None, reason=None):
    return RequestService.set_line_statuses(
        name=name, idxs=idxs, line_status=line_status, reason=reason
    )


def _execution():
    from nexgen_msp.api.internal.services.request_execution_service import (
        RequestExecutionService,
    )

    return RequestExecutionService


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_request_execution_plan(name=None):
    return _execution().get_execution_plan(request=name)


@frappe.whitelist(methods=["POST"])
@handle_errors
def build_request_execution_plan(name=None):
    return _execution().build_execution_plan(request=name)


@frappe.whitelist(methods=["POST"])
@handle_errors
def execute_device_operation(
    work_order=None,
    effective_date=None,
    execution_holder=None,
    override_reason=None,
    notes=None,
    customer_note=None,
):
    return _execution().execute_device_operation(
        work_order=work_order,
        effective_date=effective_date,
        execution_holder=execution_holder,
        override_reason=override_reason,
        notes=notes,
        customer_note=customer_note,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def execute_service_action(
    work_order=None,
    effective_date=None,
    quantity=None,
    username=None,
    serial_number=None,
    notes=None,
    customer_note=None,
    confirm_billed=0,
    action=None,
    operation_code=None,
    service_item=None,
):
    return _execution().execute_service_action(
        work_order=work_order,
        effective_date=effective_date,
        quantity=quantity,
        username=username,
        serial_number=serial_number,
        notes=notes,
        customer_note=customer_note,
        confirm_billed=confirm_billed,
        action=action,
        operation_code=operation_code,
        service_item=service_item,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def execute_service_actions(work_orders=None, effective_date=None, confirm_billed=0):
    return _execution().execute_service_actions(
        work_orders=work_orders, effective_date=effective_date, confirm_billed=confirm_billed
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_requested_client_user(name=None):
    return _execution().get_requested(kind="client_user", name=name)


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_requested_client_user(name=None, values=None):
    return _execution().save_requested(kind="client_user", name=name, values=values)


@frappe.whitelist(methods=["POST"])
@handle_errors
def resolve_requested_client_user(name=None, mode=None, values=None, client_user=None):
    return _execution().resolve_requested(
        kind="client_user", name=name, mode=mode, values=values, target=client_user
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def cancel_requested_client_user(name=None, reason=None):
    return _execution().cancel_requested(kind="client_user", name=name, reason=reason)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_requested_device(name=None):
    return _execution().get_requested(kind="device", name=name)


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_requested_device(name=None, values=None):
    return _execution().save_requested(kind="device", name=name, values=values)


@frappe.whitelist(methods=["POST"])
@handle_errors
def resolve_requested_device(name=None, mode=None, values=None, managed_device=None, interfaces=None):
    return _execution().resolve_requested(
        kind="device",
        name=name,
        mode=mode,
        values=values,
        target=managed_device,
        interfaces=interfaces,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def cancel_requested_device(name=None, reason=None):
    return _execution().cancel_requested(kind="device", name=name, reason=reason)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_selectable_client_users(customer=None, search=None, limit=None):
    from nexgen_msp.api.internal.services.requested_client_user_service import (
        RequestedClientUserService,
    )

    RequestService._guard_internal()

    return RequestedClientUserService.selectable_client_user_page(customer, search, limit)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_selectable_devices(customer=None, search=None, limit=None):
    from nexgen_msp.api.internal.services.requested_device_service import RequestedDeviceService

    RequestService._guard_internal()

    return RequestedDeviceService.selectable_device_page(customer, search, limit)


@frappe.whitelist(methods=["POST"])
@handle_errors
def resolve_account_access(email=None, source=None, customers=None):
    return _team().resolve_access_references(email=email, source=source, customers=customers)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def audit_item_integrity(since=None, until=None, limit=None):
    from nexgen_msp.diagnostics import item_integrity

    return item_integrity.audit(since=since, until=until, limit=limit)


@frappe.whitelist(methods=["POST"])
@handle_errors
def restore_item_state(selections=None):
    from nexgen_msp.diagnostics import item_integrity

    return item_integrity.restore(selections=selections)


@frappe.whitelist(methods=["POST"])
@handle_errors
def settle_request_work_done_elsewhere(name=None):
    return _execution().settle_work_done_elsewhere(request=name)


@frappe.whitelist(methods=["POST"])
@handle_errors
def record_request_activity(name=None, subject_key=None, label=None, detail=None):
    return _execution().record_context_action(
        request=name,
        subject_key=subject_key,
        label=label,
        detail=detail,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def verify_work_item(work_order=None, checklist=None, customer_note=None, notes=None):
    return _execution().verify_work_item(
        work_order=work_order, checklist=checklist, customer_note=customer_note, notes=notes
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def complete_request(name=None):
    return _execution().complete_request(request=name)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_dashboard():
    from nexgen_msp.api.internal.services.dashboard_service import DashboardService

    return DashboardService.get_dashboard()


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_user_filter_options():
    from nexgen_msp.api.internal.services.user_service import UserService

    return UserService.get_filter_options()


EXPORT_COLUMNS = {
    "users": [
        ("full_name", "User"),
        ("username", "Username"),
        ("email", "Email"),
        ("department", "Department"),
        ("customer", "Customer"),
        ("lifecycle_status", "Status"),
        ("start_date", "In service since"),
        ("disabled_date", "Disabled on"),
        ("hostnames", "Devices"),
        ("serial_numbers", "Serial numbers"),
        ("device_type", "Device type"),
        ("current_devices", "Devices held"),
        # each side reads count, then names, then the date it started or ended
        ("active_services", "Active services"),
        ("services", "Services"),
        ("personal_services", "Personal services"),
        ("device_services", "Device services"),
        ("inactive_services", "Inactive services"),
        ("inactive_service_names", "Ended services"),
        ("open_requests", "Open requests"),
        ("last_billed_on", "Last billed on"),
        ("covered_until", "Billed up to"),
        ("remarks", "Internal notes"),
        ("name", "Reference"),
    ],
    "services": [
        ("service_name", "Service"),
        ("name", "ERPNext Item"),
        ("scope", "Scope"),
        ("stock_uom", "Unit"),
        ("invoice_label", "Invoice label"),
        ("msp_availability", "MSP availability"),
        ("erpnext_status", "ERPNext status"),
        ("open_assignments", "Open assignments"),
        ("customers", "Customers"),
        ("priced_contracts", "Priced contracts"),
        ("description", "Description"),
    ],
    "devices": [
        ("hostname", "Device"),
        ("device_type", "Type"),
        ("customer", "Customer"),
        ("user_name", "Held by"),
        ("holder_username", "Username"),
        ("user_department", "Department"),
        ("user_status", "Holder status"),
        ("status", "Status"),
        ("serial_number", "Serial number"),
        ("manufacturer", "Manufacturer"),
        ("model", "Model"),
        ("operating_system", "Operating system"),
        ("assigned_date", "In service since"),
        ("retired_date", "Retired on"),
        ("last_billed_on", "Last billed on"),
        ("covered_until", "Billed up to"),
        ("previous_holders", "Previous holders"),
        ("services", "Services"),
        ("inactive_service_names", "Ended services"),
        ("active_services", "Active services"),
        ("inactive_services", "Inactive services"),
        ("remarks", "Internal notes"),
        ("name", "Reference"),
    ],
    "requests": [
        ("name", "Request"),
        ("customer", "Customer"),
        ("request_type", "Type"),
        ("status", "Status"),
        ("priority", "Priority"),
        ("source", "Source"),
        ("requester", "Raised by"),
        ("users", "People"),
        ("line_count", "Lines"),
        ("pending_lines", "Pending"),
        ("creation", "Raised on"),
        ("modified", "Last updated"),
        ("billing_run", "Billing run"),
    ],
}

# a sheet is read once and kept, so it carries the whole filtered set, not one page.
# The listing services cap a page on purpose, so the export walks the pages instead of
# asking for a size they would clamp back down.
EXPORT_LIMIT = 20000
EXPORT_PAGE = 200


def _collect(fetch, **filters):
    rows = []

    while len(rows) < EXPORT_LIMIT:
        page = fetch(start=len(rows), page_length=EXPORT_PAGE, **filters)
        batch = page["rows"]
        rows.extend(batch)

        if len(batch) < EXPORT_PAGE or not page.get("has_more"):
            break

    return rows


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def export_users(
    search=None, customer=None, status=None, department=None, service=None, coverage=None,
    columns=None, service_columns=None,
):
    from nexgen_msp.api.internal.services.user_service import UserService
    from nexgen_msp.utils import export_columns, listing_export

    rows = _collect(
        UserService.list_users, search=search, customer=customer, status=status,
        department=department, service=service, coverage=coverage,
    )

    for row in rows:
        row["remarks"] = remarks_util.joined("MSP Client User", row["name"])

    chosen = export_columns.chosen(EXPORT_COLUMNS["users"], columns)
    # one block of columns per service, only when the sheet was asked to carry them
    if export_columns.parse(service_columns):
        held = export_columns.of_people([row["name"] for row in rows])
        chosen += export_columns.service_columns(rows, held, service_columns)

    return listing_export.respond("users.xlsx", "Users", chosen, rows)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def export_devices(
    search=None, customer=None, status=None, device_type=None, coverage=None,
    columns=None, service_columns=None,
):
    from nexgen_msp.utils import export_columns, listing_export

    rows = _collect(
        _devices().list_devices, search=search, customer=customer, status=status,
        device_type=device_type, coverage=coverage,
    )

    for row in rows:
        row["remarks"] = remarks_util.joined("MSP Managed Device", row["name"])
        # who held it before, so a sheet tells the whole story of the machine
        row["previous_holders"] = " | ".join(
            f"{spell.full_name or spell.client_user}"
            f" ({spell.from_date or '?'} → {spell.to_date or 'now'})"
            for spell in holders.history(row["name"])
        )

    chosen = export_columns.chosen(EXPORT_COLUMNS["devices"], columns)
    if export_columns.parse(service_columns):
        running = export_columns.of_devices([row["name"] for row in rows])
        chosen += export_columns.service_columns(rows, running, service_columns)

    return listing_export.respond("devices.xlsx", "Devices", chosen, rows)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def export_requests(
    search=None, status=None, priority=None, request_type=None, customer=None, scope=None,
    columns=None,
):
    from nexgen_msp.utils import export_columns, listing_export

    rows = _collect(
        RequestService.list_requests, search=search, status=status, priority=priority,
        request_type=request_type, customer=customer, scope=scope,
    )

    return listing_export.respond(
        "requests.xlsx", "Requests", export_columns.chosen(EXPORT_COLUMNS["requests"], columns), rows
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_user_stats(search=None, customer=None, status=None, department=None, service=None,
                   coverage=None):
    from nexgen_msp.api.internal.services.user_service import UserService

    return UserService.get_stats(search=search, customer=customer, status=status,
                                 department=department, service=service, coverage=coverage)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_users(
    search=None,
    customer=None,
    status=None,
    department=None,
    service=None,
    coverage=None,
    start=0,
    page_length=20,
):
    from nexgen_msp.api.internal.services.user_service import UserService

    return UserService.list_users(
        search=search,
        customer=customer,
        status=status,
        department=department,
        service=service,
        coverage=coverage,
        start=start,
        page_length=page_length,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def delete_client_user(name=None):
    from nexgen_msp.api.internal.services.user_service import UserService

    return UserService.delete_client_user(name=name)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_user(name=None):
    from nexgen_msp.api.internal.services.user_service import UserService

    return UserService.get_user(name=name)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_user_history(name=None, limit=50):
    from nexgen_msp.api.internal.services.user_360_service import User360Service

    return User360Service.get_user_history(name=name, limit=limit)


@frappe.whitelist(methods=["POST"])
@handle_errors
def assign_user_service(
    client_user=None,
    service_item=None,
    effective_date=None,
    device_mode=None,
    managed_device=None,
    hostname=None,
    device_type=None,
    interfaces=None,
    serial_number=None,
    username=None,
    notes=None,
    source_request=None,
    target_scope=None,
):
    from nexgen_msp.api.internal.services.user_service import UserService

    return UserService.assign_service(
        client_user=client_user,
        service_item=service_item,
        effective_date=effective_date,
        device_mode=device_mode,
        managed_device=managed_device,
        hostname=hostname,
        device_type=device_type,
        interfaces=interfaces,
        serial_number=serial_number,
        username=username,
        notes=notes,
        source_request=source_request,
        target_scope=target_scope,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def change_user_service(
    assignment=None,
    action=None,
    effective_date=None,
    notes=None,
    source_request=None,
    confirm_billed=0,
    quantity=None,
    service_item=None,
):
    from nexgen_msp.api.internal.services.user_service import UserService

    return UserService.change_service(
        assignment=assignment,
        action=action,
        effective_date=effective_date,
        notes=notes,
        source_request=source_request,
        confirm_billed=confirm_billed,
        quantity=quantity,
        service_item=service_item,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_contract_options():
    from nexgen_msp.api.internal.services.contract_service import ContractService

    return ContractService.get_options()


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_contracts():
    from nexgen_msp.api.internal.services.contract_service import ContractService

    return ContractService.list_contracts()


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_contract(customer=None):
    from nexgen_msp.api.internal.services.contract_service import ContractService

    return ContractService.get_contract(customer=customer)


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_contract(customer=None, profile=None, services=None):
    from nexgen_msp.api.internal.services.contract_service import ContractService

    return ContractService.save_contract(customer=customer, profile=profile, services=services)


def _billing():
    from nexgen_msp.api.internal.services.billing_service import BillingService

    return BillingService


@frappe.whitelist(methods=["POST"])
@handle_errors
def revalidate_billing_run(name=None):
    return _billing().revalidate(name=name)


@frappe.whitelist(methods=["POST"])
@handle_errors
def remove_from_billing_run(name=None, service_assignment=None):
    return _billing().remove_from_run(name=name, service_assignment=service_assignment)


@frappe.whitelist(methods=["POST"])
@handle_errors
def approve_billing_run(name=None):
    return _billing().approve(name=name)


@frappe.whitelist(methods=["POST"])
@handle_errors
def cancel_billing_run(name=None, reason=None):
    return _billing().cancel(name=name, reason=reason)


@frappe.whitelist(methods=["POST"])
@handle_errors
def reconcile_billing_run(name=None, apply=0):
    from nexgen_msp.api.internal.services.billing import accounting

    return accounting.reconcile_run(name=name, apply=apply)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_billing_invoice(name=None):
    return _billing().invoice_view(name=name)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def billing_period_status(contract=None, period_start=None, period_end=None):
    return _billing().period_status(
        contract=contract, period_start=period_start, period_end=period_end
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_exchange_preview(name=None):
    return _billing().exchange_preview(name=name)


@frappe.whitelist(methods=["POST"])
@handle_errors
def finalise_billing_run(name=None, dimensions=None, exchange_rate=None):
    return _billing().finalise(name=name, dimensions=dimensions, exchange_rate=exchange_rate)


@frappe.whitelist(methods=["POST"])
@handle_errors
def invoice_billing_run(name=None, dimensions=None, exchange_rate=None):
    return _billing().create_invoice(
        name=name, dimensions=dimensions, exchange_rate=exchange_rate
    )


def _dimensions():
    from nexgen_msp.api.internal.services.accounting_dimension_service import (
        AccountingDimensionService,
    )

    return AccountingDimensionService


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_invoice_dimensions():
    return _dimensions().catalogue()


@frappe.whitelist(methods=["POST"])
@handle_errors
def create_cost_center(cost_center_name=None):
    return _dimensions().create_cost_center(cost_center_name=cost_center_name)


@frappe.whitelist(methods=["POST"])
@handle_errors
def add_user_device(
    client_user=None,
    hostname=None,
    device_type=None,
    interfaces=None,
    assigned_date=None,
    serial_number=None,
    remarks=None,
    source_request=None,
    manufacturer=None,
    model=None,
    operating_system=None,
):
    from nexgen_msp.api.internal.services.user_service import UserService

    return UserService.add_device(
        client_user=client_user,
        hostname=hostname,
        device_type=device_type,
        interfaces=interfaces,
        assigned_date=assigned_date,
        serial_number=serial_number,
        remarks=remarks,
        source_request=source_request,
        manufacturer=manufacturer,
        model=model,
        operating_system=operating_system,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def create_client_user(
    customer=None,
    full_name=None,
    department=None,
    email=None,
    username=None,
    start_date=None,
    remarks=None,
    source_request=None,
):
    from nexgen_msp.api.internal.services.user_service import UserService

    return UserService.create_client_user(
        customer=customer,
        full_name=full_name,
        department=department,
        email=email,
        username=username,
        start_date=start_date,
        remarks=remarks,
        source_request=source_request,
    )


def _devices():
    from nexgen_msp.api.internal.services.device_service import DeviceService

    return DeviceService


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_device_filter_options():
    return _devices().get_filter_options()


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_device_stats(search=None, customer=None, status=None, device_type=None, coverage=None):
    return _devices().get_stats(
        search=search,
        customer=customer,
        status=status,
        device_type=device_type,
        coverage=coverage,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_devices(
    search=None, customer=None, status=None, device_type=None, coverage=None, start=0, page_length=20
):
    return _devices().list_devices(
        search=search,
        customer=customer,
        status=status,
        device_type=device_type,
        coverage=coverage,
        start=start,
        page_length=page_length,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_device_context(device=None):
    return _devices().get_device_context(device=device)


@frappe.whitelist(methods=["POST"])
@handle_errors
def add_remark(doctype=None, name=None, note=None):
    return remarks_util.append(doctype=doctype, name=name, note=note)


@frappe.whitelist(methods=["POST"])
@handle_errors
def delete_device(device=None):
    return _devices().delete_device(device=device)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_device(device=None):
    return _devices().get_device(device=device)


@frappe.whitelist(methods=["POST"])
@handle_errors
def assign_device_service(
    device=None,
    service_item=None,
    effective_date=None,
    notes=None,
    source_request=None,
    serial_number=None,
    username=None,
):
    return _devices().assign_device_service(
        device=device,
        service_item=service_item,
        effective_date=effective_date,
        notes=notes,
        source_request=source_request,
        serial_number=serial_number,
        username=username,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def update_managed_device(
    device=None,
    hostname=None,
    device_type=None,
    serial_number=None,
    assigned_date=None,
    interfaces=None,
    remarks=None,
    model=None,
    operating_system=None,
    manufacturer=None,
):
    return _devices().update_device(
        device=device,
        hostname=hostname,
        device_type=device_type,
        serial_number=serial_number,
        assigned_date=assigned_date,
        interfaces=interfaces,
        remarks=remarks,
        model=model,
        operating_system=operating_system,
        manufacturer=manufacturer,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_customer_devices(customer=None, exclude_holder=None):
    return _devices().list_customer_devices(customer=customer, exclude_holder=exclude_holder)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def find_device_hostname(customer=None, hostname=None):
    return _devices().find_hostname(customer=customer, hostname=hostname)


def _authority():
    from nexgen_msp.api.internal.services.authority_service import AuthorityService

    return AuthorityService


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_account_rights(user=None, customer=None):
    return _authority().get_account_rights(user=user, customer=customer)


@frappe.whitelist(methods=["POST"])
@handle_errors
def set_account_rights(user=None, rights=None, customer=None):
    return _authority().set_account_rights(user=user, rights=rights, customer=customer)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_customer_authority(customer=None):
    return _authority().get_authority(customer=customer)


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_customer_authority(customer=None, enabled=1, approvers=None):
    return _authority().save_authority(customer=customer, enabled=enabled, approvers=approvers)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def find_device_serial(serial_number=None, exclude=None):
    return _devices().find_serial(serial_number=serial_number, exclude=exclude)


@frappe.whitelist(methods=["POST"])
@handle_errors
def hand_over_device(device=None, client_user=None, on_date=None, note=None):
    return _devices().hand_over_device(
        device=device, client_user=client_user, on_date=on_date, note=note
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def change_device_status(
    device=None,
    action=None,
    status=None,
    effective_date=None,
    assigned_client_user=None,
    notes=None,
    end_services=0,
):
    return _devices().change_device_status(
        device=device,
        action=action,
        status=status,
        effective_date=effective_date,
        assigned_client_user=assigned_client_user,
        notes=notes,
        end_services=end_services,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def create_managed_device(
    customer=None,
    hostname=None,
    device_type=None,
    serial_number=None,
    assigned_client_user=None,
    assigned_date=None,
    interfaces=None,
    remarks=None,
    source_request=None,
    manufacturer=None,
    model=None,
    operating_system=None,
):
    return _devices().create_device(
        customer=customer,
        hostname=hostname,
        device_type=device_type,
        serial_number=serial_number,
        assigned_client_user=assigned_client_user,
        assigned_date=assigned_date,
        interfaces=interfaces,
        remarks=remarks,
        source_request=source_request,
        manufacturer=manufacturer,
        model=model,
        operating_system=operating_system,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_customer_users(customer=None):
    return _devices().list_customer_users(customer=customer)


def _device_lifecycle():
    from nexgen_msp.api.internal.services.device_lifecycle_service import DeviceLifecycleService

    return DeviceLifecycleService


@frappe.whitelist(methods=["POST"])
@handle_errors
def assign_device(device=None, client_user=None, effective_date=None, note=None):
    return _device_lifecycle().assign(
        device=device, client_user=client_user, effective_date=effective_date, note=note
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def transfer_device(device=None, client_user=None, effective_date=None, note=None):
    return _device_lifecycle().transfer(
        device=device, client_user=client_user, effective_date=effective_date, note=note
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def repossess_device(device=None, effective_date=None, note=None):
    return _device_lifecycle().repossess(device=device, effective_date=effective_date, note=note)


@frappe.whitelist(methods=["POST"])
@handle_errors
def retire_device(device=None, effective_date=None, note=None, end_services=0):
    return _device_lifecycle().retire(
        device=device,
        effective_date=effective_date,
        note=note,
        end_services=end_services,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def reinstate_device(device=None, effective_date=None, client_user=None, note=None):
    return _device_lifecycle().reinstate(
        device=device, effective_date=effective_date, client_user=client_user, note=note
    )


def _service_availability():
    from nexgen_msp.api.internal.services.service_availability_service import (
        ServiceAvailabilityService,
    )

    return ServiceAvailabilityService


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def user_service_availability(client_user=None):
    return _service_availability().for_user(client_user=client_user)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def device_service_availability(managed_device=None):
    return _service_availability().for_device(managed_device=managed_device)


def _customers():
    from nexgen_msp.api.internal.services.customer_service import CustomerService

    return CustomerService


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def customer_service_availability(customer=None):
    return _customers().service_availability(customer=customer)


@frappe.whitelist(methods=["POST"])
@handle_errors
def assign_customer_service(
    customer=None,
    service_item=None,
    effective_date=None,
    quantity=None,
    notes=None,
    source_request=None,
    agreed_rate=None,
    rate_override_reason=None,
):
    return _customers().assign_service(
        customer=customer,
        service_item=service_item,
        effective_date=effective_date,
        quantity=quantity,
        notes=notes,
        source_request=source_request,
        agreed_rate=agreed_rate,
        rate_override_reason=rate_override_reason,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def change_customer_service(
    assignment=None,
    action=None,
    effective_date=None,
    notes=None,
    source_request=None,
    confirm_billed=0,
    quantity=None,
    service_item=None,
    agreed_rate=None,
    rate_override_reason=None,
):
    return _customers().change_service(
        assignment=assignment,
        action=action,
        effective_date=effective_date,
        notes=notes,
        source_request=source_request,
        confirm_billed=confirm_billed,
        quantity=quantity,
        service_item=service_item,
        agreed_rate=agreed_rate,
        rate_override_reason=rate_override_reason,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_dashboard_kpi_rows(kpi=None, start=0, page_length=20):
    from nexgen_msp.api.internal.services.dashboard_service import DashboardService

    return DashboardService.list_kpi_rows(kpi=kpi, start=start, page_length=page_length)


def _catalogue():
    from nexgen_msp.api.internal.services.catalogue_service import CatalogueService

    return CatalogueService


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_catalogue_options():
    return _catalogue().get_options()


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_services(search=None, scope=None, status=None):
    return _catalogue().list_services(search=search, scope=scope, status=status)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def export_services(search=None, scope=None, status=None, columns=None):
    from nexgen_msp.utils import export_columns, listing_export

    rows = _catalogue().list_services(search=search, scope=scope, status=status)

    return listing_export.respond(
        "services.xlsx", "Services", export_columns.chosen(EXPORT_COLUMNS["services"], columns), rows
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def search_catalogue_items(search=None, start=0, page_length=20):
    return _catalogue().search_catalogue_items(search=search, start=start, page_length=page_length)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_item_msp_compatibility(item=None):
    return _catalogue().get_item_msp_compatibility(item=item)


@frappe.whitelist(methods=["POST"])
@handle_errors
def enable_item_for_msp(
    item=None,
    scope=None,
    invoice_label=None,
    item_name=None,
    description=None,
    enable_item=0,
    allow_sales=0,
    add_month_uom=0,
    fix_month_factor=0,
    seen=None,
):
    return _catalogue().enable_item_for_msp(
        item=item,
        scope=scope,
        invoice_label=invoice_label,
        item_name=item_name,
        description=description,
        enable_item=enable_item,
        allow_sales=allow_sales,
        add_month_uom=add_month_uom,
        fix_month_factor=fix_month_factor,
        seen=seen,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def create_msp_service(
    item_code=None, item_name=None, scope=None, invoice_label=None, description=None
):
    return _catalogue().create_msp_service(
        item_code=item_code,
        item_name=item_name,
        scope=scope,
        invoice_label=invoice_label,
        description=description,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def remove_service_from_msp(item=None, mode="keep", effective_date=None, reason=None):
    return _catalogue().remove_service_from_msp(
        item=item, mode=mode, effective_date=effective_date, reason=reason
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_service(name=None):
    return _catalogue().get_service(name=name)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_contract_rates(customer=None, service_item=None):
    from nexgen_msp.api.internal.services.contract_service import ContractService

    return ContractService.list_rates(customer=customer, service_item=service_item)


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_contract_rate(
    customer=None,
    service_item=None,
    rate=None,
    valid_from=None,
    valid_upto=None,
    note=None,
    name=None,
    discount_percent=0,
):
    from nexgen_msp.api.internal.services.contract_service import ContractService

    return ContractService.save_rate(
        customer=customer,
        service_item=service_item,
        rate=rate,
        valid_from=valid_from,
        valid_upto=valid_upto,
        note=note,
        name=name,
        discount_percent=discount_percent,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def delete_contract_rate(name=None):
    from nexgen_msp.api.internal.services.contract_service import ContractService

    return ContractService.delete_rate(name=name)


@frappe.whitelist(methods=["POST"])
@handle_errors
def set_service_eligibility(customer=None, service_item=None, is_eligible=None):
    from nexgen_msp.api.internal.services.contract_service import ContractService

    return ContractService.set_eligibility(
        customer=customer, service_item=service_item, is_eligible=is_eligible
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def submit_invoice_billing_run(name=None, notify=1, recipients=None):
    return _billing().submit_invoice(name=name, notify=notify, recipients=recipients)


def _invoices():
    from nexgen_msp.api.internal.services import sales_invoice_service

    return sales_invoice_service


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def billing_workspace(tab="runs", search=None, status=None, page=1, page_length=20):
    from nexgen_msp.api.internal.services.billing import workspace

    return workspace.workspace(
        tab=tab, search=search, status=status, page=page, page_length=page_length
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def billing_run_view(name=None):
    from nexgen_msp.api.internal.services.billing import run_view

    return run_view.run_view(name=name)


def _wizard():
    from nexgen_msp.api.internal.services.billing import wizard

    return wizard


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def billing_operation_context(
    kind="period", contract=None, period_start=None, period_end=None, against=None
):
    return _wizard().context(
        kind=kind,
        contract=contract,
        period_start=period_start,
        period_end=period_end,
        against=against,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def billing_operation_services(
    kind="period", contract=None, period_start=None, period_end=None, against=None,
    scope="detected",
):
    return _wizard().services(
        kind=kind,
        contract=contract,
        period_start=period_start,
        period_end=period_end,
        against=against,
        scope=scope,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def billing_credit_preview(
    contract=None,
    against=None,
    include=None,
    scope="detected",
    period_start=None,
    period_end=None,
):
    return _wizard().credit_preview(
        contract=contract,
        against=against,
        include=include,
        scope=scope,
        period_start=period_start,
        period_end=period_end,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def billing_operation_accounting(contract=None):
    return _wizard().accounting(contract=contract)


@frappe.whitelist(methods=["POST"])
@handle_errors
def create_billing_operation(
    kind="period",
    contract=None,
    period_start=None,
    period_end=None,
    include=None,
    dimensions=None,
    exchange_rate=None,
    discount_percent=0,
    reason=None,
    against=None,
    draft_invoice=0,
    expected_total=None,
    scope="detected",
):
    return _wizard().create(
        kind=kind,
        contract=contract,
        period_start=period_start,
        period_end=period_end,
        include=include,
        dimensions=dimensions,
        exchange_rate=exchange_rate,
        discount_percent=discount_percent,
        reason=reason,
        against=against,
        draft_invoice=draft_invoice,
        expected_total=expected_total,
        scope=scope,
    )




@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_sales_invoice_detail(name=None):
    return _invoices().invoice_detail(name=name)


def _invoice_email():
    from nexgen_msp.api.internal.services.invoice_email_service import InvoiceEmailService

    return InvoiceEmailService


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_sales_invoice_email_recipients(name=None):
    return _invoice_email().recipients(name=name)


@frappe.whitelist(methods=["GET"])
@handle_errors
def download_sales_invoice_email_pdf(name=None):
    return _invoice_email().preview_pdf(name=name)


@frappe.whitelist(methods=["POST"])
@handle_errors
def send_sales_invoice_email(
    name=None, recipients=None, request_id=None, to=None, cc=None, subject=None, message=None
):
    return _invoice_email().send(
        name=name, recipients=recipients, request_id=request_id, to=to, cc=cc,
        subject=subject, message=message,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_sales_invoice_email_history(name=None):
    return _invoice_email().history(name=name)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_coverage_evidence(customer=None, period_start=None, period_end=None):
    return _billing().coverage_evidence(
        customer=customer, period_start=period_start, period_end=period_end
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def preview_past_coverage(
    contract=None, period_start=None, period_end=None, invoice_date=None
):
    return _billing().coverage_preview(
        contract=contract,
        period_start=period_start,
        period_end=period_end,
        invoice_date=invoice_date,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def record_past_coverage(
    contract=None,
    period_start=None,
    period_end=None,
    statement=None,
    sales_invoice=None,
    invoice_date=None,
    attested=None,
):
    return _billing().record_past_coverage(
        contract=contract,
        period_start=period_start,
        period_end=period_end,
        statement=statement,
        sales_invoice=sales_invoice,
        invoice_date=invoice_date,
        attested=attested,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_invoice_recipients(name=None):
    return _billing().invoice_recipients(name=name)


def _agreements():
    from nexgen_msp.api.internal.services.msp_contract_service import MSPContractService

    return MSPContractService


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_msp_contract_options(customer=None):
    return _agreements().options(customer=customer)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_msp_contracts(customer=None, status=None, billable_only=0):
    return _agreements().list_contracts(
        customer=customer, status=status, billable_only=billable_only
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_msp_contract(name=None):
    return _agreements().get_contract(name=name)


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_msp_contract(name=None, contract=None, services=None):
    return _agreements().save_contract(name=name, contract=contract, services=services)


@frappe.whitelist(methods=["POST"])
@handle_errors
def set_msp_contract_status(name=None, status=None):
    return _agreements().set_status(name=name, status=status)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def download_billing_invoice(name=None):
    from nexgen_msp.utils import invoice_pdf

    _billing()._guard_admin()

    run = _billing().get_run(name=name)

    if not run["sales_invoice"]:
        raise NotFoundError(f"Billing Run {name} has no invoice yet.", "NOT_FOUND")

    invoice_pdf.respond(run["sales_invoice"])


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def download_billing_breakdown(name=None):
    from nexgen_msp.utils.billing_export import breakdown_workbook

    data = _billing().breakdown(name=name)

    frappe.local.response.filename = (
        f"Breakdown-{data['customer']}-{data['period_label']}.xlsx".replace(" ", "-")
    )
    frappe.local.response.filecontent = breakdown_workbook(data)
    frappe.local.response.type = "download"


@frappe.whitelist(methods=["POST"])
@handle_errors
def discard_billing_invoice(name=None):
    return _billing().discard_invoice(name=name)


def _customers():
    from nexgen_msp.api.internal.services.customer_service import CustomerService

    return CustomerService


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_customer_options():
    return _customers().options()


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_customer_contacts(customer=None):
    return _customers().contacts_of(customer=customer)


@frappe.whitelist(methods=["POST"])
@handle_errors
def set_customer_billing_contact(customer=None, contact=None):
    return _customers().set_billing_contact(customer=customer, contact=contact)


@frappe.whitelist(methods=["POST"])
@handle_errors
def add_customer_billing_contact(customer=None, full_name=None, email=None):
    return _customers().add_billing_contact(customer=customer, full_name=full_name, email=email)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_customer_details(customer=None):
    return _customers().get_customer(customer=customer)


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_customer_details(customer=None, details=None, address=None, contact=None):
    return _customers().save_customer(
        customer=customer, details=details, address=address, contact=contact
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_customers(search=None):
    return _customers().list_customers(search=search)


@frappe.whitelist(methods=["POST"])
@handle_errors
def create_customer(customer_name=None, details=None, address=None):
    return _customers().create_customer(
        customer_name=customer_name, details=details, address=address
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def my_capabilities():
    from nexgen_msp.utils import access

    return access.capabilities()


@frappe.whitelist(methods=["POST"])
@handle_errors
def reopen_billing_run(name=None):
    return _billing().reopen(name=name)


def _activity():
    from nexgen_msp.api.internal.services.activity_service import ActivityService

    return ActivityService


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_activity_options():
    return _activity().options()


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_activity(
    customers=None, kinds=None, date_from=None, date_to=None, start=0, page_length=25
):
    return _activity().list_activity(
        customers=customers,
        kinds=kinds,
        date_from=date_from,
        date_to=date_to,
        start=start,
        page_length=page_length,
    )


def _settings():
    from nexgen_msp.api.internal.services.settings_service import SettingsService

    return SettingsService


def _departments():
    from nexgen_msp.api.internal.services.department_service import DepartmentService

    return DepartmentService


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_departments(enabled_only=1, customer=None):
    return _departments().list_departments(enabled_only=enabled_only, customer=customer)


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_department(name=None, department=None):
    return _departments().save_department(name=name, department=department)


@frappe.whitelist(methods=["POST"])
@handle_errors
def disable_department(name=None):
    return _departments().disable_department(name=name)


@frappe.whitelist(methods=["POST"])
@handle_errors
def delete_department(name=None):
    return _departments().delete_department(name=name)


def _team():
    from nexgen_msp.api.internal.services.team_service import TeamService

    return TeamService


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_team(search=None, role=None, status=None, kind=None):
    return _team().list_members(search=search, role=role, status=status, kind=kind)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_team_member(email=None):
    return _team().get_member(email=email)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_team_options():
    return _team().options()


@frappe.whitelist(methods=["POST"])
@handle_errors
def create_account(
    email=None, first_name=None, last_name=None, kind=None, role=None, customer=None, send_email=1
):
    return _team().create_account(
        email=email,
        first_name=first_name,
        last_name=last_name,
        kind=kind,
        role=role,
        customer=customer,
        send_email=send_email,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def resend_team_invitation(email=None):
    return _team().send_invitation(email=email)


@frappe.whitelist(methods=["POST"])
@handle_errors
def set_team_role(email=None, role=None):
    return _team().set_role(email=email, role=role)


@frappe.whitelist(methods=["POST"])
@handle_errors
def set_team_enabled(email=None, enabled=None):
    return _team().set_enabled(email=email, enabled=enabled)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_portal_settings():
    return _settings().get_portal_settings()


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_portal_settings(settings=None):
    return _settings().save_portal_settings(settings=settings)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_invoice_settings():
    return _settings().get_invoice_settings()


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_import_mappings():
    return _settings().get_import_mappings()


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_import_mappings(customers=None, services=None):
    return _settings().save_import_mappings(customers=customers, services=services)


@frappe.whitelist(methods=["POST"])
@handle_errors
def upload_user_list():
    return _settings().upload_user_list()


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def describe_asset_file(file_url=None):
    return _settings().describe_asset_file(file_url=file_url)


@frappe.whitelist(methods=["POST"])
@handle_errors
def run_asset_import(file_url=None, dry_run=1, fill_blanks_only=1):
    return _settings().run_asset_import(
        file_url=file_url, dry_run=dry_run, fill_blanks_only=fill_blanks_only
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def run_user_import(file_url=None, dry_run=1, fill_blanks_only=1):
    return _settings().run_user_import(
        file_url=file_url, dry_run=dry_run, fill_blanks_only=fill_blanks_only
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_invoice_settings(settings=None):
    return _settings().save_invoice_settings(settings=settings)


@frappe.whitelist(methods=["POST"])
@handle_errors
def resolve_billing_dispute(name=None, note=None):
    return _billing().resolve_dispute(name=name, note=note)


@frappe.whitelist(methods=["POST"])
@handle_errors
def update_client_user(
    name=None,
    full_name=None,
    department=None,
    email=None,
    username=None,
    start_date=None,
    remarks=None,
):
    from nexgen_msp.api.internal.services.user_service import UserService

    return UserService.update_client_user(
        name=name,
        full_name=full_name,
        department=department,
        email=email,
        username=username,
        start_date=start_date,
        remarks=remarks,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def disable_client_user(name=None, effective_date=None, reason=None, end_services=0):
    from nexgen_msp.api.internal.services.user_service import UserService

    return UserService.disable_client_user(
        name=name,
        effective_date=effective_date,
        reason=reason,
        end_services=end_services,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def stop_all_client_user_services(name=None, effective_date=None, notes=None, source_request=None):
    from nexgen_msp.api.internal.services.user_service import UserService

    return UserService.stop_all_services(
        name=name, effective_date=effective_date, notes=notes, source_request=source_request
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def reactivate_client_user(name=None):
    from nexgen_msp.api.internal.services.user_service import UserService

    return UserService.reactivate_client_user(name=name)


@frappe.whitelist(methods=["POST"])
@handle_errors
def set_billing_line_discount(name=None, service_assignment=None, discount_percent=0, segment_id=None):
    return _billing().set_line_discount(
        name=name, service_assignment=service_assignment, discount_percent=discount_percent,
        segment_id=segment_id,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def execute_work_orders(request=None, executions=None):
    return _execution().execute_work_orders(request=request, executions=executions)


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_required_identifiers(request=None, values=None):
    return _execution().save_required_identifiers(request=request, values=values)


# ----------------------------------------------------------------- notification settings
# Thin doors onto the notification services. Every one of them is administration of our own
# mail, and every one is guarded inside the service as well: a whitelisted method is a
# public address, and the React guard in front of it is a courtesy to the user rather than
# a protection of the data.
@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def notification_settings_overview(
    search=None, kind=None, category=None, enabled=None, page=0, page_length=50
):
    from nexgen_msp.api.internal.services.notification_settings_service import (
        NotificationSettingsService,
    )

    return NotificationSettingsService.overview(
        search=search,
        kind=kind,
        category=category,
        enabled=enabled,
        page=page,
        page_length=page_length,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def notification_rule_detail(rule_key=None):
    from nexgen_msp.api.internal.services.notification_settings_service import (
        NotificationSettingsService,
    )

    return NotificationSettingsService.detail(rule_key)


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_notification_rule(rule_key=None, expected_revision=None, changes=None):
    from nexgen_msp.api.internal.services.notification_settings_service import (
        NotificationSettingsService,
    )

    return NotificationSettingsService.save(
        rule_key=rule_key, expected_revision=expected_revision, changes=changes
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def preview_notification_rule(rule_key=None):
    from nexgen_msp.api.internal.services.notification_settings_service import (
        NotificationSettingsService,
    )

    return NotificationSettingsService.preview(rule_key)


@frappe.whitelist(methods=["POST"])
@handle_errors
def test_notification_rule(rule_key=None, recipient=None):
    from nexgen_msp.api.internal.services.notification_settings_service import (
        NotificationSettingsService,
    )

    return NotificationSettingsService.test_send(rule_key, recipient)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def notification_rule_recipient_policies(rule_key=None):
    from nexgen_msp.api.internal.services.notification_recipient_policy_service import (
        NotificationRecipientPolicyService,
    )

    return NotificationRecipientPolicyService.policies(rule_key)


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_notification_rule_recipient_policies(rule_key=None, expected_revision=None, policies=None):
    """Who a notification is copied to, saved through the rule itself.

    The same write path as every other setting of a rule, on purpose: one revision, one
    conflict check and one audit line, rather than a second door that could disagree with
    the first about what the rule currently says.
    """
    from nexgen_msp.api.internal.services.notification_recipient_policy_service import (
        NotificationRecipientPolicyService,
    )
    from nexgen_msp.api.internal.services.notification_settings_service import (
        NotificationSettingsService,
    )

    NotificationSettingsService.save(
        rule_key=rule_key,
        expected_revision=expected_revision,
        changes={"recipients": frappe.parse_json(policies) if isinstance(policies, str) else policies},
    )

    return NotificationRecipientPolicyService.policies(rule_key)


# ----------------------------------------------------------------- email templates
# The wording itself, as opposed to the rules above that decide when it is sent. Same
# guarding: every one of these is checked inside the service as well.
@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def notification_templates_overview():
    from nexgen_msp.api.internal.services.notification_template_service import (
        NotificationTemplateService,
    )

    return NotificationTemplateService.overview()


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def notification_template_detail(template_name=None, locale=None):
    from nexgen_msp.api.internal.services.notification_template_service import (
        NotificationTemplateService,
    )

    return NotificationTemplateService.detail(template_name, locale)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def notification_template_history(template_name=None, locale=None):
    from nexgen_msp.api.internal.services.notification_template_service import (
        NotificationTemplateService,
    )

    return NotificationTemplateService.history(template_name, locale)


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_notification_template_draft(
    template_name=None, locale=None, subject=None, html=None, text=None, draft_revision=None
):
    from nexgen_msp.api.internal.services.notification_template_service import (
        NotificationTemplateService,
    )

    return NotificationTemplateService.save_draft(
        template_name,
        locale,
        subject=subject,
        html=html,
        text=text,
        draft_revision=draft_revision,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def publish_notification_template(
    template_name=None, locale=None, change_note=None, draft_revision=None
):
    from nexgen_msp.api.internal.services.notification_template_service import (
        NotificationTemplateService,
    )

    return NotificationTemplateService.publish(
        template_name, locale, change_note=change_note, draft_revision=draft_revision
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def restore_notification_template(
    template_name=None, locale=None, revision_number=None, draft_revision=None
):
    from nexgen_msp.api.internal.services.notification_template_service import (
        NotificationTemplateService,
    )

    return NotificationTemplateService.restore(
        template_name, locale, revision_number, draft_revision=draft_revision
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def notification_template_preview(template_name=None, locale=None, source="draft"):
    from nexgen_msp.api.internal.services.notification_template_service import (
        NotificationTemplateService,
    )

    return NotificationTemplateService.preview(template_name, locale, source=source)


@frappe.whitelist(methods=["POST"])
@handle_errors
def test_notification_template(template_name=None, locale=None, recipient=None, source="draft"):
    from nexgen_msp.api.internal.services.notification_template_service import (
        NotificationTemplateService,
    )

    return NotificationTemplateService.test_send(template_name, locale, recipient, source=source)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def notification_delivery_history(
    rule_key=None, status=None, search=None, business_name=None, page=0, page_length=50
):
    from nexgen_msp.api.internal.services.notification_dispatch_service import (
        NotificationDispatchService,
    )

    return NotificationDispatchService.history(
        rule_key=rule_key,
        status=status,
        search=search,
        business_name=business_name,
        page=page,
        page_length=page_length,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def notification_source_inventory():
    from nexgen_msp.api.internal.services.notification_sources_service import (
        NotificationSourcesService,
    )

    return NotificationSourcesService.inventory()


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def notification_rule_eligibility(rule_key=None, page=0, page_length=50):
    from nexgen_msp.api.internal.services.notification_reminder_service import (
        NotificationReminderService,
    )

    return NotificationReminderService.eligibility(
        rule_key, page=page, page_length=page_length
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def notification_dispatch_evidence(dispatch=None):
    from nexgen_msp.api.internal.services.notification_dispatch_service import (
        NotificationDispatchService,
    )

    return NotificationDispatchService.evidence(dispatch)


@frappe.whitelist(methods=["POST"])
@handle_errors
def resolve_notification_dispatch(dispatch=None, decision=None, email_queue=None, note=None):
    from nexgen_msp.api.internal.services.notification_dispatch_service import (
        NotificationDispatchService,
    )

    return NotificationDispatchService.resolve(
        dispatch, decision, email_queue=email_queue, note=note
    )
