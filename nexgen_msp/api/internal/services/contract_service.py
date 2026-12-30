import frappe

from nexgen_msp.api.internal.services.service_definition_service import (
    ServiceDefinitionService,
)

from nexgen_msp.utils import access
from nexgen_msp.utils.errors import NotFoundError, ValidationError
from nexgen_msp.utils.assignments import OPEN_ASSIGNMENT_STATUSES

LIVE_CONTRACT_STATUSES = ("Active", "Suspended")

PROFILE_FIELDS = (
    "contract_status",
    "contract_start_date",
    "contract_end_date",
    "billing_frequency",
    "billing_timing",
    "proration_method",
    "invoice_grouping",
    "customer_approval_required",
    "price_list",
    "price_list_valid_upto",
    "currency",
    "default_cost_center",
    "billing_notes",
)


class ContractService:
    @staticmethod
    def _price_list(customer, service_item=None, on_date=None):
        """The selling price list this customer is billed from.

        The live contract covering the service decides it, because that is what the
        customer actually signed. When the same service sits on two contracts one after the
        other, the one whose dates hold the day being priced wins. The legacy profile is only
        a fallback for data that predates contracts.
        """
        if service_item:
            covering = frappe.db.sql(
                """
                select c.price_list
                from `tabMSP Contract` c
                join `tabMSP Contract Service` cs on cs.parent = c.name
                where c.customer = %(customer)s
                  and cs.service_item = %(item)s
                  and c.status in %(live)s
                  and c.price_list is not null and c.price_list != ''
                order by
                    (c.start_date <= %(on_date)s
                        and ifnull(c.end_date, '9999-12-31') >= %(on_date)s) desc,
                    c.start_date desc
                limit 1
                """,
                {
                    "customer": customer,
                    "item": service_item,
                    "live": LIVE_CONTRACT_STATUSES,
                    "on_date": on_date or frappe.utils.today(),
                },
                pluck=True,
            )

            if covering:
                return covering[0]

        any_contract = frappe.db.sql(
            """
            select price_list from `tabMSP Contract`
            where customer = %(customer)s and status in %(live)s
              and price_list is not null and price_list != ''
            order by start_date desc
            limit 1
            """,
            {"customer": customer, "live": LIVE_CONTRACT_STATUSES},
            pluck=True,
        )

        if any_contract:
            return any_contract[0]

        return frappe.db.get_value("MSP Customer Profile", {"customer": customer}, "price_list")

    @staticmethod
    def _currency(customer, service_item=None):
        """The currency the contract bills in, falling back to the legacy profile."""
        found = frappe.db.sql(
            """
            select c.currency
            from `tabMSP Contract` c
            left join `tabMSP Contract Service` cs on cs.parent = c.name
            where c.customer = %(customer)s and c.status in %(live)s
              and c.currency is not null and c.currency != ''
              and (%(item)s is null or cs.service_item = %(item)s)
            order by (cs.service_item = %(item)s) desc, c.start_date desc
            limit 1
            """,
            {"customer": customer, "item": service_item, "live": LIVE_CONTRACT_STATUSES},
            pluck=True,
        )

        if found:
            return found[0]

        return frappe.db.get_value("MSP Customer Profile", {"customer": customer}, "currency")

    @staticmethod
    def current_rate(customer, service_item, on_date=None):
        """The rate that applies on a given day. Dated rows in Item Price are the history."""
        on_date = on_date or frappe.utils.today()
        price_list = ContractService._price_list(customer, service_item, on_date)

        if not price_list:
            return None

        found = frappe.db.sql(
            """
            select name, price_list_rate, msp_discount_percent, currency, valid_from, valid_upto
            from `tabItem Price`
            where item_code = %(item)s
              and price_list = %(price_list)s
              and selling = 1
              and (customer = %(customer)s or customer is null or customer = '')
              and (valid_from is null or valid_from <= %(on_date)s)
              and (valid_upto is null or valid_upto >= %(on_date)s)
            order by (customer = %(customer)s) desc, valid_from desc
            limit 1
            """,
            {
                "item": service_item,
                "price_list": price_list,
                "customer": customer,
                "on_date": on_date,
            },
            as_dict=True,
        )

        return found[0] if found else None

    @staticmethod
    def list_rates(customer=None, service_item=None):
        """Every rate version for this customer, newest first."""
        ContractService._guard_admin()

        price_list = ContractService._price_list(customer)

        if not price_list:
            return []

        filters = {"price_list": price_list, "customer": customer, "selling": 1}

        if service_item:
            filters["item_code"] = service_item

        rows = frappe.get_all(
            "Item Price",
            filters=filters,
            fields=[
                "name",
                "item_code",
                "item_name",
                "price_list_rate",
                "currency",
                "valid_from",
                "valid_upto",
                "note",
                "msp_discount_percent",
            ],
            order_by="item_code asc, valid_from desc",
            limit_page_length=0,
        )

        today = frappe.utils.getdate(frappe.utils.today())

        for row in rows:
            starts = frappe.utils.getdate(row.valid_from) if row.valid_from else None
            ends = frappe.utils.getdate(row.valid_upto) if row.valid_upto else None
            row["state"] = (
                "Scheduled"
                if starts and starts > today
                else "Expired"
                if ends and ends < today
                else "Active"
            )

        return rows

    @staticmethod
    def set_eligibility(customer=None, service_item=None, is_eligible=None):
        """Offer a service to this customer, or stop offering it."""
        ContractService._guard_admin()

        if not customer or not service_item:
            raise ValidationError("customer and service_item are required.", "VALIDATION_ERROR")

        name = frappe.db.get_value("MSP Customer Profile", {"customer": customer}, "name")

        if not name:
            raise ValidationError(
                f"Set up {customer}'s contract before choosing which services are offered.",
                "VALIDATION_ERROR",
            )

        wanted = frappe.utils.cint(is_eligible)
        doc = frappe.get_doc("MSP Customer Profile", name)
        row = next(
            (line for line in doc.service_eligibility if line.service_item == service_item), None
        )

        if wanted and not row:
            doc.append("service_eligibility", {"service_item": service_item, "is_eligible": 1})
        elif wanted and row:
            row.is_eligible = 1
        elif not wanted and row:
            open_count = frappe.db.count(
                "MSP Service Assignment",
                {
                    "customer": customer,
                    "service_item": service_item,
                    "operational_status": ("in", OPEN_ASSIGNMENT_STATUSES),
                },
            )
            if open_count:
                raise ValidationError(
                    f"{open_count} assignment(s) still run this service for {customer}. "
                    "End them before withdrawing the offer.",
                    "VALIDATION_ERROR",
                )
            doc.service_eligibility.remove(row)

        doc.save()
        frappe.db.commit()

        return ContractService.get_contract(customer)

    @staticmethod
    def save_rate(
        customer=None,
        service_item=None,
        rate=None,
        valid_from=None,
        valid_upto=None,
        note=None,
        name=None,
        discount_percent=0,
    ):
        """Add a rate version, or correct one. Never overwrite the past."""
        ContractService._guard_admin()

        if not customer or not service_item:
            raise ValidationError("customer and service_item are required.", "VALIDATION_ERROR")

        price_list = ContractService._price_list(customer, service_item)

        if not price_list:
            raise ValidationError(
                f"Set a price list on {customer}'s contract before adding rates.",
                "VALIDATION_ERROR",
            )

        rate = frappe.utils.flt(rate)

        if rate <= 0:
            raise ValidationError("A rate must be greater than zero.", "VALIDATION_ERROR")

        if valid_from and valid_upto and frappe.utils.getdate(valid_upto) < frappe.utils.getdate(valid_from):
            raise ValidationError("The end date precedes the start date.", "VALIDATION_ERROR")

        currency = ContractService._currency(customer, service_item)

        doc = frappe.get_doc("Item Price", name) if name else frappe.new_doc("Item Price")

        doc.item_code = service_item
        doc.price_list = price_list
        doc.customer = customer
        doc.selling = 1
        doc.buying = 0
        doc.currency = currency or doc.currency
        doc.price_list_rate = rate
        doc.valid_from = valid_from or None
        doc.valid_upto = valid_upto or None
        doc.note = note or None
        # the discount travels with the rate for as long as the rate is the one in force
        doc.msp_discount_percent = frappe.utils.flt(discount_percent)
        # an Item Price is an ERPNext record, and no MSP role holds rights on it. The
        # authorisation happened above, in `_guard_admin`: that is this application's
        # boundary, and the generic document API stays shut to everybody either way.
        doc.save(ignore_permissions=True)
        frappe.db.commit()

        return {"name": doc.name, "item_code": doc.item_code, "rate": doc.price_list_rate}

    @staticmethod
    def delete_rate(name=None):
        ContractService._guard_admin()

        if not name or not frappe.db.exists("Item Price", name):
            raise NotFoundError(f"Item Price {name} not found.", "NOT_FOUND")

        frappe.delete_doc("Item Price", name, ignore_permissions=True)
        frappe.db.commit()

        return {"deleted": name}

    @staticmethod
    def _guard_admin():
        """Billing is the administrator's job end to end — technicians never see it."""
        access.require("manage_contracts")

    @staticmethod
    def _select_options(doctype, fieldname):
        return [
            option
            for option in (frappe.get_meta(doctype).get_field(fieldname).options or "").split("\n")
            if option
        ]

    @staticmethod
    def get_options():
        ContractService._guard_admin()

        return {
            "contract_statuses": ContractService._select_options(
                "MSP Customer Profile", "contract_status"
            ),
            "billing_timings": ContractService._select_options(
                "MSP Customer Profile", "billing_timing"
            ),
            "proration_methods": ContractService._select_options(
                "MSP Customer Profile", "proration_method"
            ),
            "invoice_groupings": ContractService._select_options(
                "MSP Customer Profile", "invoice_grouping"
            ),
            "price_lists": frappe.get_all(
                "Price List", filters={"selling": 1, "enabled": 1}, pluck="name"
            ),
            "currencies": frappe.get_all(
                "Currency", filters={"enabled": 1}, pluck="name", order_by="name asc"
            ),
            "cost_centers": frappe.get_all(
                "Cost Center", filters={"is_group": 0}, pluck="name", order_by="name asc"
            ),
            "company": frappe.defaults.get_global_default("company"),
            "company_currency": frappe.db.get_value(
                "Company", frappe.defaults.get_global_default("company"), "default_currency"
            ),
        }

    @staticmethod
    def list_contracts():
        """One row per customer: which contract governs it, and can it be billed?

        Read from the contract, not from the legacy profile: the profile no longer exists
        for a customer created since, which left the columns empty and the rate count at
        zero even when rates were set.
        """
        ContractService._guard_admin()

        rows = frappe.db.sql(
            """
            select
                c.name as customer,
                c.msp_free_of_charge,
                c.msp_last_billed_on as imported_mark,
                live.name as contract,
                live.title as contract_title,
                live.status as contract_status,
                live.start_date as contract_start_date,
                live.end_date as contract_end_date,
                live.billing_frequency,
                live.currency,
                (select count(*) from `tabMSP Service Assignment` sa
                    where sa.customer = c.name and sa.billing_status = 'Billable'
                      and sa.operational_status in %(open)s) as billable_assignments,
                (select count(distinct sa.service_item) from `tabMSP Service Assignment` sa
                    where sa.customer = c.name
                      and sa.operational_status in %(open)s) as services_used,
                (select count(distinct ip.item_code) from `tabItem Price` ip
                    where ip.customer = c.name and ip.selling = 1 and ip.price_list_rate > 0
                      and (ip.valid_from is null or ip.valid_from <= curdate())
                      and (ip.valid_upto is null or ip.valid_upto >= curdate())) as services_priced,
                -- what is really being provided today, at whatever scope: a close or a pause
                -- dated ahead has not happened yet, and one in force is not being provided
                (select count(*) from `tabMSP Service Assignment` sa
                    where sa.customer = c.name
                      and (
                        sa.operational_status in ('Active', 'Suspended')
                        or (sa.operational_status = 'Ended' and sa.effective_end_date > curdate())
                      )
                      and (sa.effective_start_date is null or sa.effective_start_date <= curdate())
                      and not exists (
                        select 1 from `tabMSP Service Suspension` sus
                        where sus.parenttype = 'MSP Service Assignment'
                          and sus.parent = sa.name
                          and sus.suspended_on <= curdate()
                          and (sus.resumed_on is null or sus.resumed_on > curdate())
                      )) as active_services
            from `tabCustomer` c
            left join `tabMSP Contract` live
                on live.name = (
                    select inner_c.name from `tabMSP Contract` inner_c
                    where inner_c.customer = c.name and inner_c.status in %(live)s
                    order by inner_c.start_date desc limit 1
                )
            order by c.name asc
            """,
            {"open": OPEN_ASSIGNMENT_STATUSES, "live": LIVE_CONTRACT_STATUSES},
            as_dict=True,
        )

        # how far each customer is billed, by the one definition the engine uses: invoices
        # posted, credits netted off, and the history it was taken on with. Reading the
        # runs' own dates here showed a period as billed after it had been given back.
        from nexgen_msp.api.internal.services.billing_service import BillingService

        billed = BillingService.net_covered([row.customer for row in rows], by="customer")

        for row in rows:
            if row.msp_free_of_charge:
                row["billable_assignments"] = 0
            marks = [
                mark
                for mark in (billed.get(row.customer), row.imported_mark)
                if mark
            ]
            row["last_billed_on"] = (
                max(frappe.utils.getdate(mark) for mark in marks) if marks else None
            )

        return rows

    @staticmethod
    def get_contract(customer=None):
        """The contract plus every service the customer actually uses, priced or not."""
        ContractService._guard_admin()

        if not customer:
            raise ValidationError("customer is required.", "VALIDATION_ERROR")

        if not frappe.db.exists("Customer", customer):
            raise NotFoundError(f"Customer {customer} not found.", "NOT_FOUND")

        profile_name = frappe.db.get_value("MSP Customer Profile", {"customer": customer}, "name")
        profile = None
        eligibility = {}

        if profile_name:
            doc = frappe.get_doc("MSP Customer Profile", profile_name)
            profile = {field: doc.get(field) for field in PROFILE_FIELDS}
            profile["name"] = doc.name
            eligibility = {row.service_item: row for row in doc.service_eligibility}

        usage = frappe.db.sql(
            """
            select
                sa.service_item,
                coalesce(item.item_name, sa.service_item) as service_name,
                count(*) as open_assignments,
                sum(sa.billing_status = 'Billable') as billable_assignments
            from `tabMSP Service Assignment` sa
            left join `tabItem` item on item.name = sa.service_item
            where sa.customer = %(customer)s
              and sa.operational_status in %(open)s
            group by sa.service_item, service_name
            order by open_assignments desc
            """,
            {"customer": customer, "open": OPEN_ASSIGNMENT_STATUSES},
            as_dict=True,
        )

        used_items = {row.service_item for row in usage}
        # a live contract listing a service is what puts it on offer; the profile only
        # still speaks for customers who predate contracts
        covered = ContractService._covered_services(customer)

        catalogue = frappe.get_all(
            "Item",
            filters={"name": ["in", ServiceDefinitionService.available_items()]},
            fields=["name", "item_name"],
            order_by="item_name asc",
        )

        services = []

        for item in catalogue:
            row = eligibility.get(item.name)
            used = next((entry for entry in usage if entry.service_item == item.name), None)
            price = ContractService.current_rate(customer, item.name)

            services.append(
                {
                    "service_item": item.name,
                    "service_name": item.item_name,
                    "is_eligible": 1
                    if item.name in covered
                    else (frappe.utils.cint(row.is_eligible) if row else 0),
                    "covered_by_contract": covered.get(item.name),
                    "negotiated_rate": price.price_list_rate if price else None,
                    "valid_from": price.valid_from if price else None,
                    "valid_upto": price.valid_upto if price else None,
                    "rate_versions": len(ContractService.list_rates(customer, item.name)),
                    "open_assignments": used.open_assignments if used else 0,
                    "billable_assignments": frappe.utils.cint(used.billable_assignments)
                    if used
                    else 0,
                    "in_use": item.name in used_items,
                }
            )

        return {
            "customer": customer,
            "profile": profile,
            "price_list": ContractService._price_list(customer),
            "currency": ContractService._currency(customer),
            "services": services,
            "readiness": ContractService._readiness(customer, profile, services),
        }

    @staticmethod
    def _live_contracts(customer):
        """The contracts that govern this customer today — what the billing engine reads."""
        return frappe.get_all(
            "MSP Contract",
            filters={"customer": customer},
            fields=["name", "title", "status", "price_list_valid_upto"],
            order_by="start_date desc",
        )

    @staticmethod
    def _covered_services(customer):
        """Which services a live contract puts on offer, and under which contract."""
        rows = frappe.db.sql(
            """
            select cs.service_item, c.name as contract, c.title
            from `tabMSP Contract` c
            join `tabMSP Contract Service` cs on cs.parent = c.name
            where c.customer = %(customer)s and c.status in %(live)s
            order by c.start_date desc
            """,
            {"customer": customer, "live": LIVE_CONTRACT_STATUSES},
            as_dict=True,
        )

        return {row.service_item: (row.title or row.contract) for row in rows}

    @staticmethod
    def _readiness(customer, profile, services):
        """What still stands between this customer and a first billing run."""
        if frappe.db.get_value("Customer", customer, "msp_free_of_charge"):
            return {
                "billing_exempt": True,
                "billable_assignments": 0,
                "priced_assignments": 0,
                "coverage": None,
                "price_list_valid_upto": None,
                "blockers": [],
                "ready": False,
            }
        blockers = []

        contracts = ContractService._live_contracts(customer)
        live = [row for row in contracts if row.status in LIVE_CONTRACT_STATUSES]

        if not contracts and not profile:
            blockers.append("No contract yet — create one before billing anything.")
        elif not live:
            blockers.append(
                "No live contract: "
                + ", ".join(f"{row.title or row.name} is {row.status.lower()}" for row in contracts)
                + "."
            )

        billable = sum(row["billable_assignments"] for row in services)
        priced = sum(
            row["billable_assignments"]
            for row in services
            if row["is_eligible"] and (row["negotiated_rate"] or 0) > 0
        )

        # two different causes that used to read the same: a service nobody put on the
        # contract, and a service on the contract that carries no rate
        uncovered = [
            row["service_name"]
            for row in services
            if row["billable_assignments"] and not row["is_eligible"]
        ]

        unpriced = [
            row["service_name"]
            for row in services
            if row["billable_assignments"]
            and row["is_eligible"]
            and not (row["negotiated_rate"] or 0) > 0
        ]

        if uncovered:
            blockers.append(
                "No contract covers: "
                + ", ".join(uncovered)
                + " — add the service to the contract."
            )

        if unpriced:
            blockers.append("No rate set for: " + ", ".join(unpriced) + ".")

        expiry = next(
            (row.price_list_valid_upto for row in live if row.price_list_valid_upto), None
        ) or (profile.get("price_list_valid_upto") if profile else None)
        if expiry and frappe.utils.getdate(expiry) < frappe.utils.getdate(frappe.utils.today()):
            blockers.append(
                f"The price list expired on {expiry}. Renew it before the next billing run."
            )

        return {
            "billing_exempt": False,
            "billable_assignments": billable,
            "priced_assignments": priced,
            "coverage": round(priced / billable * 100) if billable else 0,
            "price_list_valid_upto": expiry,
            "blockers": blockers,
            "ready": not blockers and billable > 0,
        }

    @staticmethod
    def save_contract(customer=None, profile=None, services=None):
        """Create or update the contract and its rate grid in one call."""
        ContractService._guard_admin()

        if not customer:
            raise ValidationError("customer is required.", "VALIDATION_ERROR")

        if not frappe.db.exists("Customer", customer):
            raise NotFoundError(f"Customer {customer} not found.", "NOT_FOUND")

        profile = frappe.parse_json(profile) if isinstance(profile, str) else (profile or {})
        services = frappe.parse_json(services) if isinstance(services, str) else (services or [])

        existing = frappe.db.get_value("MSP Customer Profile", {"customer": customer}, "name")
        doc = (
            frappe.get_doc("MSP Customer Profile", existing)
            if existing
            else frappe.new_doc("MSP Customer Profile")
        )

        doc.customer = customer

        for field in PROFILE_FIELDS:
            if field in profile:
                doc.set(field, profile.get(field))

        if doc.price_list_valid_upto and doc.contract_start_date:
            if frappe.utils.getdate(doc.price_list_valid_upto) < frappe.utils.getdate(
                doc.contract_start_date
            ):
                raise ValidationError(
                    "The price list cannot expire before the contract starts.", "VALIDATION_ERROR"
                )

        doc.service_eligibility = []

        for row in services:
            if not frappe.utils.cint(row.get("is_eligible")):
                continue

            doc.append(
                "service_eligibility",
                {
                    "service_item": row.get("service_item"),
                    "is_eligible": 1,
                },
            )

        doc.save()
        frappe.db.commit()

        return ContractService.get_contract(customer)
