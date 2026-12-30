import frappe

from nexgen_msp.api.internal.services.request_comment_service import RequestCommentService
from nexgen_msp.api.internal.services.request_presentation_service import (
    RequestPresentationService,
)
from nexgen_msp.api.portal.services.portal_service import PortalService
from nexgen_msp.utils.wrapper_error_decorator import handle_errors


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_context():
    return PortalService.get_context()


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_summary(customer=None):
    return PortalService.get_summary(customer=customer)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_user_choices(customer=None):
    return PortalService.list_user_choices(customer=customer)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_device_choices(customer=None):
    return PortalService.list_device_choices(customer=customer)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_departments(customer=None):
    return PortalService.list_departments(customer=customer)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_client_users(customer=None, search=None, status=None, service=None, start=0, page_length=20):
    return PortalService.list_client_users(
        customer=customer,
        search=search,
        status=status,
        service=service,
        start=start,
        page_length=page_length,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_devices(
    customer=None, search=None, status=None, service=None, coverage=None, start=0, page_length=20
):
    return PortalService.list_devices(
        customer=customer,
        search=search,
        status=status,
        service=service,
        coverage=coverage,
        start=start,
        page_length=page_length,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_service_assignments(
    customer=None, search=None, status=None, client_user=None, start=0, page_length=20
):
    return PortalService.list_service_assignments(
        customer=customer,
        search=search,
        status=status,
        client_user=client_user,
        start=start,
        page_length=page_length,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_requests(
    customer=None,
    search=None,
    status=None,
    priority=None,
    request_type=None,
    start=0,
    page_length=20,
):
    return PortalService.list_requests(
        customer=customer,
        search=search,
        status=status,
        priority=priority,
        request_type=request_type,
        start=start,
        page_length=page_length,
    )


# what a customer takes away with them, in the order they read it on screen
EXPORT_COLUMNS = {
    "users": [
        ("full_name", "Name"),
        ("username", "Username"),
        ("email", "Email"),
        ("department", "Department"),
        ("lifecycle_status", "Status"),
        ("start_date", "In service since"),
        ("disabled_date", "Disabled on"),
        ("open_requests", "Open requests"),
        ("hostnames", "Devices"),
        ("serial_numbers", "Serial numbers"),
        ("device_type", "Device type"),
        ("current_devices", "Devices held"),
        ("active_services", "Active services"),
        ("services", "Services"),
        ("personal_services", "Personal services"),
        ("device_services", "Device services"),
        ("inactive_services", "Inactive services"),
        ("inactive_service_names", "Ended services"),
        ("last_billed_on", "Last billed on"),
        ("covered_until", "Billed up to"),
        ("name", "Reference"),
    ],
    "devices": [
        ("hostname", "Machine"),
        ("device_type", "Type"),
        ("serial_number", "Serial number"),
        ("manufacturer", "Manufacturer"),
        ("model", "Model"),
        ("operating_system", "Operating system"),
        ("assigned_user_name", "Held by"),
        ("holder_username", "Username"),
        ("user_department", "Department"),
        ("user_status", "Holder status"),
        ("previous_holders", "Previous holders"),
        ("status", "Status"),
        ("assigned_date", "Held since"),
        ("retired_date", "Retired on"),
        ("active_services", "Active services"),
        ("services", "Services"),
        ("inactive_services", "Inactive services"),
        ("inactive_service_names", "Ended services"),
        ("last_billed_on", "Last billed on"),
        ("covered_until", "Billed up to"),
        ("name", "Reference"),
    ],
}


def _all_rows(lister, **filters):
    """Every row the filters match, not only the page on screen."""
    rows = []
    start = 0

    while True:
        page = lister(start=start, page_length=200, **filters)
        rows.extend(page["rows"])

        if len(page["rows"]) < 200 or start + 200 >= page["total"]:
            break

        start += 200

    return rows


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def export_client_users(
    customer=None, search=None, status=None, service=None, columns=None, service_columns=None
):
    from nexgen_msp.utils import export_columns, listing_export

    rows = _all_rows(
        PortalService.list_client_users,
        customer=customer,
        search=search,
        status=status,
        service=service,
    )

    export_columns.fill_people_extras(rows)
    chosen = export_columns.chosen(EXPORT_COLUMNS["users"], columns)
    # one block of columns per service, only when the sheet was asked to carry them
    if export_columns.parse(service_columns):
        held = export_columns.of_people([row["name"] for row in rows])
        chosen += export_columns.service_columns(rows, held, service_columns)

    return listing_export.respond("users.xlsx", "Users", chosen, rows)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def export_devices(
    customer=None, search=None, status=None, service=None, coverage=None,
    columns=None, service_columns=None,
):
    from nexgen_msp.utils import export_columns, listing_export

    rows = _all_rows(
        PortalService.list_devices,
        customer=customer,
        search=search,
        status=status,
        service=service, coverage=coverage
    )

    export_columns.fill_device_extras(rows)
    chosen = export_columns.chosen(EXPORT_COLUMNS["devices"], columns)
    if export_columns.parse(service_columns):
        running = export_columns.of_devices([row["name"] for row in rows])
        chosen += export_columns.service_columns(rows, running, service_columns)

    return listing_export.respond("devices.xlsx", "Devices", chosen, rows)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_portal_filter_options(customer=None):
    return PortalService.portal_filter_options(customer=customer)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_request_filter_options(customer=None):
    return PortalService.request_filter_options(customer=customer)


@frappe.whitelist(methods=["POST"])
@handle_errors
def approve_request(name=None, reason=None):
    return PortalService.approve_request(name=name, reason=reason)


@frappe.whitelist(methods=["POST"])
@handle_errors
def reject_request(name=None, reason=None):
    return PortalService.reject_request(name=name, reason=reason)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_my_approval_rights(customer=None):
    return PortalService.my_approval_rights(customer=customer)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_request(name=None):
    return PortalService.get_request(name=name)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_request_presentation(name=None):
    return RequestPresentationService.for_portal(name=name)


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
def preview_request(
    customer=None,
    priority=None,
    details=None,
    requested_date=None,
    subjects=None,
    requested_devices=None,
    action_groups=None,
):
    return RequestPresentationService.for_draft(
        customer=customer,
        priority=priority,
        details=details,
        requested_date=requested_date,
        subjects=subjects,
        requested_devices=requested_devices,
        action_groups=action_groups,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def create_request(
    name=None,
    customer=None,
    request_type=None,
    priority=None,
    lines=None,
    details=None,
    subjects=None,
    action_groups=None,
    requested_devices=None,
    requested_date=None,
):
    return PortalService.create_request(
        name=name,
        customer=customer,
        request_type=request_type,
        priority=priority,
        lines=lines,
        details=details,
        subjects=subjects,
        action_groups=action_groups,
        requested_devices=requested_devices,
        requested_date=requested_date,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def update_request(
    name=None,
    customer=None,
    request_type=None,
    priority=None,
    lines=None,
    details=None,
    subjects=None,
    action_groups=None,
    requested_devices=None,
    requested_date=None,
):
    return PortalService.update_request(
        name=name,
        customer=customer,
        request_type=request_type,
        priority=priority,
        lines=lines,
        details=details,
        subjects=subjects,
        action_groups=action_groups,
        requested_devices=requested_devices,
        requested_date=requested_date,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def save_request_draft(
    name=None,
    customer=None,
    request_type=None,
    priority=None,
    lines=None,
    details=None,
    subjects=None,
    action_groups=None,
    requested_devices=None,
    requested_date=None,
):
    return PortalService.save_draft(
        name=name,
        customer=customer,
        request_type=request_type,
        priority=priority,
        lines=lines,
        details=details,
        subjects=subjects,
        action_groups=action_groups,
        requested_devices=requested_devices,
        requested_date=requested_date,
    )


@frappe.whitelist(methods=["POST"])
@handle_errors
def discard_request_draft(name=None):
    return PortalService.discard_draft(name=name)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_catalogue(customer=None):
    return PortalService.list_catalogue(customer=customer)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_service_portfolio(customer=None):
    return PortalService.service_portfolio(customer=customer)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_subscribed_services(customer=None):
    return PortalService.list_subscribed_services(customer=customer)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_service_rows(
    customer=None,
    service_item=None,
    search=None,
    status=None,
    department=None,
    user_status=None,
    last_billed_after=None,
    last_billed_before=None,
    start=0,
    page_length=20,
):
    return PortalService.list_service_rows(
        customer=customer,
        service_item=service_item,
        search=search,
        status=status,
        department=department,
        user_status=user_status,
        last_billed_after=last_billed_after,
        last_billed_before=last_billed_before,
        start=start,
        page_length=page_length,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_report_filter_options(customer=None):
    return PortalService.report_filter_options(customer=customer)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_kpi_rows(kpi=None, customer=None, start=0, page_length=20):
    return PortalService.list_kpi_rows(
        kpi=kpi, customer=customer, start=start, page_length=page_length
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_users_with_services(customer=None, search=None, status=None, start=0, page_length=20):
    return PortalService.list_users_with_services(
        customer=customer, search=search, status=status, start=start, page_length=page_length
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_user_history(client_user=None, limit=None):
    return PortalService.get_user_history(client_user=client_user, limit=limit or 50)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_device_detail(device=None):
    return PortalService.get_device_detail(device=device)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_user_detail(client_user=None):
    return PortalService.get_user_detail(client_user=client_user)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_billing(customer=None):
    return PortalService.list_billing(customer=customer)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_billing_detail(name=None):
    return PortalService.get_billing_detail(name=name)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def download_invoice(name=None):
    return PortalService.download_invoice(name=name)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def download_breakdown(name=None):
    return PortalService.download_breakdown(name=name)


@frappe.whitelist(methods=["POST"])
@handle_errors
def dispute_invoice(name=None, reason=None):
    return PortalService.dispute_invoice(name=name, reason=reason)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_recent_activity(customer=None, limit=12):
    return PortalService.recent_activity(customer=customer, limit=limit)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_service_state(
    service_item=None, client_user=None, managed_device=None, customer=None
):
    return PortalService.service_state(
        service_item=service_item,
        client_user=client_user,
        managed_device=managed_device,
        customer=customer,
    )


def _request_builder():
    from nexgen_msp.api.portal.services.request_builder_service import RequestBuilderService

    return RequestBuilderService


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def search_request_users(customer=None, search=None, limit=None):
    return _request_builder().search_users(customer=customer, search=search, limit=limit)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_department_selection(customer=None, department=None):
    return _request_builder().department_selection(customer=customer, department=department)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_company_selection(customer=None):
    return _request_builder().company_selection(customer=customer)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_request_subject_context(client_user=None):
    return _request_builder().subject_context(client_user=client_user)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_new_person_context(customer=None):
    return _request_builder().new_person_context(customer=customer)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def get_request_submission_context(customer=None):
    return _request_builder().submission_context(customer=customer)


def _request_scope():
    from nexgen_msp.api.portal.services.request_scope_service import RequestScopeService

    return RequestScopeService


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def evaluate_request_scope(customer=None, subjects=None):
    return _request_scope().scope_projection(customer=customer, subjects=subjects)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def evaluate_request_operations(
    customer=None,
    subjects=None,
    subject_keys=None,
    action_groups=None,
    requested_devices=None,
    request=None,
):
    return _request_scope().operation_options(
        customer=customer,
        subjects=subjects,
        subject_keys=subject_keys,
        action_groups=action_groups,
        requested_devices=requested_devices,
        request=request,
    )


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_selectable_client_users(customer=None, search=None, limit=None):
    return PortalService.list_selectable_client_users(customer=customer, search=search, limit=limit)


@frappe.whitelist(methods=["GET", "POST"])
@handle_errors
def list_selectable_devices(customer=None, search=None, limit=None):
    return PortalService.list_selectable_devices(customer=customer, search=search, limit=limit)
