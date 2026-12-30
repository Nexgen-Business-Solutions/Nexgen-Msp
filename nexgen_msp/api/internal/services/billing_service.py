import calendar
import datetime
import hashlib
import html
import json
import math

import frappe
from frappe.utils import add_days, flt, getdate

from nexgen_msp.api.internal.services.accounting_dimension_service import (
    AccountingDimensionService,
)
from nexgen_msp.api.internal.services import coverage_resolver
from nexgen_msp.api.internal.services.contract_service import ContractService
from nexgen_msp.api.internal.services.service_definition_service import (
    ServiceDefinitionService,
)
from nexgen_msp.api.internal.services.billing import accounting, money
from nexgen_msp.utils import billing_marks, erpnext_bridge, permissions, pricing
from nexgen_msp.utils import intervals as coverage_intervals
from nexgen_msp.utils.catalogue import BILLING_UOM
from nexgen_msp.utils.errors import NotFoundError, ValidationError

# a suspended service belongs here too: it was provided over the days before it was paused,
# and those days are billed — the pause itself comes off in the arithmetic below
BILLABLE_OPERATIONAL = ("Pending Setup", "Active", "Suspended", "Ended")

BILLABLE_BILLING_STATUS = ("Billable", "On Hold", "Ended")

LIVE_CONTRACT_STATUSES = ("Active", "Suspended")

MONTHS_PER_PERIOD = {"Monthly": 1, "Quarterly": 3, "Annually": 12}

# days are billed five at a time, rounded up: six days are charged ten, three are charged five
DAY_BLOCK = 5

# the invoiced quantity is a number of months, and half months are routine

DISPLAY_ONLY = (
    "service_name",
    "user_name",
    "email",
    "hostname",
    "serial_number",
    "department",
    "user_status",
    "device_type",
    "billed_to",
    "operational_status",
    "effective_start_date",
    "effective_end_date",
    "last_billed_on",
    "segment_id",
)

# a run nobody has approved yet: still being worked on, and still the preparer's to drop
UNSETTLED_STATUSES = ("Draft", "Validating", "Exception", "Ready for Approval")

RUN_STATUSES = (
    "Draft",
    "Validating",
    "Exception",
    "Ready for Approval",
    "Approved",
    "Invoice Drafted",
    "Invoiced",
    "Cancelled",
)


class BillingService:
    @staticmethod
    def _guard_admin():
        ContractService._guard_admin()

    @staticmethod
    def _period_days(period_start, period_end):
        return (getdate(period_end) - getdate(period_start)).days + 1

    @staticmethod
    def _suspended_intervals(assignment, suspensions, window_start, window_end, blocked=None):
        """The stretches of the window the service was paused over, both ends included.

        A pause runs from the day it started to the day before it was resumed: the day of
        the resume is billable again, so it never belongs to the pause. A pause nobody
        closed has no end of its own — on a service closed while it was suspended it stops
        on the end date, because nothing was provided after that day either way, and
        otherwise it runs to the end of whatever window is being asked about.

        The log cannot hold overlapping intervals, so the caller may sum them as they are.
        """
        window_start = getdate(window_start)
        window_end = getdate(window_end)

        if window_end < window_start:
            return []

        # days already charged for are cut out exactly like a pause: nobody owes them
        # twice, and every count below is built on these stretches
        held = coverage_intervals.intersect(
            blocked or [], coverage_intervals.span(window_start, window_end)
        )

        if not suspensions:
            return held

        ended_on = getdate(assignment.effective_end_date) if assignment.effective_end_date else None
        intervals = []

        for row in suspensions:
            if not row.suspended_on:
                continue

            paused_from = getdate(row.suspended_on)

            if row.resumed_on:
                paused_to = getdate(add_days(getdate(row.resumed_on), -1))
            else:
                paused_to = min(ended_on, window_end) if ended_on else window_end

            first = max(paused_from, window_start)
            last = min(paused_to, window_end)

            if last >= first:
                intervals.append((first, last))

        return coverage_intervals.merge(intervals + held)

    @staticmethod
    def _suspended_days(assignment, suspensions, window_start, window_end, blocked=None):
        """How many days of the window the service was paused over, both ends included."""
        return sum(
            (last - first).days + 1
            for first, last in BillingService._suspended_intervals(
                assignment, suspensions, window_start, window_end, blocked
            )
        )

    @staticmethod
    def _billable_days(assignment, period_start, period_end, suspensions=None):
        """Days the service was actually live inside the billing period, both ends included.

        A day the service was paused over is not a day it was provided, so the pauses come
        off the stretch the period and the assignment have in common.
        """
        start = getdate(assignment.effective_start_date)
        end = getdate(assignment.effective_end_date) if assignment.effective_end_date else None

        window_start = max(start, getdate(period_start))
        window_end = min(end, getdate(period_end)) if end else getdate(period_end)

        if window_end < window_start:
            return 0

        days = (window_end - window_start).days + 1
        paused = BillingService._suspended_days(
            assignment, suspensions, window_start, window_end
        )

        return max(days - paused, 0)

    @staticmethod
    def _period_end_of(day, frequency):
        """The last day of the calendar month, quarter or year this day falls in.

        A contract billed in advance is paid for a period that has not happened yet, and the
        period a customer recognises is the calendar one: a quarter ends on 31 March, not on
        the day before the anniversary of a contract they never read.
        """
        day = getdate(day)
        span = MONTHS_PER_PERIOD.get(frequency, 1)

        if span >= 12:
            return datetime.date(day.year, 12, 31)

        last_month = day.month + (span - (day.month - 1) % span) - 1

        return datetime.date(
            day.year, last_month, calendar.monthrange(day.year, last_month)[1]
        )

    @staticmethod
    def checkpoint(customer):
        """How far this customer is already billed, from whichever source says the latest.

        There are two, and they are not the same kind of thing. What our own runs charged
        is read back from the runs themselves, credits netted off, so a period given back
        in full stops counting as billed. What preceded this application is the date the
        customer was taken on with — no run on file is not the same thing as never having
        been billed, and reading only the runs is what made a customer onboarded with
        history look brand new.
        """
        billed = max(
            (
                getdate(row.period_end)
                for row in BillingService.net_billed_periods(customer)
            ),
            default=None,
        )
        marks = [
            mark for mark in (billed, BillingService.imported_mark(customer)) if mark
        ]

        return max(marks) if marks else None

    @staticmethod
    def imported_mark(customer):
        """The date this customer was taken on with: what somebody else's invoices covered.

        Only an import or an administrator writes it. Nothing derived from our own runs is
        ever written back onto it, or a credit note would leave behind a mark that looks
        like external history and keeps a period from ever being billed again.
        """
        stamped = frappe.db.get_value("Customer", customer, "msp_last_billed_on")

        return getdate(stamped) if stamped else None

    @staticmethod
    def covered_through(customer, frequency, timing):
        """The last day already paid for, which is not always the day of the last billing."""
        return BillingService.covered_from(
            BillingService.checkpoint(customer), frequency, timing
        )

    @staticmethod
    def covered_from(mark, frequency, timing):
        """How far one mark reaches.

        Billed in arrears, a customer has paid for the days up to that mark. Billed in
        advance, the same mark paid for the whole period it falls in — so a quarter billed
        on 24 July is covered to 30 September, and billing it again would charge it twice.
        """
        if not mark:
            return None

        if timing == "In Advance":
            return BillingService._period_end_of(mark, frequency)

        return getdate(mark)

    @staticmethod
    def _calendar_months(period_start, period_end):
        """Every calendar month the period touches, clipped to the period at both ends."""
        start = getdate(period_start)
        end = getdate(period_end)
        months = []

        cursor = datetime.date(start.year, start.month, 1)

        while cursor <= end:
            last = datetime.date(
                cursor.year, cursor.month, calendar.monthrange(cursor.year, cursor.month)[1]
            )
            months.append((max(cursor, start), min(last, end), last.day))

            cursor = datetime.date(cursor.year + (cursor.month == 12), cursor.month % 12 + 1, 1)

        return months

    @staticmethod
    def _billed_days(days, days_in_month):
        """Days are billed in blocks of five, rounded up.

        A service that ran six days is charged ten, three days is charged five. Rounding
        up is what makes a service that really ran impossible to bill at nothing, so no
        floor is needed underneath.

        Capped at the month itself: a full month is a month, never more. Without the cap
        a 31-day month would round to 35 and bill 1.13 instalments.
        """
        if days <= 0:
            return 0

        return min(-(-days // DAY_BLOCK) * DAY_BLOCK, days_in_month)

    @staticmethod
    def _unused_months(method, period_start, period_end):
        """The share of a billed period that was never consumed.

        A charge rounds a partial month up to the next five-day block, because a service
        that really ran must never be billed at nothing. A credit cannot do the same: giving
        back ten days for six unused ones would return more than was charged for those days,
        and a credit may never exceed the unused invoiced portion. The share given back is
        therefore exact — six days of a thirty-day month are six thirtieths, not two blocks.
        """
        return flt(BillingService._unused_share(method, [(period_start, period_end)]), 3)

    @staticmethod
    def _unused_share(method, stretches):
        """The same share, unrounded, so several stretches add up before they are rounded.

        Rounding each stretch first and adding afterwards gives a different figure from the
        days themselves: two days plus two days of a thirty-day month are four thirtieths,
        not twice a rounded sixty-seventh.
        """
        months = 0.0

        for first, last in stretches:
            for window_start, window_end, days_in_month in BillingService._calendar_months(
                first, last
            ):
                days = (window_end - window_start).days + 1

                if method == "30-Day Convention":
                    months += min(days, 30) / 30.0
                elif method == "Daily Actual Days":
                    months += min(days, days_in_month) / float(days_in_month)
                else:
                    months += 1.0

        return months

    @staticmethod
    def _billed_stretches(line):
        """The days this line was actually charged for, pauses already taken out."""
        stored = line.get("segments") or line.get("billable_segments_json")

        if isinstance(stored, str):
            try:
                stored = frappe.parse_json(stored)
            except Exception:
                stored = None

        if stored:
            return coverage_intervals.merge(
                [(row["from"], row["to"]) for row in stored if row.get("from") and row.get("to")]
            )

        if line.get("covered_from") and line.get("covered_to"):
            return coverage_intervals.span(line["covered_from"], line["covered_to"])

        return []

    @staticmethod
    def _period_chain(assignment, customer, depth=24):
        """Every period this one replaced, as the records themselves say.

        A change of terms closes the running period the day before and opens a replacement
        on the day, so a service changed twice in a month leaves three periods in a row.
        Reading only the one immediately before it would miss the invoice that paid for
        those days, and the days would be charged a second time.

        Followed by the link the change wrote, and by nothing else. The calendar cannot
        answer this: a service genuinely ended in March and sold again in April leaves the
        same shape as a change, and reading that shape as a replacement would treat the new
        sale's days as already paid for and charge nobody for them. A period nobody said
        was replaced is its own, which for a record written before the link existed is also
        the only honest thing to say about it.
        """
        chain = []
        seen = {assignment.name}
        named = assignment.get("replaces_assignment")

        while named and len(chain) < depth and named not in seen:
            earlier = frappe.db.get_value(
                "MSP Service Assignment",
                named,
                [
                    "name",
                    "customer",
                    "service_item",
                    "assignment_scope",
                    "client_user",
                    "managed_device",
                    "quantity",
                    "effective_start_date",
                    "replaces_assignment",
                ],
                as_dict=True,
            )

            if not earlier:
                break

            # a link is only evidence of a replacement between periods of the same thing
            # for the same holder: anything else is a link somebody wrote by mistake, and
            # inheriting paid coverage across it would charge the wrong customer less
            same = (
                earlier.customer == customer
                and earlier.service_item == assignment.service_item
                and earlier.assignment_scope == assignment.assignment_scope
                and (earlier.client_user or None) == (assignment.get("client_user") or None)
                and (earlier.managed_device or None) == (assignment.get("managed_device") or None)
            )

            if not same:
                break

            chain.append(earlier)
            seen.add(earlier.name)
            named = earlier.replaces_assignment

        return chain

    @staticmethod
    def _charged_value(names, exclude_run=None):
        """What was really charged for these periods, day by day.

        Read off the lines of the runs that actually went out — their own days, their own
        quantity, their own rate — and never off the assignment as it stands now: the
        change being reconciled is precisely what rewrote the assignment, so its quantity
        is no evidence of what any invoice charged.

        Returns a list of (first, last, value_per_day).
        """
        if not names:
            return []

        rows = frappe.db.sql(
            """
            select brl.covered_from, brl.covered_to, brl.billable_days, brl.amount,
                   brl.quantity, brl.unit_rate, brl.discount_percent,
                   brl.billable_months, brl.proration_method,
                   brl.billable_segments_json,
                   case
                       when ifnull(br.credit_note_of, '') != '' then 1
                       when ifnull(br.standalone_credit, 0) = 1 then 1
                       else 0
                   end as gave_back
            from `tabMSP Billing Run Line` brl
            join `tabMSP Billing Run` br on br.name = brl.parent
            where brl.service_assignment in %(names)s
              and ifnull(brl.exception_code, '') = ''
              and br.docstatus < 2
              and br.status in %(charged)s
              and br.name != %(exclude)s
            """,
            {
                "names": tuple(names),
                # a run being prepared counts as well: its days are already held against
                # the coverage, so reading only invoiced ones would price those days at
                # nothing and charge them again the moment that run went out
                "charged": coverage_resolver.CHARGED_STATUSES
                + coverage_resolver.RESERVED_STATUSES,
                "exclude": exclude_run or "",
            },
            as_dict=True,
        )
        priced = []

        for row in rows:
            # the terms this line charged on, kept as terms rather than reduced to money per
            # day. A day's share of a month is not linear under every proration method, so
            # valuing the same days twice — once by the method and once by dividing an
            # amount by days — compares two different things and is wrong by the difference
            basis = flt(row.quantity) * flt(row.unit_rate) * (
                1 - flt(row.discount_percent) / 100.0
            )
            stretches = BillingService._billed_stretches(row) or coverage_intervals.span(
                row.covered_from, row.covered_to
            )

            if not stretches or not basis:
                continue

            if row.gave_back:
                # what was given back, over the days it was given back for. A credit of
                # three units out of eight leaves five paid for: subtracting the days
                # instead would leave none of them paid for, and the five would be charged
                # a second time
                share = flt(
                    BillingService._unused_share(row.proration_method or "None", stretches), 6
                )

                if share <= 0:
                    continue

                basis = -basis * abs(flt(row.billable_months)) / share
            elif flt(row.billable_days) <= 0:
                continue

            for first, last in stretches:
                priced.append((getdate(first), getdate(last), basis))

        return priced

    @staticmethod
    def _prepaid_before(assignment, coverage, window_start, window_end, customer, exclude_run=None):
        """The days of this period somebody has already paid for, and what they paid a day.

        Returns the paid days, the value charged per day over them, and the span this
        period is live for inside the window.
        """
        chain = BillingService._period_chain(assignment, customer)

        if not chain:
            return [], [], []

        live_to = (
            min(getdate(assignment.effective_end_date), getdate(window_end))
            if assignment.effective_end_date
            else getdate(window_end)
        )
        live = coverage_intervals.span(
            max(getdate(assignment.effective_start_date), getdate(window_start)), live_to
        )

        if not live:
            return [], [], []

        charged = []

        for earlier in chain:
            held = coverage.get(earlier.name) or coverage_resolver.coverage_of(
                [{"name": earlier.name}], with_baseline=False, exclude_run=exclude_run
            ).get(earlier.name, {})
            # the days charged, credited ones included: what a credit gave back is taken
            # off the money below, not off the calendar. Three units returned out of eight
            # does not make the day unpaid, and striking the day out would charge the other
            # five again
            charged += coverage_intervals.merge(
                held.get("charged", []) + held.get("reserved", [])
            )

        paid_days = coverage_intervals.intersect(coverage_intervals.merge(charged), live)

        if not paid_days:
            return [], [], []

        # every period of the chain, and this one's own earlier charges: a service changed
        # twice may have been topped up once already, and that top-up is money paid for
        # those same days just as much as the original charge was
        priced = BillingService._charged_value(
            [earlier.name for earlier in chain] + [assignment.name], exclude_run=exclude_run
        )

        return paid_days, BillingService._basis_by_day(priced, paid_days), live

    @staticmethod
    def _basis_by_day(priced, within):
        """What has been charged for each day, added up across every line that charged it.

        Added up, not the dearest of them: five units invoiced once and three more invoiced
        as a top-up are eight units paid for on the days both cover, and reading only the
        larger of the two would charge those three again. Each invoiced line is money
        somebody really asked for.

        Comes back as disjoint stretches, each with the money charged for a day inside it,
        so a run whose terms changed part-way through is answered per stretch rather than
        by one number for the whole of it.
        """
        edges = set()

        for first, last, _basis in priced:
            edges.add(getdate(first))
            edges.add(getdate(add_days(last, 1)))

        for first, last in within:
            edges.add(getdate(first))
            edges.add(getdate(add_days(last, 1)))

        marks = sorted(edges)
        out = []

        for index, begins in enumerate(marks[:-1]):
            ends = add_days(marks[index + 1], -1)

            if not coverage_intervals.intersect(coverage_intervals.span(begins, ends), within):
                continue

            total = sum(
                basis
                for first, last, basis in priced
                if getdate(first) <= begins and getdate(last) >= ends
            )

            if total > 0:
                out.append(((begins, getdate(ends)), total))

        return out

    @staticmethod
    def _quantity_stretches(stretches, prepaid, quantity, paid_by_day, live=None):
        """Each rate stretch cut again wherever what was already paid for it changes.

        A piece covering paid days carries what was paid for those days, so the loop that
        knows the months can work out what is still owed. A piece covering days nobody has
        paid for carries nothing and is charged in full. Days paid at two different amounts
        become two pieces, because one number for both would be wrong for each.
        """
        if not prepaid:
            return [tuple(stretch) + (flt(quantity), None) for stretch in stretches]

        pieces = []

        for stretch in stretches:
            whole = coverage_intervals.span(stretch[0], stretch[1])
            terms = tuple(stretch[2:])

            # the days of this stretch the period was really live for: splitting the whole
            # of it would hand back a piece outside the period's own life, which earns
            # nothing and would read on the invoice as a line charging for no days at all
            if live:
                whole = coverage_intervals.intersect(whole, live)

            for (begins, ends), basis in paid_by_day:
                for first, last in coverage_intervals.intersect(
                    whole, coverage_intervals.span(begins, ends)
                ):
                    pieces.append((first, last) + terms + (flt(quantity), flt(basis)))

            paid_days = coverage_intervals.merge(
                [(begins, ends) for (begins, ends), _basis in paid_by_day]
            )

            for first, last in coverage_intervals.subtract(whole, paid_days):
                pieces.append((first, last) + terms + (flt(quantity), None))

        return sorted(pieces, key=lambda piece: piece[0])

    @staticmethod
    def _owed_over_paid_days(rate, quantity, discount, paid_basis, months=1):
        """What is still owed for days already paid for, said as a quantity at this rate.

        Both sides are valued on the same days under the same proration, so the months
        cancel: what is owed is the difference between the two sets of terms, and the
        quantity that comes to it at this line's own rate is that difference divided by the
        rate. Five units paid for and eight now held, at one price, gives exactly three —
        the case the issue names — whatever proration the contract uses.

        The rate on the line stays the rate that was really agreed. Only the quantity
        carries the difference, and the line says in words when it is doing so, because
        three point eight units of storage is not something anybody ordered.
        """
        net = 1 - flt(discount) / 100.0
        now_owed = flt(rate) * flt(quantity) * net
        owed = now_owed - flt(paid_basis)

        if owed <= 0 or not flt(rate) or not net:
            return 0.0, None

        equivalent = owed / (flt(rate) * net)

        if abs(equivalent - flt(quantity)) < 0.0001:
            return flt(quantity), None

        # what is already paid for and what is now owed are each read off stored figures of
        # their own precision, so a service whose terms came back to exactly what was paid
        # leaves a fraction of a unit behind. A fraction the quantity itself cannot hold is
        # that fraction and nothing else. A quantity the service could really be held at is
        # money owed, however small it looks: five thousandths of a terabyte at a hundred
        # thousand the terabyte is five hundred a month, and a cutoff on the quantity would
        # hand that back for nothing
        places = frappe.get_precision("MSP Service Assignment", "quantity")
        equivalent = flt(equivalent, places)

        if not equivalent:
            return 0.0, None

        # and what rounds to nothing in money is not a charge either, which is a question
        # only the period can answer: the quantity is owed for as long as the stretch runs
        if flt(months) and not flt(
            flt(rate) * equivalent * flt(months) * net,
            frappe.get_precision("MSP Billing Run Line", "amount"),
        ):
            return 0.0, None

        # what the difference is made of, said plainly: the issue asks that added units and
        # a moved price never read as one number nobody can account for
        paid_units = flt(paid_basis) / (flt(rate) * net)
        note = (
            f"Already paid for these days: charged the difference only — "
            f"{flt(equivalent, places)} of {flt(quantity, places)} units at this rate, "
            f"the balance of {flt(paid_units, places)} units already covered."
        )

        return equivalent, note

    @staticmethod
    def _successors(assignment, depth=24):
        """The periods that took this one over, in order, each with the terms it runs on."""
        chain = []
        current = assignment

        for _ in range(depth):
            found = frappe.get_all(
                "MSP Service Assignment",
                filters={
                    "replaces_assignment": current,
                    "operational_status": ("!=", "Cancelled"),
                },
                fields=[
                    "name",
                    "quantity",
                    "agreed_rate",
                    "effective_start_date",
                    "effective_end_date",
                ],
                order_by="effective_start_date asc",
                limit=1,
            )

            if not found:
                break

            chain.append(found[0])
            current = found[0].name

        return chain

    @staticmethod
    def _net_terms_of(successor, customer, terms, overlap):
        """What a replacement period is really worth a month, net of its own discount.

        Priced by the same rules as any other charge — manual override, contract, customer
        price — because a change made through the contract or the price list carries no
        agreed rate of its own, and reading the absence of one as "unchanged" hides every
        rate change that was not typed in by hand.

        A manual rate of nothing is a real rate somebody chose, so it is read as one.
        """
        row = frappe.db.get_value(
            "MSP Service Assignment",
            successor.name,
            [
                "name",
                "service_item",
                "quantity",
                "price_source",
                "agreed_rate",
                "rate_override_reason",
            ],
            as_dict=True,
        )

        if not row:
            return 0.0, "The replacing period could not be read."

        begins = min(first for first, _last in overlap)
        ends = max(last for _first, last in overlap)
        rate, _source, exception, detail, discount = BillingService._rate_for(
            customer, row, terms or {}, begins, ends
        )

        if exception:
            return 0.0, detail or exception

        net = 1 - flt(discount) / 100.0

        return flt(row.quantity) * flt(rate) * net, None

    @staticmethod
    def _owed_after_downgrade(
        line, run_start, run_end, method, remaining, stopped, credited=None, customer=None, terms=None
    ):
        """What a change of terms owes back over days the customer had already paid for.

        A period whose terms moved was charged in advance on the old terms and is being
        served on the new ones. Where the new ones come to less — fewer units, or a lower
        price — the difference over those days is the customer's. Where they come to more,
        nothing is owed back and the difference is charged instead, which happens where the
        charging happens.

        What comes out is a proposal, expressed in months of this very line so that the
        credit note the operator issues multiplies out to exactly the money owed. Nobody is
        refunded by a billing run: the amount is shown, and somebody decides.
        """
        paid = flt(line.get("quantity")) * flt(line.get("unit_rate")) * (
            1 - flt(line.get("discount_percent")) / 100.0
        )

        if paid <= 0:
            return None

        # the days of this line that fall after it stopped being charged for, which are the
        # ones its successors are serving
        served_on = BillingService._billed_stretches(line) or coverage_intervals.span(
            run_start, run_end
        )
        after = coverage_intervals.intersect(
            served_on, coverage_intervals.span(add_days(getdate(stopped), 1), getdate(run_end))
        )
        if not after:
            return None

        # what those days are worth now, net of everything already charged and credited
        # against them. Striking the credited days out instead would say that a credit of
        # three units out of eight settled the whole of them, so a further reduction to
        # three would owe nothing at all
        paid_now = {
            (begins, ends): basis
            for (begins, ends), basis in BillingService._basis_by_day(
                BillingService._charged_value([line["service_assignment"]]), after
            )
        }

        if not paid_now:
            return None

        owed = []
        unresolved = None

        for successor in BillingService._successors(line["service_assignment"]):
            live = coverage_intervals.span(
                successor.effective_start_date,
                successor.effective_end_date or getdate(run_end),
            )
            overlap = coverage_intervals.intersect(after, live)

            if not overlap:
                continue

            revised, refusal = BillingService._net_terms_of(
                successor, customer, terms, overlap
            )

            if refusal:
                # the new terms cannot be priced, so what they are worth is not known.
                # Substituting the old rate would propose a credit of nothing and call it
                # an answer, so the proposal carries the question instead
                unresolved = unresolved or refusal
                continue

            # each stretch against what is still paid for over that stretch, because a
            # credit already given back lands on some of these days and not others
            for (begins, ends), remaining_basis in paid_now.items():
                part = coverage_intervals.intersect(
                    overlap, coverage_intervals.span(begins, ends)
                )

                if not part or revised >= remaining_basis:
                    continue

                owed.append(((remaining_basis - revised) / paid, part))

        if unresolved and not owed:
            covered = coverage_intervals.merge([stretch for stretch in after])

            return {
                "ended_on": None,
                "replaced": True,
                "unresolved": unresolved,
                "unused_from": min(first for first, _last in covered),
                "unused_to": max(last for _first, last in covered),
                "unused_days": sum((last - first).days + 1 for first, last in covered),
                "months": 0.0,
                "segments": [{"from": str(first), "to": str(last)} for first, last in covered],
            }

        if not owed:
            return None

        # each stretch is worth the share of this line's own terms that the new ones fall
        # short by, so the months add up to money without inventing a second kind of line.
        # Kept stretch by stretch as well: three units given back over one week and five
        # over the next are two different amounts a day, and a single total over the whole
        # of it is an average that is right for neither
        components = []

        for share, stretches in owed:
            merged = coverage_intervals.merge(stretches)
            components.append(
                {
                    "months": flt(share * flt(BillingService._unused_share(method, merged), 6), 6),
                    "segments": [
                        {"from": str(first), "to": str(last)} for first, last in merged
                    ],
                }
            )

        months = sum(part["months"] for part in components)
        months = min(flt(months, 6), flt(remaining))

        if months <= 0:
            return None

        segments = coverage_intervals.merge(
            [stretch for _share, stretches in owed for stretch in stretches]
        )

        return {
            "ended_on": None,
            "replaced": True,
            "unused_from": min(first for first, _last in segments),
            "unused_to": max(last for _first, last in segments),
            "unused_days": sum((last - first).days + 1 for first, last in segments),
            "months": months,
            "segments": [{"from": str(first), "to": str(last)} for first, last in segments],
            # the same money, said stretch by stretch, so a credit of two reductions is
            # written as two lines and each keeps the days it is really worth
            "components": components,
        }

    @staticmethod
    def _was_replaced(assignment, stopped=None):
        """Whether another period took this one over, said by the record and not by a date.

        It is the difference between a service that stopped and a service whose price or
        quantity moved, and the two leave the same shape on the calendar: one period ending,
        another starting the next day. A service genuinely ended in March and sold again in
        April looks identical from the outside.

        So only the written link answers. A period nobody said was replaced is read as
        having stopped, which is what it looks like — and on this side of the question that
        is the safe way to be wrong: it proposes a credit somebody has to approve, rather
        than silently withholding one the customer is owed.
        """
        return bool(
            frappe.db.exists(
                "MSP Service Assignment",
                {"replaces_assignment": assignment, "operational_status": ("!=", "Cancelled")},
            )
        )

    @staticmethod
    def _unused_after_billing(
        line,
        run_start,
        run_end,
        method,
        remaining,
        ends=None,
        credited=None,
        pauses=None,
        customer=None,
        terms=None,
    ):
        """What a line billed in advance owes back for days the service was not provided.

        Read off the assignment as it stands now, never off the line: the run was drawn
        before any of this happened, so its own snapshot still shows the service running.
        That gap between what was billed and what happened is the whole of this.

        Two things open such a gap, and only one of them used to be read. A service that
        stopped owes back the days after it stopped. A service that was paused owes back
        the days it stood paused — the pause may have been recorded after the invoice went
        out, and nothing then gives those days back. A pause already known when the line
        was drawn is not in the days it charged, so it cannot be owed twice.

        A third thing looks exactly like the first and is not it. Changing the terms of a
        service closes its period and opens a replacement the next day, so the record shows
        an end date while the service itself never stopped for an hour. Read as a stop, that
        would offer to refund every remaining day of a service the customer is still being
        given — the five units of a service that went from five to eight. So an end date
        with a period carrying on behind it owes nothing back here, and what the change
        itself owes either way is settled where the change is billed.
        """
        assignment = line["service_assignment"]
        ended = (
            ends.get(assignment)
            if ends is not None
            else frappe.db.get_value(
                "MSP Service Assignment", assignment, "effective_end_date"
            )
        )
        stopped = getdate(ended) if ended else None

        if stopped and BillingService._was_replaced(assignment):
            # the service did not stop; its terms moved. What may be owed back is not the
            # remaining days but the part of them the new terms are cheaper by
            return BillingService._owed_after_downgrade(
                line, run_start, run_end, method, remaining, stopped, credited, customer, terms
            )
        rested = (
            pauses.get(assignment, [])
            if pauses is not None
            else frappe.get_all(
                "MSP Service Suspension",
                filters={"parenttype": "MSP Service Assignment", "parent": assignment},
                fields=["suspended_on", "resumed_on"],
                order_by="suspended_on asc",
            )
        )

        # the days of this line the service was not provided over
        unserved = []

        if stopped and stopped < getdate(run_end):
            unserved.append((add_days(stopped, 1), getdate(run_end)))

        for pause in rested:
            paused_on = pause.get("suspended_on")

            if not paused_on:
                continue

            # the day of the resume is served again, so a pause ends the day before it
            back_on = pause.get("resumed_on")
            until = add_days(getdate(back_on), -1) if back_on else getdate(run_end)

            if until >= getdate(paused_on):
                unserved.append((getdate(paused_on), until))

        if not unserved:
            return None

        # the days this very line was billed over, never the run's whole period: a line
        # that stopped in July owes nothing for days another line charged in September
        served = BillingService._billed_stretches(line) or coverage_intervals.span(
            run_start, run_end
        )
        unused = coverage_intervals.intersect(served, coverage_intervals.merge(unserved))
        # what has already been given back is not owed a second time: the proposal is what
        # is left, not what was once due
        unused = coverage_intervals.subtract(unused, credited or [])

        if not unused:
            return None

        unused_from = min(first for first, _last in unused)
        unused_to = max(last for _first, last in unused)
        months = min(
            flt(BillingService._unused_share(method, unused), 3), flt(remaining)
        )

        if months <= 0:
            return None

        return {
            # the day it stopped, where it stopped at all: a pause owes its days back
            # without the service having ended
            "ended_on": stopped,
            "unused_from": unused_from,
            "unused_to": unused_to,
            "unused_days": sum((last - first).days + 1 for first, last in unused),
            "months": flt(months, 6),
            "segments": [{"from": str(first), "to": str(last)} for first, last in unused],
        }

    @staticmethod
    def _billable_months(method, assignment, period_start, period_end, suspensions=None, blocked=None):
        """How many monthly instalments the assignment earns inside the period.

        This is the quantity that reaches the invoice: a monthly rate multiplied by a
        number of months, which is how the printed invoice has always read.

        The days the service was paused over come off month by month, before the rounding:
        a service suspended for a fortnight earns the instalment of the days it really ran,
        and a month it was suspended throughout earns nothing at all.
        """
        start = getdate(assignment.effective_start_date)
        end = getdate(assignment.effective_end_date) if assignment.effective_end_date else None

        months = 0.0
        live_days = 0

        for window_start, window_end, days_in_month in BillingService._calendar_months(
            period_start, period_end
        ):
            live_start = max(start, window_start)
            live_end = min(end, window_end) if end else window_end

            if live_end < live_start:
                continue

            days = (live_end - live_start).days + 1
            days -= BillingService._suspended_days(
                assignment, suspensions, live_start, live_end, blocked
            )

            if days <= 0:
                continue

            live_days += days

            if method == "Daily Actual Days":
                months += BillingService._billed_days(days, days_in_month) / days_in_month
            elif method == "30-Day Convention":
                months += BillingService._billed_days(days, 30) / 30.0
            elif method == "Start Next Month":
                months += 0.0 if start >= window_start and start <= window_end else 1.0
            else:
                months += 1.0

        return flt(months, 3), live_days

    @staticmethod
    def _segment_id(line):
        """A row's pricing/coverage identity, independent of child-row names and discounts."""
        identity = [
            line.get("service_assignment"), line.get("service_item"),
            flt(line.get("unit_rate"), 6), flt(line.get("quantity"), 6),
            line.get("proration_method"), line.get("price_source"),
            [(str(first), str(last)) for first, last in BillingService._billed_stretches(line)],
        ]
        return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()

    @staticmethod
    def _quantity_history(assignments, exclude_run=None):
        """Frozen quantities, including reservations and returns, at their original terms."""
        if not assignments:
            return []
        return frappe.db.sql(
            """
            select brl.service_assignment, brl.unit_rate, brl.quantity,
                   brl.billable_months, brl.proration_method, brl.billable_segments_json,
                   brl.covered_from, brl.covered_to
            from `tabMSP Billing Run Line` brl
            join `tabMSP Billing Run` br on br.name = brl.parent
            join `tabMSP Service Assignment` sa on sa.name = brl.service_assignment
            where brl.service_assignment in %(assignments)s and br.customer = sa.customer
              and br.docstatus < 2 and br.status in %(statuses)s
              and ifnull(br.standalone_credit, 0) = 0
              and ifnull(brl.exception_code, '') = '' and br.name != %(exclude)s
            """,
            {"assignments": tuple(assignments),
             "statuses": coverage_resolver.CHARGED_STATUSES + coverage_resolver.RESERVED_STATUSES,
             "exclude": exclude_run or ""}, as_dict=True,
        )

    @staticmethod
    def _months_for_days(method, days, days_in_month, assignment_start, first):
        if days <= 0:
            return 0.0
        if method == "30-Day Convention":
            return flt(BillingService._billed_days(days, 30) / 30.0, 3)
        if method == "Daily Actual Days":
            return flt(BillingService._billed_days(days, days_in_month) / days_in_month, 3)
        if method == "Start Next Month" and (assignment_start.year, assignment_start.month) == (first.year, first.month):
            return 0.0
        return 1.0

    @staticmethod
    def _month_quantities(row):
        """Read exact monthly allocations; allocate legacy totals without changing history.

        New segments carry their monthly charge. Legacy multi-month lines are allocated
        in proportion to their original rounded monthly coverage, with the final month
        receiving the rounding remainder so no historical quantity is manufactured.
        """
        stored = row.get("billable_segments_json") or []
        stored = frappe.parse_json(stored) if isinstance(stored, str) else stored
        allocated = {}
        for segment in stored:
            if segment.get("month") and "charged_months" in segment:
                month = getdate(segment["month"])
                allocated[month] = allocated.get(month, 0) + flt(segment["charged_months"])
        if allocated:
            return allocated
        spans = BillingService._billed_stretches(row)
        if not spans:
            return {}
        weights = {}
        for first, last, days_in_month in BillingService._calendar_months(spans[0][0], spans[-1][1]):
            month = first.replace(day=1)
            days = coverage_intervals.days(coverage_intervals.intersect(spans, [(first, last)]))
            weights[month] = BillingService._months_for_days(
                row.get("proration_method"), days, days_in_month, getdate("1900-01-01"), month
            )
        weight = sum(weights.values())
        remaining = flt(row.get("billable_months"), 6)
        for index, (month, share) in enumerate(weights.items()):
            value = remaining if index == len(weights) - 1 else flt(
                flt(row.get("billable_months")) * share / weight, 6
            ) if weight else 0
            allocated[month] = value
            remaining = flt(remaining - value, 6)
        return allocated

    @staticmethod
    def _incremental_months(method, assignment, begins, ends, suspensions, blocked, history,
                            rate, quantity):
        """Charge cumulative rounded entitlement less the quantity already charged.

        Calendar days and quantities answer different questions. Removing paid days
        alone still rounds every partition up. This calculation keeps one entitlement
        for each assignment/rate/quantity/month across all billing passes.
        """
        current = BillingService._billable_segments(assignment, begins, ends, suspensions, blocked)
        stretches = coverage_intervals.from_dicts(current)
        live_days = coverage_intervals.days(stretches)
        total, written = 0.0, []
        matching = [row for row in history
                    if row.get("service_assignment") == assignment.name
                    and flt(row.get("unit_rate"), 6) == flt(rate, 6)
                    and flt(row.get("quantity"), 6) == flt(quantity, 6)
                    and row.get("proration_method") == method]
        start = getdate(assignment.effective_start_date)
        for first, last, days_in_month in BillingService._calendar_months(begins, ends):
            month = first.replace(day=1)
            window = [(month, month.replace(day=days_in_month))]
            new = coverage_intervals.intersect(stretches, window)
            if not new:
                continue
            previous, known, charged = [], [], 0.0
            for row in matching:
                parts = coverage_intervals.intersect(BillingService._billed_stretches(row), window)
                if flt(row.get("billable_months")) >= 0:
                    previous.extend(parts)
                    known.extend(parts)
                charged += BillingService._month_quantities(row).get(month, 0)
            # Imported/baseline coverage has days but no local charged quantity. Treat
            # its rounded share as paid; never invent an extra full-month allowance.
            unknown = coverage_intervals.subtract(
                coverage_intervals.intersect(blocked or [], window), known
            )
            prior_days = coverage_intervals.merge(previous + unknown)
            charged += BillingService._months_for_days(
                method, coverage_intervals.days(unknown), days_in_month, start, month
            )
            earned = BillingService._months_for_days(
                method, coverage_intervals.days(coverage_intervals.merge(prior_days + new)),
                days_in_month, start, month,
            )
            incremental = max(flt(earned - max(charged, 0), 6), 0)
            total += incremental
            for index, (opens, closes) in enumerate(new):
                written.append({"from": str(opens), "to": str(closes), "month": str(month),
                                "charged_months": incremental if index == 0 else 0})
        return flt(total, 6), live_days, written

    @staticmethod
    def _covered_window(assignment, period_start, period_end, suspensions=None, blocked=None):
        """The stretch of the period the line was actually live for.

        Two dates cannot describe a stretch with a hole in the middle, and they are not
        asked to: the number of days really billed travels beside them as billable_days.
        What they must never do is name a day the service was paused over, so a pause at
        either end is trimmed off — a line suspended from the 10th to the end of the month
        reads as covering the 1st to the 9th, and one suspended throughout covers nothing
        rather than reading as a full month somebody was never served.
        """
        start = getdate(assignment.effective_start_date)
        end = getdate(assignment.effective_end_date) if assignment.effective_end_date else None

        covered_from = max(start, getdate(period_start))
        covered_to = min(end, getdate(period_end)) if end else getdate(period_end)

        if covered_to < covered_from:
            return None, None

        intervals = BillingService._suspended_intervals(
            assignment, suspensions, covered_from, covered_to, blocked
        )

        for first, last in intervals:
            if first <= covered_from <= last:
                covered_from = getdate(add_days(last, 1))

        for first, last in reversed(intervals):
            if first <= covered_to <= last:
                covered_to = getdate(add_days(first, -1))

        if covered_to < covered_from:
            return None, None

        return covered_from, covered_to

    @staticmethod
    def _billable_segments(assignment, period_start, period_end, suspensions=None, blocked=None):
        """The stretches the line was live over, with the pauses cut out of them.

        Two dates cannot describe a month with a hole in the middle. A service paused from
        the 10th to the 15th was live twice, and an invoice that says "Aug 1 to Aug 31"
        tells the customer something that did not happen.
        """
        start = getdate(assignment.effective_start_date)
        end = getdate(assignment.effective_end_date) if assignment.effective_end_date else None

        first = max(start, getdate(period_start))
        last = min(end, getdate(period_end)) if end else getdate(period_end)

        if last < first:
            return []

        paused = BillingService._suspended_intervals(
            assignment, suspensions, first, last, blocked
        )
        segments = []
        cursor = first

        for pause_from, pause_to in paused:
            if pause_from > cursor:
                segments.append((cursor, getdate(add_days(pause_from, -1))))

            cursor = max(cursor, getdate(add_days(pause_to, 1)))

        if cursor <= last:
            segments.append((cursor, last))

        return [
            {"from": str(begins), "to": str(ends)}
            for begins, ends in segments
            if ends >= begins
        ]

    @staticmethod
    def _holder_contexts(devices, period_start, period_end):
        """Who was holding each of these machines over the period, in one query.

        A run of a thousand lines used to ask this a thousand times.
        """
        if not devices:
            return {}

        rows = frappe.db.sql(
            """
            select holder.parent as device,
                   coalesce(person.full_name, holder.client_user) as who,
                   holder.from_date, holder.to_date
            from `tabMSP Device Holder` holder
            left join `tabMSP Client User` person on person.name = holder.client_user
            where holder.parenttype = 'MSP Managed Device'
              and holder.parent in %(devices)s
              and holder.from_date <= %(period_end)s
              and (holder.to_date is null or holder.to_date >= %(period_start)s)
            order by holder.parent asc, holder.from_date asc
            """,
            {
                "devices": tuple(devices),
                "period_start": period_start,
                "period_end": period_end,
            },
            as_dict=True,
        )

        held = {}

        for row in rows:
            spell = (
                f"{row.who}: {max(getdate(row.from_date), getdate(period_start))}"
                f" \u2192 "
                f"{min(getdate(row.to_date), getdate(period_end)) if row.to_date else getdate(period_end)}"
            )
            held.setdefault(row.device, []).append(spell)

        return {device: "\n".join(spells) for device, spells in held.items()}

    @staticmethod
    def _holder_context(managed_device, period_start, period_end):
        """Who was holding the machine while it was being billed, read from the history.

        Context only. A device service belongs to the machine, and whoever happened to be
        carrying it never becomes the party billed — but an invoice is easier to answer for
        when it says who had the laptop that month.
        """
        if not managed_device:
            return None

        periods = frappe.db.sql(
            """
            select coalesce(person.full_name, holder.client_user) as who,
                   holder.from_date, holder.to_date
            from `tabMSP Device Holder` holder
            left join `tabMSP Client User` person on person.name = holder.client_user
            where holder.parenttype = 'MSP Managed Device'
              and holder.parent = %(device)s
              and holder.from_date <= %(period_end)s
              and (holder.to_date is null or holder.to_date >= %(period_start)s)
            order by holder.from_date asc
            """,
            {"device": managed_device, "period_start": period_start, "period_end": period_end},
            as_dict=True,
        )

        if not periods:
            return None

        return "\n".join(
            f"{row.who}: {max(getdate(row.from_date), getdate(period_start))}"
            f" \u2192 {min(getdate(row.to_date), getdate(period_end)) if row.to_date else getdate(period_end)}"
            for row in periods
        )

    @staticmethod
    def _rate_for(customer, assignment, terms, period_start, period_end):
        """Resolve the unit rate and the discount that travels with it.

        Returns rate, source, exception code, exception detail, discount percent.
        """
        source = assignment.price_source or "Contract"

        if source == "Manual Override":
            if not assignment.rate_override_reason:
                return None, source, "Unapproved Override", "Manual override without a reason.", 0.0
            if assignment.agreed_rate is None:
                return None, source, "Missing Rate", "Manual override with no agreed rate.", 0.0
            return flt(assignment.agreed_rate), source, None, None, 0.0

        if source == "Unpriced":
            return (
                None,
                source,
                "Missing Rate",
                f"No rate is on file for {assignment.service_item}.",
                0.0,
            )

        if source == "Contract":
            # the price that was in force over the days being billed, never the one in force
            # today: an invoice for August must not be drawn at a September rate
            price = ContractService.current_rate(
                customer, assignment.service_item, period_start
            )

            if not price or not flt(price.price_list_rate):
                price = ContractService.current_rate(
                    customer, assignment.service_item, period_end
                )

            if not price or not flt(price.price_list_rate):
                return (
                    None,
                    source,
                    "Missing Rate",
                    f"No rate covers {assignment.service_item} over "
                    f"{period_start} to {period_end}.",
                    0.0,
                )

            return (
                flt(price.price_list_rate),
                source,
                None,
                None,
                flt(price.msp_discount_percent),
            )

        # the price this customer was given, in force over the days being billed. Asked of
        # the contract's price list instead, a generic price answers for a customer who has
        # one of their own, and the invoice is drawn at a rate nobody agreed to
        price = pricing.customer_price(
            customer,
            assignment.service_item,
            period_start,
            price_list=terms.get("price_list"),
            currency=terms.get("currency"),
        ) or pricing.customer_price(
            customer,
            assignment.service_item,
            period_end,
            price_list=terms.get("price_list"),
            currency=terms.get("currency"),
        )

        if not price:
            return (
                None,
                source,
                "Missing Rate",
                f"No price is on file for {assignment.service_item} for this customer over "
                f"{period_start} to {period_end}.",
                0.0,
            )

        return flt(price), source, None, None, 0.0

    @staticmethod
    def _rate_periods(customer, assignment, terms, period_start, period_end):
        """The window cut into the stretches over which one rate held.

        A rate that changed on the 16th means the month was sold at two prices, and an
        invoice that charges all of it at either one is wrong by the difference. Each
        stretch is priced on its own and the line is split to match.

        A rate that never changed gives one stretch, which is the ordinary case and reads
        exactly as it always did.
        """
        source = assignment.price_source or "Contract"
        window_start = getdate(period_start)
        window_end = getdate(period_end)

        # a rate held by hand on the record, and one that is missing altogether, do not come
        # off a price list and so cannot change part-way through a period
        if source not in ("Contract", "Item Price"):
            rate, source, code, detail, discount = BillingService._rate_for(
                customer, assignment, terms, period_start, period_end
            )

            return [(window_start, window_end, rate, source, code, detail, discount)]

        boundaries = {window_start}

        for row in frappe.db.sql(
            """
            select valid_from, valid_upto
            from `tabItem Price`
            where item_code = %(item)s and selling = 1
              and (customer = %(customer)s or customer is null or customer = '')
              and (valid_from is null or valid_from <= %(period_end)s)
              and (valid_upto is null or valid_upto >= %(period_start)s)
            """,
            {
                "item": assignment.service_item,
                "customer": customer,
                "period_start": period_start,
                "period_end": period_end,
            },
            as_dict=True,
        ):
            if row.valid_from and window_start < getdate(row.valid_from) <= window_end:
                boundaries.add(getdate(row.valid_from))

            if row.valid_upto:
                after = getdate(add_days(row.valid_upto, 1))
                if window_start < after <= window_end:
                    boundaries.add(after)

        marks = sorted(boundaries)
        stretches = []

        for index, begins in enumerate(marks):
            ends = getdate(add_days(marks[index + 1], -1)) if index + 1 < len(marks) else window_end

            if ends < begins:
                continue

            rate, priced_by, code, detail, discount = BillingService._rate_for(
                customer, assignment, terms, begins, ends
            )
            stretches.append((begins, ends, rate, priced_by, code, detail, discount))

        # neighbouring stretches priced the same are one stretch: only a real change splits
        merged = []

        for stretch in stretches:
            if merged and merged[-1][2:] == stretch[2:]:
                merged[-1] = (merged[-1][0], stretch[1]) + stretch[2:]
            else:
                merged.append(stretch)

        return merged or [(window_start, window_end, None, source, "Missing Rate",
                           f"No rate covers {assignment.service_item}.", 0.0)]

    @staticmethod
    def _terms(contract, period_start, period_end):
        """The contract that governs this run, refusing to bill on terms that do not hold."""
        if not contract:
            raise ValidationError("contract is required.", "VALIDATION_ERROR")

        if not frappe.db.exists("MSP Contract", contract):
            raise NotFoundError(f"Contract {contract} not found.", "NOT_FOUND")

        doc = frappe.get_doc("MSP Contract", contract)

        if frappe.db.get_value("Customer", doc.customer, "msp_free_of_charge"):
            raise ValidationError(
                f"{doc.customer} is served free of charge and is never billed.",
                "VALIDATION_ERROR",
            )

        if doc.status != "Active":
            raise ValidationError(
                f"Contract {doc.name} is {doc.status.lower()}, not active.", "VALIDATION_ERROR"
            )

        # nothing outside the contract's own window may be billed under it
        covered_to = f"{doc.end_date}" if doc.end_date else "open-ended"

        if getdate(period_start) < getdate(doc.start_date):
            raise ValidationError(
                f"Contract {doc.name} does not cover this period: it runs from "
                f"{doc.start_date} to {covered_to}, and the period opens on {period_start}.",
                "VALIDATION_ERROR",
            )

        if doc.end_date and getdate(period_end) > getdate(doc.end_date):
            raise ValidationError(
                f"Contract {doc.name} does not cover this period: it ends on {doc.end_date}, "
                f"and the period runs to {period_end}.",
                "VALIDATION_ERROR",
            )

        if doc.price_list_valid_upto and getdate(doc.price_list_valid_upto) < getdate(period_end):
            raise ValidationError(
                f"The price list on {doc.name} is only valid until {doc.price_list_valid_upto}, "
                "which does not cover this period. Set a new price list before billing.",
                "VALIDATION_ERROR",
            )

        services = [row.service_item for row in doc.services]

        if not services:
            raise ValidationError(
                f"Contract {doc.name} covers no service yet.", "VALIDATION_ERROR"
            )

        return {
            "name": doc.name,
            "title": doc.title,
            "customer": doc.customer,
            "services": services,
            "currency": doc.currency,
            "price_list": doc.price_list,
            "proration_method": doc.proration_method or "None",
            "billing_timing": doc.billing_timing or "In Arrears",
            "billing_frequency": doc.billing_frequency or "Monthly",
            "invoice_grouping": doc.invoice_grouping,
            "default_cost_center": doc.default_cost_center,
        }

    @staticmethod
    def _already_invoiced(assignment_name, period_start, period_end, exclude_run=None):
        """A run this line already sits on for an overlapping period, frozen or still open.

        Open drafts count: a customer can be billed in several passes — some people now,
        the rest later — and the only thing that must never happen is the same person
        landing on two runs for the same stretch.
        """
        found = BillingService._invoiced_in(
            [assignment_name], period_start, period_end, exclude_run
        )

        return found.get(assignment_name)

    @staticmethod
    def _invoiced_in(assignment_names, period_start, period_end, exclude_run=None):
        """The same question for a whole run at once, keyed by assignment.

        A preview prices every assignment the contract covers, and asking one at a time cost
        a query per line — thousands of them on a company of any size.
        """
        if not assignment_names:
            return {}

        rows = frappe.db.sql(
            """
            select brl.service_assignment, min(br.name) as run
            from `tabMSP Billing Run Line` brl
            join `tabMSP Billing Run` br on br.name = brl.parent
            join `tabMSP Service Assignment` sa on sa.name = brl.service_assignment
            where brl.service_assignment in %(assignments)s
              -- a run of another company can never have billed this: an assignment belongs
              -- to one customer, and only their runs can double-charge it
              and br.customer = sa.customer
              and br.docstatus < 2
              and br.status not in ('Cancelled')
              and (br.credit_note_of is null or br.credit_note_of = '')
              and ifnull(br.standalone_credit, 0) = 0
              and br.billing_period_start <= %(period_end)s
              and br.billing_period_end >= %(period_start)s
              and br.name != %(exclude)s
            group by brl.service_assignment
            """,
            {
                "assignments": tuple(assignment_names),
                "period_start": period_start,
                "period_end": period_end,
                "exclude": exclude_run or "",
            },
            as_dict=True,
        )

        return {row.service_assignment: row.run for row in rows}

    @staticmethod
    def period_status(contract=None, period_start=None, period_end=None):
        """Whether this period is already covered, asked before anything is generated.

        Cheaper than a preview: it only counts what the contract covers against what has
        already been billed for an overlapping stretch, so the answer can be shown while
        the period is still being typed.
        """
        BillingService._guard_admin()

        if not (contract and period_start and period_end):
            raise ValidationError(
                "contract, period_start and period_end are required.", "VALIDATION_ERROR"
            )

        terms = BillingService._terms(contract, period_start, period_end)

        rows = frappe.db.sql(
            """
            select
                sa.name,
                (select br.name
                    from `tabMSP Billing Run Line` brl
                    join `tabMSP Billing Run` br on br.name = brl.parent
                    where brl.service_assignment = sa.name
                      and br.docstatus < 2
                      and br.status not in ('Cancelled')
                      and (br.credit_note_of is null or br.credit_note_of = '')
                      and ifnull(br.standalone_credit, 0) = 0
                      and br.billing_period_start <= %(period_end)s
                      and br.billing_period_end >= %(period_start)s
                    limit 1) as billed_on
            from `tabMSP Service Assignment` sa
            where sa.customer = %(customer)s
              and sa.service_item in %(services)s
              and sa.billing_status in %(billing)s
              and sa.operational_status in %(operational)s
              and sa.effective_start_date is not null
              and sa.effective_start_date <= %(period_end)s
              and (sa.effective_end_date is null or sa.effective_end_date >= %(period_start)s)
            """,
            {
                "customer": terms["customer"],
                "services": terms["services"],
                "operational": BILLABLE_OPERATIONAL,
                "billing": BILLABLE_BILLING_STATUS,
                "period_start": period_start,
                "period_end": period_end,
            },
            as_dict=True,
        )

        covered = [row for row in rows if row.billed_on]
        runs = sorted({row.billed_on for row in covered})

        return {
            "customer": terms["customer"],
            "eligible": len(rows),
            "already_billed": len(covered),
            "remaining": len(rows) - len(covered),
            "fully_billed": bool(rows) and len(covered) == len(rows),
            "runs": runs,
        }

    @staticmethod
    def build_lines(
        contract,
        period_start,
        period_end,
        exclude_run=None,
        run_discount=0,
        ignore_coverage=False,
        as_known_on=None,
    ):
        """Every assignment the contract covers over the period, priced or flagged with why not."""
        terms = BillingService._terms(contract, period_start, period_end)
        customer = terms["customer"]
        run_discount = flt(run_discount)

        assignments = frappe.db.sql(
            f"""
            select
                sa.name, sa.service_item, sa.assignment_scope, sa.client_user, sa.managed_device,
                sa.quantity, sa.uom, sa.operational_status, sa.billing_status,
                sa.effective_start_date, sa.effective_end_date,
                -- which period this one took over from, where a change wrote it
                sa.replaces_assignment,
                sa.price_source, sa.agreed_rate, sa.rate_override_reason,
                sa.baseline_covered_from, sa.baseline_covered_to, sa.baseline_state,
                sa.internal_notes as line_comment,
                cu.name as holder,
                cu.full_name as user_name,
                cu.email as email,
                cu.department as department,
                cu.lifecycle_status as user_status,
                device.hostname as hostname,
                device.serial_number as serial_number,
                device.device_type as device_type,
                coalesce(item.item_name, sa.service_item) as service_name,
                {billing_marks.BILLED_TO} as last_billed_on
            from `tabMSP Service Assignment` sa
            left join `tabItem` item on item.name = sa.service_item
            left join `tabMSP Client User` cu on cu.name = sa.client_user
            left join `tabMSP Managed Device` device on device.name = sa.managed_device
            where sa.customer = %(customer)s
              and sa.service_item in %(services)s
              and sa.billing_status in %(billing)s
              and sa.operational_status in %(operational)s
              and sa.effective_start_date is not null
              and sa.effective_start_date <= %(period_end)s
              and (sa.effective_end_date is null or sa.effective_end_date >= %(period_start)s)
            group by sa.name
            order by sa.service_item asc, sa.name asc
            """,
            {
                "customer": customer,
                "services": terms["services"],
                "operational": BILLABLE_OPERATIONAL,
                "billing": BILLABLE_BILLING_STATUS,
                "period_start": period_start,
                "period_end": period_end,
            },
            as_dict=True,
        )

        # the pauses of every assignment at once: a run prices hundreds of lines, and the
        # log cannot be read off the rows above — a child table never comes back from SQL
        suspensions_by_assignment = {}

        if assignments:
            for row in frappe.get_all(
                "MSP Service Suspension",
                filters={
                    "parenttype": "MSP Service Assignment",
                    "parent": ("in", [row.name for row in assignments]),
                },
                fields=["parent", "suspended_on", "resumed_on"],
                order_by="parent asc, suspended_on asc",
            ):
                suspensions_by_assignment.setdefault(row.parent, []).append(row)

        method = terms["proration_method"]
        period_days = BillingService._period_days(period_start, period_end)

        # what the customer has already paid for, and the day that payment was made. A line
        # that was live when the mark was set was part of that billing; one that started
        # afterwards was not, and is the whole of what there is left to charge.
        # a charge raised on a given day could not know of an end recorded afterwards: it
        # charged the whole period, and that is precisely what makes the unused days owed
        # back once the end is known. Reconstructing it any other way would record a charge
        # that was never made and leave nothing to credit.
        if as_known_on:
            # somebody who arrived after the charge went out was not on it, and an end
            # recorded afterwards was not known to it
            assignments = [
                row
                for row in assignments
                if getdate(row.effective_start_date) <= getdate(as_known_on)
            ]

            for row in assignments:
                if row.effective_end_date and getdate(row.effective_end_date) > getdate(
                    as_known_on
                ):
                    row.effective_end_date = None

        # recording a charge that was already raised reads the period as it stood then, so
        # the coverage the same charge established cannot be used to rule it out
        # what this customer was taken on with, and how far that payment reached. Our own
        # runs are not read here: a run says who was on it line by line, and those lines
        # are what `coverage_of` below answers with.
        mark = None if ignore_coverage else BillingService.imported_mark(customer)
        already_paid = (
            None
            if not mark
            else BillingService.covered_from(
                mark, terms["billing_frequency"], terms["billing_timing"]
            )
        )
        holder_contexts = BillingService._holder_contexts(
            sorted({row.managed_device for row in assignments if row.managed_device}),
            period_start,
            period_end,
        )
        # what has really been charged for each of them, day by day: the stretches their
        # own submitted lines carry, plus the coverage they were taken on with. Never the
        # period of a run, never a line carried as an exception.
        coverage = (
            {}
            if ignore_coverage
            else coverage_resolver.coverage_of(assignments, exclude_run=exclude_run)
        )
        invoiced_by_assignment = BillingService._invoiced_in(
            [row.name for row in assignments], period_start, period_end, exclude_run
        )
        history = [] if ignore_coverage else BillingService._quantity_history(
            [row.name for row in assignments], exclude_run
        )
        lines = []

        for assignment in assignments:
            suspensions = suspensions_by_assignment.get(assignment.name, [])

            invalid_dates = bool(
                assignment.effective_end_date
                and getdate(assignment.effective_end_date)
                < getdate(assignment.effective_start_date)
            )
            quantity = flt(assignment.quantity or 0)
            invoiced_in = invoiced_by_assignment.get(assignment.name)

            # what the machine and the person were on the day this was priced: read back in
            # five years, the run must say the same thing it says today
            snapshot = {
                "service_name_snapshot": assignment.service_name,
                # a quantity means nothing without its unit, and the unit can be renamed
                "uom_snapshot": assignment.uom,
                "user_name_snapshot": assignment.user_name,
                "email_snapshot": assignment.email,
                "department_snapshot": assignment.department,
                "hostname_snapshot": assignment.hostname,
                "serial_snapshot": assignment.serial_number,
                "device_type_snapshot": assignment.device_type,
                "holder_context_snapshot": holder_contexts.get(assignment.managed_device),
            }

            stretches = BillingService._rate_periods(
                customer, assignment, terms, period_start, period_end
            )

            # The days this assignment is already covered for, cut out of everything below
            # exactly as a pause is. A fortnight billed inside a quarter leaves the rest of
            # the quarter billable, which is what two dates could never say.
            #
            # The company-wide mark remains the answer only where there is nothing
            # per-assignment to read — a customer taken on with a date and no run behind
            # it, and no baseline frozen on the line yet.
            held = coverage.get(assignment.name, {})
            blocked = coverage_intervals.merge(
                held.get("charged", []) + held.get("reserved", [])
            )
            # what the historical reconciliation says about this very assignment: days
            # somebody confirmed against the original invoice, a service it found absent
            # from that invoice, or a question nobody has answered. A baseline nobody
            # confirmed proves nothing either way — those days are not billed, and they
            # are not treated as paid either, so the line carries the question.
            said = coverage_resolver.states(assignment)
            unverified = coverage_resolver.unconfirmed_baseline(assignment, until=period_end)

            # The date a customer was taken on with is the coarsest evidence there is: it
            # says a period was paid for, never by whom. It therefore answers only for an
            # assignment the reconciliation never reached — a baseline naming this very
            # service outranks it, whether it confirms the days, says the service was
            # never on that invoice, or says nobody knows yet. Reading the company-wide
            # date over such a statement is what let a service absent from the original
            # invoice read as paid, and a confirmed baseline be stretched months past what
            # it attests. Our own charges come off separately, line by line, above.
            if (
                not said["spoken_for"]
                and mark
                and already_paid
                and getdate(assignment.effective_start_date) <= mark
            ):
                blocked = coverage_intervals.merge(
                    blocked + coverage_intervals.span("1900-01-01", already_paid)
                )

            # the days the periods this one replaced were already charged for, and what was
            # charged for them a day: over those days only the difference is owed
            prepaid, paid_by_day, live_span = BillingService._prepaid_before(
                assignment, coverage, period_start, period_end, customer, exclude_run
            )
            pieces = BillingService._quantity_stretches(
                stretches, prepaid, quantity, paid_by_day, live_span
            )

            if not pieces:
                # the whole of it was paid for: the days are covered, and the line that says
                # so is the one an administrator needs to see
                blocked = coverage_intervals.merge(blocked + prepaid)
                pieces = [tuple(stretch) + (quantity, None) for stretch in stretches]

            for (
                begins,
                ends,
                rate,
                source,
                rate_exception,
                rate_detail,
                rate_discount,
                line_quantity,
                paid_basis_here,
            ) in pieces:
                exception_code = None
                exception_detail = None
                paid_note = None

                # a discount carried by the rate applies as long as that rate does, and the
                # run's own discount comes on top of it — the two are granted for different
                # reasons, so they add up rather than one replacing the other. Settled here
                # because what is still owed over days already paid for is a net amount
                rate_discount = flt(rate_discount)
                discount = min(rate_discount + run_discount, 100.0)

                months, billable_days, segments = BillingService._incremental_months(
                    method, assignment, begins, ends, suspensions, blocked,
                    history, rate=rate, quantity=line_quantity,
                )

                if paid_basis_here is not None:
                    line_quantity, paid_note = BillingService._owed_over_paid_days(
                        rate, quantity, discount, paid_basis_here, months
                    )

                    if line_quantity <= 0:
                        # already paid for, and nothing further is owed. Money owed back is
                        # given back by somebody, not quietly billed as a negative line
                        continue
                covered_from, covered_to = BillingService._covered_window(
                    assignment, begins, ends, suspensions, blocked
                )
                # what the line was owed before anything was taken off it, so a stretch
                # fully held by an earlier charge can be told apart from one nobody owed
                owed_at_all = BillingService._billable_segments(
                    assignment, begins, ends, suspensions
                )

                if invalid_dates:
                    exception_code = "Invalid Dates"
                    exception_detail = "End date precedes start date."
                elif quantity <= 0:
                    exception_code = "Negative Quantity"
                    exception_detail = f"Quantity is {quantity}."
                # said before `Already Covered`: when both apply, the honest answer is the
                # one that admits nobody has checked. Claiming the days are paid for would
                # bury the very question somebody has to settle.
                elif unverified and coverage_intervals.intersect(
                    coverage_intervals.span(begins, ends), unverified
                ):
                    exception_code = "Unverified Coverage"
                    exception_detail = (
                        "This service was taken on as covered to "
                        f"{assignment.baseline_covered_to}, and nobody has confirmed that "
                        "against the original invoice. Confirm the baseline before billing "
                        "or crediting these days."
                    )
                elif owed_at_all and not segments:
                    held = coverage_intervals.span(begins, ends)
                    covered_to_day = max(
                        (
                            last
                            for first, last in blocked
                            if coverage_intervals.intersect([(first, last)], held)
                        ),
                        default=None,
                    )
                    exception_code = "Already Covered"
                    exception_detail = (
                        f"Already paid for up to {covered_to_day}, which covers the whole"
                        " period."
                        if covered_to_day
                        else "Already paid for over the whole period."
                    )
                elif rate_exception:
                    exception_code = rate_exception
                    exception_detail = rate_detail

                # a stretch the service was never live over is not a line of its own: it
                # would print a zero on the invoice for days nobody was served. A line that
                # was never live at all still appears once, so nobody wonders where it went
                if not billable_days and not exception_code and len(stretches) > 1:
                    continue

                if rate_discount and run_discount:
                    discount_source = "Rate + Run"
                elif rate_discount:
                    discount_source = "Rate"
                elif run_discount:
                    discount_source = "Run"
                else:
                    discount_source = None

                gross = 0.0 if exception_code else flt(rate) * line_quantity * months
                amount = gross * (1 - flt(discount) / 100.0)

                lines.append(
                    {
                        "service_assignment": assignment.name,
                        "service_item": assignment.service_item,
                        "service_name": assignment.service_name,
                        "user_name": assignment.user_name,
                        "email": assignment.email,
                        "hostname": assignment.hostname,
                        "serial_number": assignment.serial_number,
                        "department": assignment.department,
                        "user_status": assignment.user_status,
                        "device_type": assignment.device_type,
                        "billed_to": assignment.assignment_scope,
                        "operational_status": assignment.operational_status,
                        "effective_start_date": assignment.effective_start_date,
                        "effective_end_date": assignment.effective_end_date,
                        "last_billed_on": assignment.last_billed_on,
                        "assignment_scope": assignment.assignment_scope,
                        "client_user": assignment.client_user,
                        "managed_device": assignment.managed_device,
                        # what this line charges for, which over days already paid for at a
                        # smaller quantity is only what was added to the service
                        "quantity": line_quantity,
                        "billable_days": billable_days,
                        "period_days": period_days,
                        "covered_from": covered_from,
                        "covered_to": covered_to,
                        "billable_months": flt(months, 6),
                        "gross_amount": flt(gross, 2),
                        "discount_percent": flt(discount, 2),
                        "discount_source": discount_source,
                        "unit_rate": rate,
                        "price_source": source,
                        "proration_method": method,
                        "amount": flt(amount, 2),
                        "exception_code": exception_code,
                        "exception_detail": exception_detail,
                        # what the service carries, plus — when a line charges only the
                        # difference over days already paid for — what that difference is
                        "line_comment": " · ".join(
                            part for part in (assignment.line_comment, paid_note) if part
                        )
                        or None,
                        "billable_segments_json": frappe.as_json(segments),
                        **snapshot,
                    }
                )

                if not exception_code:
                    history.append(lines[-1])
                    # Later price/quantity pieces must see the same reservation they
                    # would see if this piece had been saved in an earlier run. Quantity
                    # history alone only matches the same pricing basis.
                    blocked = coverage_intervals.merge(
                        blocked + BillingService._billed_stretches(lines[-1])
                    )

        return lines, terms

    @staticmethod
    def _matches(line, filters):
        """A filter that cannot apply to a line excludes it, rather than silently passing it."""
        if not filters:
            return True

        def wanted(key):
            value = filters.get(key)
            if value in (None, "", []):
                return None
            return value if isinstance(value, list) else [value]

        checks = (
            ("statuses", "operational_status"),
            ("billed_to", "billed_to"),
            ("services", "service_item"),
            ("device_types", "device_type"),
            ("departments", "department"),
            ("user_statuses", "user_status"),
        )

        for key, field in checks:
            allowed = wanted(key)
            if allowed and line.get(field) not in allowed:
                return False

        started = line.get("effective_start_date")

        if filters.get("started_after"):
            if not started or getdate(started) < getdate(filters["started_after"]):
                return False

        if filters.get("started_before"):
            if not started or getdate(started) > getdate(filters["started_before"]):
                return False

        # a line never billed cannot sit inside a "last billed between" window
        billed = line.get("last_billed_on")

        if filters.get("last_billed_after"):
            if not billed or getdate(billed) < getdate(filters["last_billed_after"]):
                return False

        if filters.get("last_billed_before"):
            if not billed or getdate(billed) > getdate(filters["last_billed_before"]):
                return False

        if frappe.utils.cint(filters.get("only_billable")) and line.get("exception_code"):
            return False

        search = (filters.get("search") or "").strip().lower()

        if search:
            haystack = " ".join(
                str(line.get(field) or "")
                for field in ("user_name", "service_name", "hostname", "serial_number", "department")
            ).lower()
            if search not in haystack:
                return False

        return True

    @staticmethod
    def filter_options(customer=None):
        """The axes a billing run can be narrowed on, for this customer."""
        BillingService._guard_admin()

        customer = customer or ""

        return {
            "statuses": list(BILLABLE_OPERATIONAL),
            # only the axes that actually exist here — a customer whose services are all
            # billed to people has nothing to choose between
            "billed_to": frappe.db.sql_list(
                """
                select distinct assignment_scope from `tabMSP Service Assignment`
                where customer = %(customer)s and assignment_scope is not null
                  and assignment_scope != ''
                order by assignment_scope asc
                """,
                {"customer": customer},
            ),
            "user_statuses": ["Pending", "Active", "Disabled", "Archived"],
            "services": frappe.db.sql(
                """
                select distinct sa.service_item as value,
                       coalesce(item.item_name, sa.service_item) as label
                from `tabMSP Service Assignment` sa
                left join `tabItem` item on item.name = sa.service_item
                where sa.customer = %(customer)s
                order by label asc
                """,
                {"customer": customer},
                as_dict=True,
            ),
            "device_types": frappe.db.sql_list(
                """
                select distinct device_type from `tabMSP Managed Device`
                where customer = %(customer)s and device_type is not null and device_type != ''
                order by device_type asc
                """,
                {"customer": customer},
            ),
            "departments": frappe.db.sql_list(
                """
                select distinct department from `tabMSP Client User`
                where customer = %(customer)s and department is not null and department != ''
                order by department asc
                """,
                {"customer": customer},
            ),
        }

    @staticmethod
    def preview(
        contract=None,
        period_start=None,
        period_end=None,
        adjustment_of=None,
        filters=None,
        discount_percent=0,
    ):
        """What a run would produce, without writing anything."""
        BillingService._guard_admin()

        if not contract or not period_start or not period_end:
            raise ValidationError(
                "contract, period_start and period_end are required.", "VALIDATION_ERROR"
            )

        lines, terms = BillingService.build_lines(
            contract, period_start, period_end, run_discount=discount_percent
        )

        filters = frappe.parse_json(filters) if isinstance(filters, str) else filters
        total_before = len(lines)

        # counted before the filters run: a line hidden for being blocked is exactly the one
        # the administrator most needs told about, and "hide blocked lines" is on by default
        blocked = {}

        for line in lines:
            if line["exception_code"]:
                blocked[line["exception_code"]] = blocked.get(line["exception_code"], 0) + 1

        lines = [line for line in lines if BillingService._matches(line, filters)]

        return {
            "blocked_count": sum(blocked.values()),
            "blocked_by_code": blocked,
            "contract": terms["name"],
            "contract_title": terms["title"],
            "customer": terms["customer"],
            "matched": len(lines),
            "available": total_before,
            "period_start": period_start,
            "period_end": period_end,
            "currency": terms["currency"],
            "proration_method": terms["proration_method"],
            "billing_frequency": terms["billing_frequency"],
            "lines": lines,
            **BillingService._totals(lines),
        }

    @staticmethod
    def _totals(lines):
        billable = [line for line in lines if not line["exception_code"]]
        exceptions = {}

        for line in lines:
            if line["exception_code"]:
                exceptions[line["exception_code"]] = exceptions.get(line["exception_code"], 0) + 1

        return {
            "line_count": len(lines),
            "billable_count": len(billable),
            "exception_count": len(lines) - len(billable),
            "exceptions_by_code": exceptions,
            "total_amount": flt(sum(line["amount"] for line in billable), 2),
            "total_months": flt(sum(line["billable_months"] for line in billable), 3),
        }

    @staticmethod
    def _billing_identity(customer):
        """Who the run is billed to, as the records read on the day it was drawn.

        A company that moves office in September must not rewrite the August invoice, so
        the name, the tax number, the address and the person to call are copied onto the
        run rather than looked up again every time it is opened.
        """
        details = (
            frappe.db.get_value(
                "Customer", customer, ["customer_name", "tax_id"], as_dict=True
            )
            or frappe._dict()
        )

        address = frappe.db.get_value(
            "Dynamic Link",
            {"link_doctype": "Customer", "link_name": customer, "parenttype": "Address"},
            "parent",
        )
        contact = frappe.db.get_value(
            "Dynamic Link",
            {"link_doctype": "Customer", "link_name": customer, "parenttype": "Contact"},
            "parent",
        )

        return {
            "customer_name_snapshot": details.get("customer_name") or customer,
            "tax_id_snapshot": details.get("tax_id"),
            "billing_address_snapshot": BillingService._address_lines(address),
            "billing_contact_snapshot": BillingService._contact_lines(contact),
        }

    @staticmethod
    def _address_lines(address):
        if not address:
            return None

        row = frappe.db.get_value(
            "Address",
            address,
            ["address_line1", "address_line2", "city", "state", "pincode", "country"],
            as_dict=True,
        )

        if not row:
            return None

        return "\n".join(part for part in row.values() if part) or None

    @staticmethod
    def _contact_lines(contact):
        if not contact:
            return None

        row = frappe.db.get_value(
            "Contact", contact, ["first_name", "last_name", "email_id", "phone"], as_dict=True
        )

        if not row:
            return None

        named = " ".join(part for part in (row.first_name, row.last_name) if part)

        return "\n".join(part for part in (named, row.email_id, row.phone) if part) or None

    @staticmethod
    def generate(
        contract=None,
        period_start=None,
        period_end=None,
        adjustment_of=None,
        include=None,
        discount_percent=0,
    ):
        """Create the run and freeze its draft lines, optionally narrowed to a chosen selection."""
        BillingService._guard_admin()

        if not contract or not period_start or not period_end:
            raise ValidationError(
                "contract, period_start and period_end are required.", "VALIDATION_ERROR"
            )

        include = frappe.parse_json(include) if isinstance(include, str) else include

        def selected_lines():
            built, current_terms = BillingService.build_lines(
                contract, period_start, period_end, run_discount=discount_percent
            )

            if include:
                wanted = set(include)
                built = [line for line in built if line["service_assignment"] in wanted]

            return built, current_terms

        lines, terms = selected_lines()

        if include:
            if not lines:
                raise ValidationError(
                    "None of the selected assignments falls inside this period.",
                    "VALIDATION_ERROR",
                )

        if not lines:
            raise ValidationError(
                "No assignment falls inside this period — nothing to bill.", "VALIDATION_ERROR"
            )

        # A run line has no row to lock until it is inserted. Lock the assignments in a
        # stable order, then rebuild under those locks so another concurrent run that just
        # committed is seen by _invoiced_in instead of charging the same period twice.
        assignment_names = [line["service_assignment"] for line in lines]
        conflicts_before_lock = BillingService._invoiced_in(
            assignment_names, period_start, period_end
        )
        BillingService._lock_assignments(assignment_names)
        conflicts_after_lock = BillingService._invoiced_in(
            assignment_names, period_start, period_end
        )
        concurrent_conflicts = set(conflicts_after_lock) - set(conflicts_before_lock)

        if concurrent_conflicts:
            raise ValidationError(
                "Another billing run was created for these assignments while this one was being prepared.",
                "VALIDATION_ERROR",
            )

        lines, terms = selected_lines()

        doc = frappe.get_doc(
            {
                "doctype": "MSP Billing Run",
                "customer": terms["customer"],
                "contract": terms["name"],
                "billing_period_start": period_start,
                "billing_period_end": period_end,
                "cutoff_datetime": frappe.utils.now(),
                "currency": terms["currency"],
                "discount_percent": flt(discount_percent),
                "status": "Validating",
                "adjustment_of": adjustment_of or None,
                "generation_version": "1",
                "prepared_by": frappe.session.user,
                **BillingService._billing_identity(terms["customer"]),
                "lines": [
                    {k: v for k, v in line.items() if k not in DISPLAY_ONLY} for line in lines
                ],
            }
        ).insert()

        doc.status = "Exception" if doc.exception_count else "Ready for Approval"
        doc.save()
        frappe.db.commit()

        return BillingService.get_run(doc.name)

    @staticmethod
    def _lock_assignments(assignments):
        if not assignments:
            return

        frappe.db.sql(
            """
            select name
            from `tabMSP Service Assignment`
            where name in %(assignments)s
            order by name
            for update
            """,
            {"assignments": tuple(sorted(set(assignments)))},
        )

    @staticmethod
    def revalidate(name=None):
        """Reprice what this run is billing, and only that.

        Two things must survive: what somebody decided to leave out, and what somebody
        decided to take off a price. Rebuilding the whole period would quietly bring back
        every assignment that was deliberately excluded, which is how a run ends up
        invoicing people it was told not to.
        """
        BillingService._guard_admin()

        doc = BillingService._open_run(name)

        scope = {row.service_assignment for row in doc.lines}
        # a discount somebody typed is a decision, not a calculation: it is not recomputed
        manual = {
            BillingService._segment_id(row): flt(row.discount_percent)
            for row in doc.lines
            if row.discount_source == "Manual"
        }

        lines, terms = BillingService.build_lines(
            doc.contract,
            doc.billing_period_start,
            doc.billing_period_end,
            exclude_run=doc.name,
            run_discount=doc.discount_percent,
        )
        lines = [line for line in lines if line["service_assignment"] in scope]

        rebuilt_ids = {BillingService._segment_id(line) for line in lines}
        if set(manual) - rebuilt_ids:
            raise ValidationError(
                "A manually discounted segment changed coverage or pricing. Review "
                "the changed segment in a new billing run; no discount was moved to another row.",
                "VALIDATION_ERROR",
            )
        doc.lines = []
        for line in lines:
            if BillingService._segment_id(line) in manual:
                discount = manual[BillingService._segment_id(line)]
                line = {
                    **line,
                    "discount_percent": discount,
                    "discount_source": "Manual",
                    "amount": flt(flt(line["gross_amount"]) * (1 - discount / 100.0), 2),
                }

            doc.append("lines", {k: v for k, v in line.items() if k not in DISPLAY_ONLY})

        doc.currency = terms["currency"]
        doc.status = "Exception" if any(line["exception_code"] for line in lines) else "Ready for Approval"
        doc.save()
        frappe.db.commit()

        return BillingService.get_run(doc.name)

    @staticmethod
    def remove_from_run(name=None, service_assignment=None):
        """Take something out of this run. The service itself is untouched.

        This is how a blocker that cannot be fixed today stops holding up everything else:
        it leaves this run and can be billed on the next one.
        """
        BillingService._guard_admin()

        doc = BillingService._open_run(name)

        if doc.sales_invoice:
            raise ValidationError(
                "This run already carries an invoice; its scope can no longer change.",
                "INVALID_TRANSITION",
            )

        keep = [
            {
                field: row.get(field)
                for field in row.as_dict(no_default_fields=True)
                if field not in ("name", "parent", "parentfield", "parenttype", "idx")
            }
            for row in doc.lines
            if row.service_assignment != service_assignment
        ]

        if len(keep) == len(doc.lines):
            raise NotFoundError(f"{service_assignment} is not on this run.", "NOT_FOUND")

        if not keep:
            raise ValidationError(
                "A run cannot be emptied. Cancel it instead.", "VALIDATION_ERROR"
            )

        doc.set("lines", keep)
        doc.status = (
            "Exception"
            if any(row.get("exception_code") for row in keep)
            else "Ready for Approval"
        )
        doc.save()
        frappe.db.commit()

        return BillingService.get_run(doc.name)

    @staticmethod
    def add_to_run(name=None, service_assignment=None):
        """Bring something into a run that was left out of it, before anyone approves it."""
        BillingService._guard_admin()

        doc = BillingService._open_run(name)

        if doc.sales_invoice:
            raise ValidationError(
                "This run already carries an invoice; its scope can no longer change.",
                "INVALID_TRANSITION",
            )

        if any(row.service_assignment == service_assignment for row in doc.lines):
            raise ValidationError(
                f"{service_assignment} is already on this run.", "VALIDATION_ERROR"
            )

        lines, terms = BillingService.build_lines(
            doc.contract,
            doc.billing_period_start,
            doc.billing_period_end,
            exclude_run=doc.name,
            run_discount=doc.discount_percent,
        )
        wanted = [line for line in lines if line["service_assignment"] == service_assignment]

        if not wanted:
            raise NotFoundError(
                f"{service_assignment} is not billable over this period.", "NOT_FOUND"
            )

        for line in wanted:
            doc.append("lines", {k: v for k, v in line.items() if k not in DISPLAY_ONLY})

        doc.currency = terms["currency"]
        doc.status = (
            "Exception" if any(row.exception_code for row in doc.lines) else "Ready for Approval"
        )
        doc.save()
        frappe.db.commit()

        return BillingService.get_run(doc.name)

    @staticmethod
    def set_line_discount(name=None, service_assignment=None, discount_percent=0, segment_id=None):
        """Take something off one person or one machine, inside a run not yet frozen.

        Approving a run freezes its figures, so a discount belongs before that — afterwards
        the way back is a credit note.
        """
        BillingService._guard_admin()

        doc = BillingService._open_run(name)

        discount = flt(discount_percent)

        if not math.isfinite(discount) or discount < 0 or discount > 100:
            raise ValidationError(
                "A discount runs from 0 to 100 percent.", "VALIDATION_ERROR"
            )

        candidates = [line for line in doc.lines
                      if (not service_assignment or line.service_assignment == service_assignment)
                      and (not segment_id or BillingService._segment_id(line) == segment_id)]
        if len(candidates) > 1:
            raise ValidationError("Select the specific billing segment to discount.", "VALIDATION_ERROR")
        row = candidates[0] if candidates else None

        if not row:
            raise NotFoundError(
                f"{service_assignment} is not on this run.", "NOT_FOUND"
            )

        row.discount_percent = discount
        row.discount_source = "Manual"
        row.amount = flt(flt(row.gross_amount) * (1 - discount / 100.0), 2)

        doc.save()
        frappe.db.commit()

        return BillingService.get_run(doc.name)

    @staticmethod
    def _open_run(name):
        if not name:
            raise ValidationError("name is required.", "VALIDATION_ERROR")

        if not frappe.db.exists("MSP Billing Run", name):
            raise NotFoundError(f"Billing Run {name} not found.", "NOT_FOUND")

        doc = frappe.get_doc("MSP Billing Run", name)

        if doc.docstatus != 0:
            raise ValidationError(
                f"Billing Run {name} is {doc.status.lower()} and can no longer be changed.",
                "INVALID_TRANSITION",
            )

        return doc

    @staticmethod
    def approve(name=None):
        """Freeze the run. Its numbers stop depending on the operational data."""
        BillingService._guard_admin()

        doc = BillingService._open_run(name)
        doc.submit()
        frappe.db.commit()

        return BillingService.get_run(name)

    @staticmethod
    def finalise(name=None, dimensions=None, exchange_rate=None):
        """Freeze the run and draw its invoice in one go.

        Between the two there is nothing left to decide: freezing is what forbids changing
        the lines, so the confirmation in the middle only ever asked again about numbers
        already reviewed. They are joined here, and joined atomically — if ERPNext refuses
        the invoice, the run is not left frozen with nothing to show for it.
        """
        BillingService._guard_admin()

        # settled before anything is written, so a missing dimension never freezes a run
        AccountingDimensionService.resolve(dimensions)

        doc = BillingService._open_run(name)
        savepoint = "msp_finalise"
        frappe.db.savepoint(savepoint)

        try:
            doc.submit()
            BillingService.create_invoice(name, dimensions, exchange_rate)
        except Exception:
            frappe.db.rollback(save_point=savepoint)
            raise

        return BillingService.get_run(name)

    @staticmethod
    def discard(name=None):
        """Remove a run nobody approved, as though it had never been drawn.

        Cancelling keeps a row for ever, which is right once a run has been approved or
        invoiced: somebody has to be able to see what was dropped and why. A run still being
        prepared has been through nothing — it is a working copy of figures that can be drawn
        again in one click — so keeping it only clutters the register.
        """
        BillingService._guard_admin()

        if not name or not frappe.db.exists("MSP Billing Run", name):
            raise NotFoundError(f"Billing Run {name} not found.", "NOT_FOUND")

        doc = frappe.get_doc("MSP Billing Run", name)

        if doc.docstatus != 0 or doc.sales_invoice or doc.status not in UNSETTLED_STATUSES:
            raise ValidationError(
                "Only a run nobody has approved yet can be deleted. Cancel this one instead, "
                "so the register keeps what was decided.",
                "INVALID_TRANSITION",
            )

        customer, period = doc.customer, doc.billing_period_end

        frappe.db.sql("delete from `tabMSP Billing Run Line` where parent = %s", name)
        frappe.delete_doc("MSP Billing Run", name, force=True, ignore_permissions=True)
        frappe.db.commit()

        return {"name": name, "customer": customer, "billing_period_end": str(period or "")}

    @staticmethod
    def cancel(name=None, reason=None):
        """Cancel a run, and with it the document it posted.

        The accounting side of this is `billing.accounting`: it is the only place entitled to
        cancel a document of ours in ERPNext, and it does it in the same transaction as the
        run so the two can never disagree.
        """
        return accounting.cancel_run(name=name, reason=reason)

    @staticmethod
    def exchange_preview(name=None):
        """What the ledger will use to record a run billed in another currency.

        Shown before invoicing rather than after: an operator who sees CAD appear under a
        USD contract deserves to know where the figure comes from, and to correct it if the
        automatic answer is wrong.
        """
        BillingService._guard_admin()

        if not name or not frappe.db.exists("MSP Billing Run", name):
            raise NotFoundError(f"Billing Run {name} not found.", "NOT_FOUND")

        run = frappe.db.get_value("MSP Billing Run", name, ["currency"], as_dict=True)
        company = frappe.defaults.get_global_default("company")
        company_currency = frappe.db.get_value("Company", company, "default_currency")

        if not run.currency or run.currency == company_currency:
            return {"needed": False, "currency": run.currency, "company_currency": company_currency}

        from erpnext.setup.utils import get_exchange_rate

        try:
            rate = flt(get_exchange_rate(run.currency, company_currency, frappe.utils.today()))
        except Exception:
            rate = 0.0

        return {
            "needed": True,
            "currency": run.currency,
            "company_currency": company_currency,
            "company": company,
            "rate": rate or None,
        }

    @staticmethod
    def _conversion_rate(currency, company_currency, company, override=None):
        """What one unit of the billing currency is worth in the books.

        Selling and accounting are two different questions: the customer is billed in their
        own currency, and the same invoice is recorded in the company's. Only the second
        needs a rate.

        Asked of ERPNext rather than read straight from the table, because ERPNext knows
        where to look — a rate already on file, then the online provider configured in
        Currency Exchange Settings, which it stores as it goes. A rate typed by hand wins
        over both, and is filed as a Currency Exchange record so the invoice rests on a
        record rather than on a keystroke.
        """
        if not currency or currency == company_currency:
            return None

        if override:
            rate = flt(override)

            if rate <= 0:
                raise ValidationError(
                    "The exchange rate must be a positive number.", "VALIDATION_ERROR"
                )

            BillingService._remember_rate(currency, company_currency, rate)

            return rate

        from erpnext.setup.utils import get_exchange_rate

        try:
            rate = flt(get_exchange_rate(currency, company_currency, frappe.utils.today()))
        except Exception:
            rate = 0.0

        if rate > 0:
            return rate

        # nothing on file and nothing online: the operator has to say what it is worth
        raise ValidationError(
            f"This contract bills in {currency} while {company} keeps its books in "
            f"{company_currency}, and no rate could be found — neither on file nor from the "
            "online provider. Enter the rate to use.",
            "EXCHANGE_RATE_REQUIRED",
            400,
        )

    @staticmethod
    def _remember_rate(currency, company_currency, rate):
        today = frappe.utils.today()
        name = frappe.db.get_value(
            "Currency Exchange",
            {"from_currency": currency, "to_currency": company_currency, "date": today},
            "name",
        )

        if name:
            frappe.db.set_value("Currency Exchange", name, "exchange_rate", rate)
            return

        frappe.get_doc(
            {
                "doctype": "Currency Exchange",
                "date": today,
                "from_currency": currency,
                "to_currency": company_currency,
                "exchange_rate": rate,
                "for_selling": 1,
                "for_buying": 1,
            }
        ).insert(ignore_permissions=True)

    @staticmethod
    def _create_order(doc, items, company, conversion_rate, dimensions=None):
        """The order the invoice is drawn from, delivered at the close of the period."""
        # a period already elapsed cannot be delivered in the past, so it delivers on the day
        # the order is raised
        raised = getdate()
        delivery = max(getdate(doc.billing_period_end), raised)

        payload = {
            "doctype": "Sales Order",
            "company": company,
            "customer": doc.customer,
            "order_type": "Sales",
            "transaction_date": raised,
            "delivery_date": delivery,
            "items": [{**item, "delivery_date": delivery} for item in items],
        }

        # A new order has no operator-entered schedule. Honor the customer's ERP
        # template first; only an absent template takes the MSP default. The draft
        # invoice can then carry an explicit template or installment schedule unchanged.
        payload["payment_terms_template"] = (
            frappe.db.get_value("Customer", doc.customer, "payment_terms")
            or BillingService._payment_terms_template()
        )
        if doc.currency:
            payload["currency"] = doc.currency

        if conversion_rate:
            payload["conversion_rate"] = flt(conversion_rate)

        # a Sales Order is an ERPNext record, and no MSP role holds rights on it. The
        # authorisation happened in `finalise`, at `_guard_admin`: that is this application's
        # boundary, and the generic document API stays shut to everybody either way.
        order = erpnext_bridge.insert(
            AccountingDimensionService.stamp(frappe.get_doc(payload), dimensions),
            ignore_permissions=True,
        )
        erpnext_bridge.submit(order)

        return order

    @staticmethod
    def _invoice_from_order(order, conversion_rate, dimensions=None):
        """Draw the invoice off the order, so the two stay linked in the ledger."""
        from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

        invoice = make_sales_invoice(order.name, ignore_permissions=True)
        invoice.posting_date = frappe.utils.today()
        # hold the posting date, or ERPNext moves it to today when the draft is posted later
        invoice.set_posting_time = 1

        if conversion_rate:
            invoice.conversion_rate = flt(conversion_rate)

        return erpnext_bridge.insert(
            AccountingDimensionService.stamp(invoice, dimensions), ignore_permissions=True
        )

    @staticmethod
    def _period_label(doc):
        """How the period reads on the invoice: a quarter is named, a month is spelled out."""
        start = getdate(doc.billing_period_start)
        end = getdate(doc.billing_period_end)

        if start.month == 1 and start.day == 1 and end.month == 12 and end.day == 31:
            return f"Year {start.year}" if start.year == end.year else f"{start.year}–{end.year}"

        if start.year == end.year and (end.month - start.month) == 2 and start.month % 3 == 1:
            return f"Q{(start.month - 1) // 3 + 1} {start.year}"

        if start.year == end.year and start.month == end.month:
            return frappe.utils.formatdate(doc.billing_period_end, "MMMM yyyy")

        return (
            f"{frappe.utils.formatdate(doc.billing_period_start, 'MMM yyyy')} – "
            f"{frappe.utils.formatdate(doc.billing_period_end, 'MMM yyyy')}"
        )

    @staticmethod
    def _units_billed(bucket):
        """The quantity and the months behind a line the invoice counts only in months."""
        def trimmed(value):
            return f"{flt(value):.3f}".rstrip("0").rstrip(".") or "0"

        unit = (bucket["uom"] or "").strip()
        months = trimmed(bucket["spans"])

        return (
            f" — {trimmed(bucket['units'])}{' ' + unit if unit else ''}"
            f" × {months} month{'' if months == '1' else 's'}"
        )

    @staticmethod
    def _invoice_group_key(row):
        return (row.service_item, flt(row.unit_rate, 2), flt(row.discount_percent, 2),
                row.service_assignment if row.assignment_scope == "Customer" else None)

    @staticmethod
    def _invoice_item_of(line):
        stored = line.get("billable_segments_json") or []
        stored = frappe.parse_json(stored) if isinstance(stored, str) else stored
        return next((part.get("sales_invoice_item") for part in stored if part.get("sales_invoice_item")), None)

    @staticmethod
    def _link_invoice_lines(run, order, invoice, grouped):
        """Retain the native accounting row behind each billing segment.

        ERPNext maps a Sales Order Item to `so_detail` on the invoice. Store that
        immutable invoice row reference beside the coverage; never match a future
        return to the first service row with the same price.
        """
        if len(order.items) != len(grouped):
            raise ValidationError("ERPNext changed the order's line grouping. Review the draft before invoicing.", "VALIDATION_ERROR")
        invoice_rows = {item.so_detail: item.name for item in invoice.items if item.so_detail}
        mapped = {}
        for group, order_item in zip(grouped, order.items):
            if not invoice_rows.get(order_item.name):
                raise ValidationError("The invoice has no matching order row. Review the draft before invoicing.", "VALIDATION_ERROR")
            native = next(item for item in invoice.items if item.name == invoice_rows[order_item.name])
            if flt(native.qty, 6) != flt(grouped[group]["months"], 6):
                raise ValidationError("ERPNext rounded the billed quantity. Review the invoice quantity precision before retrying.", "VALIDATION_ERROR")
            mapped[group] = invoice_rows[order_item.name]
        for line in run.lines:
            key = BillingService._invoice_group_key(line)
            if line.exception_code or key not in mapped:
                continue
            stored = frappe.parse_json(line.billable_segments_json) if line.billable_segments_json else []
            stored = [part for part in stored if not part.get("sales_invoice_item")]
            stored.append({"sales_invoice_item": mapped[key]})
            frappe.db.set_value("MSP Billing Run Line", line.name, "billable_segments_json",
                                frappe.as_json(stored), update_modified=False)

    @staticmethod
    def _invoice_groups(doc):
        """One invoice line per service and rate: quantity is the number of months billed.

        Keeping the rate in the key is what lets a correction ride on the same invoice as a
        separate line, exactly as the printed invoice has always shown it.
        """
        grouped = {}

        for row in doc.lines:
            if row.exception_code:
                continue

            months = flt(row.billable_months) * flt(row.quantity or 1)

            if not months:
                continue

            bucket = grouped.setdefault(
                BillingService._invoice_group_key(row),
                {
                    "months": 0.0,
                    "amount": 0.0,
                    "targets": 0,
                    # what the group is about, and the units behind it: a line billed to the
                    # company counts no people and no machines, and its quantity is not months
                    "scopes": set(),
                    "units": 0.0,
                    "uom": None,
                    "spans": 0.0,
                },
            )
            bucket["months"] += months
            bucket["amount"] += flt(row.amount)
            bucket["targets"] += 1
            bucket["scopes"].add(row.assignment_scope)
            bucket["units"] = flt(row.quantity or 1)
            bucket["uom"] = bucket["uom"] or row.uom_snapshot
            bucket["spans"] += flt(row.billable_months)

        return grouped

    @staticmethod
    def create_invoice(name=None, dimensions=None, exchange_rate=None):
        """Group the frozen lines into an order, then the invoice drawn from it.

        The order carries no approval of its own — it is there so the sale follows the
        usual accounting chain rather than appearing straight as an invoice.
        """
        BillingService._guard_admin()

        locked = frappe.db.sql(
            "select name, sales_invoice, sales_order, docstatus, status "
            "from `tabMSP Billing Run` where name = %(run)s for update",
            {"run": name}, as_dict=True,
        )
        if not locked:
            raise NotFoundError(f"Billing Run {name} not found.", "NOT_FOUND")

        # The locking read is current even under a repeatable-read transaction. It is
        # the creation claim, held until the order, invoice and links commit together.
        doc = frappe.get_doc("MSP Billing Run", name, for_update=True)
        for field in ("sales_invoice", "sales_order", "docstatus", "status"):
            setattr(doc, field, locked[0].get(field))
        if doc.sales_invoice:
            frappe.db.commit()
            return BillingService.get_run(name)

        if doc.docstatus != 1 or doc.status not in ("Approved", "Invoice Drafted"):
            raise ValidationError(
                f"Approve Billing Run {name} before invoicing it.", "INVALID_TRANSITION"
            )

        # settled before anything is written, so a missing dimension cannot leave a
        # submitted order behind with no invoice to draw from it
        dimensions = AccountingDimensionService.resolve(dimensions)

        grouped = BillingService._invoice_groups(doc)

        if not grouped:
            raise ValidationError("This run has no billable line.", "VALIDATION_ERROR")

        period_label = BillingService._period_label(doc)
        items = []

        for (service_item, rate, discount, _period), bucket in grouped.items():
            # what the customer reads, which the catalogue name is not always fit for
            item_name = ServiceDefinitionService.label_of(service_item)

            # a service the company itself holds has nobody behind it. Printing "1" in the
            # users column would be a headcount nobody has, so the column says nothing — and
            # the description says what the quantity actually is, since the invoice counts
            # the line in months and a block of storage is not a month
            company_only = bucket["scopes"] == {"Customer"}
            explained = BillingService._units_billed(bucket) if company_only else ""

            item = {
                "item_code": service_item,
                "item_name": item_name,
                "description": (
                    f"{period_label}"
                    f" ({doc.billing_period_start} → {doc.billing_period_end})"
                    f"{explained}"
                ),
                # the headcount behind the line, printed in its own column
                "msp_billed_count": None if company_only else bucket["targets"],
                "qty": flt(bucket["months"], 6),
                "uom": BILLING_UOM,
                "conversion_factor": 1,
                "rate": flt(flt(rate, 2) * (1 - flt(discount) / 100.0), 2),
            }

            if discount:
                # ERPNext prints the list price and what came off it
                item["price_list_rate"] = flt(rate, 2)
                item["discount_percentage"] = flt(discount, 2)

            items.append(item)

        company = frappe.defaults.get_global_default("company")
        company_currency, income_account = frappe.db.get_value(
            "Company", company, ["default_currency", "default_income_account"]
        )

        if not income_account:
            raise ValidationError(
                f"{company} has no default income account. Set one on the Company "
                "(or on each service Item) before invoicing — where revenue is booked "
                "is an accounting decision, not one this app should guess.",
                "VALIDATION_ERROR",
            )

        for item in items:
            item["income_account"] = income_account

        conversion_rate = BillingService._conversion_rate(
            doc.currency, company_currency, company, exchange_rate
        )

        if doc.sales_order:
            order = frappe.get_doc("Sales Order", doc.sales_order, for_update=True)
            if order.docstatus != 1 or order.customer != doc.customer:
                raise ValidationError("The existing order needs accounting review before its invoice can be created.", "VALIDATION_ERROR")
        else:
            order = BillingService._create_order(doc, items, company, conversion_rate, dimensions)
        invoice = BillingService._invoice_from_order(order, conversion_rate, dimensions)
        BillingService._link_invoice_lines(doc, order, invoice, grouped)

        doc.db_set("sales_order", order.name)
        doc.db_set("sales_invoice", invoice.name)
        doc.db_set("status", "Invoice Drafted")
        frappe.db.commit()

        return BillingService.get_run(name)

    @staticmethod
    def invoice_view(name=None):
        """The invoice as ERPNext holds it, for a run that has one.

        Everything here is read back from the Sales Invoice rather than recomputed: taxes,
        totals, what is still outstanding and whether it is paid are ERPNext's answers, not
        ours. The run only supplies the business context around them.
        """
        BillingService._guard_admin()

        if not name or not frappe.db.exists("MSP Billing Run", name):
            raise NotFoundError(f"Billing Run {name} not found.", "NOT_FOUND")

        run = frappe.get_doc("MSP Billing Run", name)

        if not run.sales_invoice:
            return {"run": run.name, "invoice": None}

        doc = frappe.get_doc("Sales Invoice", run.sales_invoice)
        catalogue = AccountingDimensionService.catalogue(doc.company)

        # which people and machines stand behind each line, at the granularity the invoice
        # groups them: one line covers a service at a rate, not a single device
        targets = {}

        for row in run.lines:
            if row.exception_code:
                continue

            key = (row.service_item, flt(row.unit_rate, 2), flt(row.discount_percent, 2))
            targets.setdefault(key, []).append(
                {
                    "user_name": frappe.db.get_value("MSP Client User", row.client_user, "full_name")
                    if row.client_user
                    else None,
                    "hostname": frappe.db.get_value(
                        "MSP Managed Device", row.managed_device, "hostname"
                    )
                    if row.managed_device
                    else None,
                    "serial_number": frappe.db.get_value(
                        "MSP Managed Device", row.managed_device, "serial_number"
                    )
                    if row.managed_device
                    else None,
                    "covered_from": row.covered_from,
                    "covered_to": row.covered_to,
                    "months": flt(row.billable_months),
                    "amount": flt(row.amount),
                }
            )

        items = []

        for row in doc.items:
            key = (row.item_code, flt(row.price_list_rate or row.rate, 2), flt(row.discount_percentage, 2))
            items.append(
                {
                    "idx": row.idx,
                    "item_code": row.item_code,
                    "item_name": row.item_name,
                    "description": row.description,
                    "qty": flt(row.qty),
                    "uom": row.uom,
                    "rate": flt(row.rate),
                    "price_list_rate": flt(row.price_list_rate),
                    "discount_percentage": flt(row.discount_percentage),
                    "amount": flt(row.amount),
                    "income_account": row.income_account,
                    "billed_count": row.get("msp_billed_count"),
                    "dimensions": AccountingDimensionService.on(row, catalogue),
                    "targets": targets.get(key, []),
                }
            )

        return {
            "run": run.name,
            "contract": run.contract,
            "contract_title": frappe.db.get_value("MSP Contract", run.contract, "title")
            if run.contract
            else None,
            "period_label": BillingService._period_label(run),
            "invoice": {
                "name": doc.name,
                "status": doc.status,
                "docstatus": doc.docstatus,
                "company": doc.company,
                "customer": doc.customer,
                "customer_name": doc.customer_name,
                "posting_date": doc.posting_date,
                "due_date": doc.due_date,
                "payment_terms_template": doc.payment_terms_template,
                "currency": doc.currency,
                "conversion_rate": flt(doc.conversion_rate),
                "debit_to": doc.debit_to,
                "net_total": flt(doc.net_total),
                "total_taxes_and_charges": flt(doc.total_taxes_and_charges),
                "grand_total": flt(doc.grand_total),
                "outstanding_amount": flt(doc.outstanding_amount),
                "is_return": bool(doc.is_return),
                "return_against": doc.return_against,
            },
            "dimensions": AccountingDimensionService.on(doc, catalogue),
            "items": items,
            "taxes": [
                {
                    "description": tax.description,
                    "rate": flt(tax.rate),
                    "tax_amount": flt(tax.tax_amount),
                }
                for tax in doc.taxes
            ],
        }

    @staticmethod
    def discard_invoice(name=None):
        """Throw away a drafted invoice so the run can be invoiced again.

        A drafted invoice has not been posted, so nothing is booked and nothing has been
        sent to the customer — it can be redone freely.
        """
        BillingService._guard_admin()

        if not name or not frappe.db.exists("MSP Billing Run", name):
            raise NotFoundError(f"Billing Run {name} not found.", "NOT_FOUND")

        doc = frappe.get_doc("MSP Billing Run", name)

        if not doc.sales_invoice:
            raise ValidationError(f"{name} has no invoice to discard.", "INVALID_TRANSITION")

        invoice = frappe.get_doc("Sales Invoice", doc.sales_invoice)

        if invoice.docstatus != 0:
            raise ValidationError(
                f"{invoice.name} is already posted. Raise a credit note instead of discarding it.",
                "INVALID_TRANSITION",
            )

        accounting.drop_draft(doc)
        doc.db_set("status", "Approved")
        frappe.db.commit()

        return BillingService.get_run(name)

    @staticmethod
    def reopen(name=None):
        """Take an approved run back to a draft that can be rebuilt.

        Approving freezes a run on purpose, so the way back is an amendment: the frozen
        one is cancelled and stays on file, and a fresh draft carries on from it.
        """
        BillingService._guard_admin()

        if not name or not frappe.db.exists("MSP Billing Run", name):
            raise NotFoundError(f"Billing Run {name} not found.", "NOT_FOUND")

        doc = frappe.get_doc("MSP Billing Run", name)

        if doc.sales_invoice:
            raise ValidationError(
                f"This run carries invoice {doc.sales_invoice}. Discard it first — a run "
                "cannot be reopened while an invoice stands against it.",
                "INVALID_TRANSITION",
            )

        if doc.docstatus != 1:
            raise ValidationError(
                f"Billing Run {name} is not frozen, so there is nothing to reopen.",
                "INVALID_TRANSITION",
            )

        with accounting.cancelling_run(name):
            doc.cancel()

        amended = frappe.copy_doc(doc)
        amended.amended_from = doc.name
        amended.status = "Validating"
        amended.cutoff_datetime = frappe.utils.now()
        amended.approved_by = None
        amended.approved_at = None
        amended.insert()

        amended.status = "Exception" if amended.exception_count else "Ready for Approval"
        amended.save()
        frappe.db.commit()

        return BillingService.get_run(amended.name)

    @staticmethod
    def resolve_dispute(name=None, note=None):
        """Close a dispute from the invoice it concerns.

        The invoice itself is untouched: settling a dispute is a decision, and any money
        owed back travels as a credit note.
        """
        BillingService._guard_admin()

        if not name or not frappe.db.exists("MSP Billing Run", name):
            raise NotFoundError(f"Billing Run {name} not found.", "NOT_FOUND")

        doc = frappe.get_doc("MSP Billing Run", name)

        if not doc.disputed:
            raise ValidationError(f"{name} is not disputed.", "INVALID_TRANSITION")

        if doc.dispute_request and frappe.db.exists("MSP Request", doc.dispute_request):
            request = frappe.get_doc("MSP Request", doc.dispute_request)
            request.status = "Completed"

            if note:
                request.rejection_reason = note

            request.save(ignore_permissions=True)

        doc.db_set("disputed", 0)
        frappe.db.commit()

        BillingService._notify_dispute_settled(doc, note)

        return BillingService.get_run(name)

    @staticmethod
    def _notify_dispute_settled(doc, note):
        """Tell whoever raised it what came of it."""
        from nexgen_msp.utils import notifications

        if not doc.disputed_by:
            return

        notifications.send(
            "MSP Dispute Settled",
            [doc.disputed_by],
            {
                "full_name": frappe.db.get_value("User", doc.disputed_by, "full_name") or "there",
                "customer": doc.customer,
                "invoice": doc.sales_invoice or doc.name,
                "period": BillingService._period_label(doc),
                "outcome": note or "We have reviewed it and the invoice stands as issued.",
                "link": notifications.portal_url(f"/invoices/{doc.name}"),
            },
            reference_doctype="MSP Billing Run",
            reference_name=doc.name,
        )

    @staticmethod
    def list_runs(
        customer=None,
        customers=None,
        status=None,
        statuses=None,
        contract=None,
        period_from=None,
        period_to=None,
        search=None,
        focus=None,
        start=0,
        page_length=20,
        count_only=False,
    ):
        """The runs, narrowed on any axis the listing offers."""
        BillingService._guard_admin()

        def as_list(value):
            if isinstance(value, str):
                try:
                    # the browser sends a JSON array; a caller naming one customer sends its
                    # name, which is not JSON and must not be read as though it were
                    value = frappe.parse_json(value)
                except Exception:
                    pass

            if value in (None, "", []):
                return []

            return value if isinstance(value, list) else [value]

        wanted_customers = as_list(customers) or as_list(customer)
        wanted_statuses = as_list(statuses) or as_list(status)

        conditions = []
        params = {
            "start": frappe.utils.cint(start),
            "page_length": frappe.utils.cint(page_length) or 20,
        }

        if wanted_customers:
            conditions.append("br.customer in %(customers)s")
            params["customers"] = wanted_customers

        if wanted_statuses:
            conditions.append("br.status in %(statuses)s")
            params["statuses"] = wanted_statuses

        if contract:
            conditions.append("br.contract = %(contract)s")
            params["contract"] = contract

        # a run belongs to the window its period ends in
        if period_from:
            conditions.append("br.billing_period_end >= %(period_from)s")
            params["period_from"] = period_from

        if period_to:
            conditions.append("br.billing_period_end <= %(period_to)s")
            params["period_to"] = period_to

        if search:
            conditions.append(
                "(br.name like %(search)s or br.customer like %(search)s"
                " or br.sales_invoice like %(search)s)"
            )
            params["search"] = f"%{search}%"

        # what somebody has to look at before anything else moves
        if focus == "issue":
            conditions.append("(br.exception_count > 0 or ifnull(br.disputed, 0) = 1)")

        where = (" where " + " and ".join(conditions)) if conditions else ""

        total = frappe.db.sql(f"select count(*) from `tabMSP Billing Run` br {where}", params)[0][0]

        # a tab chip only needs how many there are, never the page behind it
        if count_only:
            return {"total": total, "rows": []}

        rows = frappe.db.sql(
            f"""
            select
                br.name, br.customer, br.contract, br.status, br.credit_note_of,
                br.standalone_credit, br.disputed,
                br.billing_period_start, br.billing_period_end,
                br.currency, br.total_amount, br.exception_count,
                br.sales_invoice, br.adjustment_of, br.reconstructed, br.creation,
                (select count(*) from `tabMSP Billing Run Line` brl where brl.parent = br.name)
                    as line_count
            from `tabMSP Billing Run` br
            {where}
            order by br.creation desc
            limit %(page_length)s offset %(start)s
            """,
            params,
            as_dict=True,
        )

        return {"rows": rows, "total": total}

    @staticmethod
    def get_run(name=None, guard=True):
        if guard:
            BillingService._guard_admin()

        if not name or not frappe.db.exists("MSP Billing Run", name):
            raise NotFoundError(f"Billing Run {name} not found.", "NOT_FOUND")

        doc = frappe.get_doc("MSP Billing Run", name)

        # read from what was written when the run was drawn, never from the records as they
        # stand today: a laptop handed to somebody else in September must not rewrite August
        lines = frappe.db.sql(
            """
            select
                brl.name as line, brl.idx, brl.service_assignment, brl.service_item,
                coalesce(brl.service_name_snapshot, item.item_name, brl.service_item)
                    as service_name,
                coalesce(brl.uom_snapshot, sa.uom) as uom,
                brl.assignment_scope, brl.client_user, brl.managed_device,
                coalesce(brl.user_name_snapshot, legacy_user.full_name) as user_name,
                coalesce(brl.email_snapshot, legacy_user.email) as email,
                coalesce(brl.department_snapshot, legacy_user.department) as department,
                coalesce(brl.hostname_snapshot, legacy_device.hostname) as hostname,
                coalesce(brl.serial_snapshot, legacy_device.serial_number) as serial_number,
                coalesce(brl.device_type_snapshot, legacy_device.device_type) as device_type,
                brl.holder_context_snapshot as holder_context,
                brl.billable_segments_json,
                brl.quantity, brl.billable_days, brl.period_days, brl.billable_months,
                brl.covered_from, brl.covered_to,
                brl.gross_amount, brl.discount_percent, brl.discount_source,
                brl.unit_rate, brl.price_source, brl.proration_method, brl.amount,
                brl.exception_code, brl.exception_detail, brl.line_comment,
                sa.effective_start_date, sa.effective_end_date, sa.operational_status
            from `tabMSP Billing Run Line` brl
            left join `tabMSP Service Assignment` sa on sa.name = brl.service_assignment
            left join `tabItem` item on item.name = brl.service_item
            -- only ever reached by a line drawn before the snapshots existed
            left join `tabMSP Client User` legacy_user on legacy_user.name = brl.client_user
            left join `tabMSP Managed Device` legacy_device
                on legacy_device.name = brl.managed_device
            where brl.parent = %(parent)s
            order by brl.exception_code desc, brl.service_item asc, brl.idx asc
            """,
            {"parent": name},
            as_dict=True,
        )

        for row in lines:
            row["segment_id"] = BillingService._segment_id(row)
            row["segments"] = (
                [{"from": part["from"], "to": part["to"]}
                 for part in frappe.parse_json(row.billable_segments_json)
                 if part.get("from") and part.get("to")]
                if row.billable_segments_json else []
            )

        # what the ledger says about the document, and whether the run still agrees with it
        found = accounting.state_of(doc.as_dict())
        posted = found["invoice_docstatus"] == 1

        # a run drawn before the identity was frozen has nothing to read back, and the
        # records as they stand are the closest thing to what it was billed to
        identity = {
            field: doc.get(field)
            for field in (
                "customer_name_snapshot",
                "tax_id_snapshot",
                "billing_address_snapshot",
                "billing_contact_snapshot",
            )
        }

        if not any(identity.values()):
            identity = BillingService._billing_identity(doc.customer)

        # the terms the run was drawn under, read once and said next to it
        terms = (
            frappe.db.get_value(
                "MSP Contract",
                doc.contract,
                ["title", "billing_frequency", "billing_timing", "proration_method"],
                as_dict=True,
            )
            or {}
        ) if doc.contract else {}

        return {
            "name": doc.name,
            "customer": doc.customer,
            "billing_identity": identity,
            "contract": doc.contract,
            "contract_title": terms.get("title"),
            "billing_frequency": terms.get("billing_frequency"),
            "billing_timing": terms.get("billing_timing"),
            "proration_method": terms.get("proration_method"),
            "period_label": BillingService._period_label(doc),
            "status": doc.status,
            "docstatus": doc.docstatus,
            "billing_period_start": doc.billing_period_start,
            "billing_period_end": doc.billing_period_end,
            "cutoff_datetime": doc.cutoff_datetime,
            "currency": doc.currency,
            # the run's own frozen calculation, before taxes, exactly as it was drawn
            "total_amount": doc.total_amount,
            # the same figure pointed the way it has to be read: a credit deducts
            "signed_total_amount": money.signed(
                doc.total_amount, bool(doc.credit_note_of or doc.standalone_credit)
            ),
            # the run's calculation beside the document's own totals, on the same basis
            "reconciliation": BillingService._reconciliation(doc, found),
            "exception_count": doc.exception_count,
            "prepared_by": frappe.db.get_value("User", doc.prepared_by, "full_name")
            if doc.prepared_by
            else None,
            "approved_by": frappe.db.get_value("User", doc.approved_by, "full_name")
            if doc.approved_by
            else None,
            "approved_at": doc.approved_at,
            "sales_order": doc.sales_order,
            "sales_invoice": doc.sales_invoice,
            "invoice_status": frappe.db.get_value("Sales Invoice", doc.sales_invoice, "status")
            if doc.sales_invoice
            else None,
            "invoice_submitted": posted,
            "notification": BillingService._notification_of(doc.name),
            "invoice_docstatus": found["invoice_docstatus"],
            "accounting_state": found["accounting_state"],
            # a document somebody amended: shown so the replacement can be found, never
            # followed, because moving a run onto another document is a decision
            "invoice_amended_to": found.get("invoice_amended_to"),
            "accounting_mismatch": found["mismatch"],
            # a charge this application never raised, written down so it can be credited
            "reconstructed": bool(doc.reconstructed),
            "coverage_evidence": doc.coverage_evidence,
            "adjustment_of": doc.adjustment_of,
            "credit_note_of": doc.credit_note_of,
            # a credit that answers no charge of ours, which every screen reads as a credit
            "standalone_credit": bool(doc.standalone_credit),
            "credit_note_reason": doc.credit_note_reason,
            "disputed": bool(doc.disputed),
            "dispute_reason": doc.dispute_reason,
            "disputed_on": doc.disputed_on,
            "is_credit_note": bool(doc.credit_note_of or doc.standalone_credit),
            "lines": lines,
            "can_approve": doc.docstatus == 0 and doc.status == "Ready for Approval",
            # rebuilding the lines of a run that already carries an invoice would rewrite
            # numbers the customer has been given
            "discount_percent": flt(doc.discount_percent),
            "can_discount_lines": doc.docstatus == 0 and not doc.sales_invoice,
            "can_revalidate": doc.docstatus == 0
            and not doc.sales_invoice
            and doc.status not in ("Approved", "Invoiced", "Cancelled"),
            "can_invoice": doc.docstatus == 1
            and doc.status == "Approved"
            and not doc.sales_invoice
            and not doc.credit_note_of
            and not doc.standalone_credit,
            # a credit note stands against a posted invoice, so there is nothing to contest
            # while the invoice is still a draft
            # a recorded charge has no invoice here to be posted, and is exactly the thing
            # that has to be creditable
            "can_contest": (posted or bool(doc.reconstructed))
            and not doc.credit_note_of
            and not doc.standalone_credit,
            "can_resolve_dispute": bool(doc.disputed),
            "dispute_request": doc.dispute_request,
            # a draft and a cancelled document are both "not posted", and only one of them
            # can still be submitted or thrown away. The question is the draft, not the gap
            "can_discard_invoice": bool(doc.sales_invoice)
            and found["invoice_docstatus"] == 0,
            "can_reopen": doc.docstatus == 1
            and not doc.sales_invoice
            # nothing to reopen: it records a charge that already went out
            and not doc.reconstructed,
            # a posted run is cancellable here, and only here: the document it carries is
            # cancelled in the same operation, which is why ERPNext refuses to cancel it alone
            "can_cancel": not accounting.blocker_of(doc.as_dict(), found),
            "cancel_blocked": accounting.blocker_of(doc.as_dict(), found),
            "can_reconcile": bool(found["mismatch"]),
            "cancellation": accounting.cancellation_of(doc.name),
            "can_submit_invoice": bool(doc.sales_invoice)
            and found["invoice_docstatus"] == 0,
        }


    @staticmethod
    def _reconciliation(doc, found):
        """The run's frozen calculation beside what its document actually says.

        Two different things are compared on purpose, and only on the one basis where the
        comparison means something: the run's amount is what MSP worked out before taxes, so
        it is read against the document's net total, and the taxes and the amount owed are
        said separately rather than folded in. A figure somebody corrected by hand in ERPNext
        shows up here as a difference; it never rewrites what the run was drawn on.
        """
        if not doc.sales_invoice or found["invoice_docstatus"] is None:
            return None

        card = frappe.db.get_value(
            "Sales Invoice",
            doc.sales_invoice,
            ["currency", "net_total", "total_taxes_and_charges", "grand_total", "rounded_total",
             "disable_rounded_total", "is_return"],
            as_dict=True,
        )

        if not card:
            return None

        credit = bool(frappe.utils.cint(card.is_return))
        payable = card.rounded_total if (card.rounded_total and not card.disable_rounded_total) else card.grand_total
        run_amount = money.signed(doc.total_amount, bool(doc.credit_note_of or doc.standalone_credit))
        net_total = money.signed(card.net_total, credit)
        difference = flt(net_total - run_amount, 2)
        # a total that matches says nothing about the currency it is in, nor about which
        # lines make it up: both can be edited on the document without moving the total
        mismatch = (
            {"run": doc.currency, "invoice": card.currency}
            if doc.currency and card.currency and doc.currency != card.currency
            else None
        )
        # two amounts in two different currencies have no difference to state: the run's
        # own figure is said in its own money, and nothing is subtracted across the two
        comparable = not mismatch
        lines = BillingService._item_differences(doc, comparable=comparable)

        return {
            "currency": card.currency,
            "run_currency": doc.currency,
            "run_amount": run_amount,
            "net_total": net_total,
            "taxes": flt(card.total_taxes_and_charges, 2),
            "grand_total": money.signed(payable, credit),
            "difference": difference if comparable else None,
            "currency_mismatch": mismatch,
            "item_differences": lines,
            # the two were worked out from the same lines, so any gap is somebody's edit
            "material": (comparable and abs(difference) > 0.005)
            or bool(mismatch)
            or bool(lines),
            "basis": "Run amount and net total are both before taxes.",
        }

    @staticmethod
    def _item_differences(doc, comparable=True):
        """The lines the run worked out, beside the lines the document actually carries.

        Read per service, because that is the level the document is edited at: a quantity
        corrected on one line and another one deleted can leave the total untouched, and
        the totals above would then agree about an invoice that no longer bills what the
        run was drawn on.

        The period and the unit are read too. A line still billing the right quantity of the
        right service for another month is not the line the run drew, and no total says so.
        A document in another currency has its money left alone: only what it bills is
        compared, never what it is worth.
        """
        expected = {}
        # a credit carries its months one way and the return document carries them the
        # other, so both are read for what they bill rather than which way they point
        credit = bool(doc.credit_note_of or doc.standalone_credit)

        for (service_item, rate, discount, _period), bucket in BillingService._invoice_groups(
            doc
        ).items():
            net = flt(flt(rate, 2) * (1 - flt(discount) / 100.0), 2)
            months = flt(bucket["months"], 6)
            months = abs(months) if credit else months
            ours = expected.setdefault(service_item, {"qty": 0.0, "amount": 0.0})
            ours["qty"] += months
            ours["amount"] += abs(flt(bucket["amount"])) if credit else flt(months * net, 2)

        carried = {}
        # the period every line of this run was drawn for, written into the line itself.
        # A return says its period its own way and a charge from elsewhere says nothing of
        # ours, so neither is read for one it was never given
        covered = (
            None
            if credit or doc.reconstructed
            else f"({doc.billing_period_start} → {doc.billing_period_end})"
        )

        for row in frappe.get_all(
            "Sales Invoice Item",
            filters={"parent": doc.sales_invoice},
            fields=["item_code", "qty", "amount", "uom", "description"],
        ):
            theirs = carried.setdefault(
                row.item_code,
                {"qty": 0.0, "amount": 0.0, "period_moved": False, "unit_changed": False},
            )
            # a return is held one way up by one ERPNext and the other way up by another,
            # and what is compared here is what the line bills, not which way it points
            theirs["qty"] += abs(flt(row.qty)) if credit else flt(row.qty)
            theirs["amount"] += abs(flt(row.amount)) if credit else flt(row.amount)

            if covered and covered not in (row.description or ""):
                theirs["period_moved"] = True

            if row.uom and row.uom != BILLING_UOM:
                theirs["unit_changed"] = True

        differences = []
        empty = {"qty": 0.0, "amount": 0.0, "period_moved": False, "unit_changed": False}

        for service_item in sorted(set(expected) | set(carried)):
            ours = expected.get(service_item) or empty
            theirs = carried.get(service_item) or empty
            apart = flt(theirs["amount"] - ours["amount"], 2) if comparable else None
            moved = service_item in expected and (
                theirs["period_moved"] or theirs["unit_changed"]
            )

            if (
                (apart is None or abs(apart) <= 0.005)
                and abs(flt(theirs["qty"] - ours["qty"], 6)) <= 0.0000001
                and not moved
            ):
                continue

            differences.append(
                {
                    "service_item": service_item,
                    "item_name": ServiceDefinitionService.label_of(service_item),
                    "run_qty": flt(ours["qty"], 6),
                    "invoice_qty": flt(theirs["qty"], 6),
                    "run_amount": flt(ours["amount"], 2),
                    "invoice_amount": flt(theirs["amount"], 2),
                    # nothing is subtracted between two currencies
                    "difference": apart,
                    # the line no longer says the period the run was drawn for
                    "period_moved": bool(moved and theirs["period_moved"]),
                    # the line is no longer counted in months
                    "unit_changed": bool(moved and theirs["unit_changed"]),
                    "state": "missing"
                    if service_item not in carried
                    else "added"
                    if service_item not in expected
                    else "changed",
                }
            )

        return differences

    @staticmethod
    def _accounting_gaps(company):
        """Name every company setting a Sales Invoice needs, before ERPNext throws mid-submit."""
        needed = {
            "default_income_account": "Default Income Account",
            "round_off_account": "Round Off Account",
            "round_off_cost_center": "Round Off Cost Center",
            "default_receivable_account": "Default Receivable Account",
        }

        values = frappe.db.get_value("Company", company, list(needed), as_dict=True) or {}

        return [label for field, label in needed.items() if not values.get(field)]

    @staticmethod
    def _payment_terms_template():
        """A template ERPNext can date the invoice from, kept in step with the setting.

        Without one the due date falls back to the posting date and every invoice reads as
        overdue the day after it is issued.
        """
        from nexgen_msp.api.internal.services.settings_service import SettingsService

        days = SettingsService.payment_terms_days()
        name = f"Net {days} Days"

        if not frappe.db.exists("Payment Term", name):
            frappe.get_doc(
                {
                    "doctype": "Payment Term",
                    "payment_term_name": name,
                    "due_date_based_on": "Day(s) after invoice date",
                    "credit_days": days,
                    "invoice_portion": 100,
                }
            ).insert(ignore_permissions=True)

        if not frappe.db.exists("Payment Terms Template", name):
            frappe.get_doc(
                {
                    "doctype": "Payment Terms Template",
                    "template_name": name,
                    "terms": [{"payment_term": name, "invoice_portion": 100, "credit_days": days}],
                }
            ).insert(ignore_permissions=True)

        return name

    @staticmethod
    def submit_invoice(name=None, notify=1, recipients=None):
        """Post the invoice to the ledger. The run only becomes final once this succeeds."""
        BillingService._guard_admin()

        if not name or not frappe.db.exists("MSP Billing Run", name):
            raise NotFoundError(f"Billing Run {name} not found.", "NOT_FOUND")

        doc = frappe.get_doc("MSP Billing Run", name, for_update=True)

        if not doc.sales_invoice:
            raise ValidationError(
                f"Billing Run {name} has no invoice yet.", "INVALID_TRANSITION"
            )

        invoice = frappe.get_doc("Sales Invoice", doc.sales_invoice, for_update=True)
        # posting is authorised above, at `_guard_admin`; the invoice itself is an ERPNext
        # record no MSP role holds rights on
        invoice.flags.ignore_permissions = True

        if invoice.docstatus == 1:
            frappe.db.commit()
            return BillingService.get_run(name)
        if invoice.docstatus != 0:
            raise ValidationError(f"{invoice.name} is not a draft invoice.", "INVALID_TRANSITION")

        gaps = BillingService._accounting_gaps(invoice.company)

        if gaps:
            raise ValidationError(
                f"{invoice.company} is missing: {', '.join(gaps)}. Set them on the Company "
                "before posting invoices — where the money lands is an accounting decision.",
                "VALIDATION_ERROR",
            )

        # without this ERPNext moves the posting date to today on save, leaving the due date
        # stranded in the past and refusing the submit
        invoice.set_posting_time = 1

        # ERPNext recomputes the due date from the payment terms at validate, so setting the
        # date directly would be overwritten: the template is what actually grants the delay
        if not (invoice.get("payment_terms_template") or invoice.get("payment_schedule")
                or invoice.get("due_date")):
            invoice.payment_terms_template = BillingService._payment_terms_template()

        erpnext_bridge.submit(invoice)

        # posting it fired the document event, which is where a run becomes posted whichever
        # side posted it; saying it again here changes nothing and keeps this path honest
        accounting.mark_posted(doc.name)
        frappe.db.commit()

        # Accounting is committed. A mail failure must never turn this response into
        # a posting failure or encourage the operator to create another invoice.
        outcome = {"state": "Skipped", "to": [], "cc": [],
                   "error": "Notification was not requested.", "invoice": invoice.name}
        if frappe.utils.cint(notify):
            try:
                chosen = frappe.parse_json(recipients) if isinstance(recipients, str) else recipients
                outcome = BillingService._notify_customer(
                    doc, invoice, BillingService._invoice_groups(doc), chosen=chosen
                )
            except Exception:
                frappe.log_error(title="Posted invoice notification failed", message=frappe.get_traceback())
                outcome = {"state": "Failed", "to": [], "cc": [], "invoice": invoice.name,
                           "error": "The invoice was posted, but its notice could not be queued. "
                                    "Open the invoice to review recipients and send it again."}
        try:
            doc.add_comment("Comment", "[invoice-notice] " + html.escape(frappe.as_json(outcome)))
            frappe.db.commit()
        except Exception:
            frappe.log_error(title="Invoice notice audit failed", message=frappe.get_traceback())
            outcome["audit_error"] = "The notification outcome could not be saved."
        result = BillingService.get_run(name)
        result["notification"] = outcome
        return result

    @staticmethod
    def net_billed_periods(customer):
        """Periods this customer was really billed for, per assignment, credits netted off.

        A credit note carries negative months against the same assignment and period, so a
        period fully credited back nets to zero and stops counting as billed. Nothing needs
        to be undone: the runs themselves are the record.

        `charged_on` is the day the money was asked for, which is not the day the coverage
        reaches: a quarter posted in October covers November. A run whose document has been
        cancelled in the ledger has charged nothing, so it carries no such day.
        """
        return frappe.db.sql(
            """
            select
                brl.service_assignment,
                brl.managed_device,
                brl.client_user,
                br.billing_period_start as period_start,
                br.billing_period_end as period_end,
                max(coalesce(brl.covered_to, br.billing_period_end)) as covered_to,
                max(si.posting_date) as charged_on,
                sum(brl.billable_months) as net_months
            from `tabMSP Billing Run Line` brl
            join `tabMSP Billing Run` br on br.name = brl.parent
            left join `tabSales Invoice` si
                on si.name = br.sales_invoice and si.docstatus = 1
            where br.customer = %(customer)s and br.status = 'Invoiced'
              -- a credit of its own answers no charge of ours, so it nets nothing off one
              and ifnull(br.standalone_credit, 0) = 0
            group by brl.service_assignment, br.billing_period_start, br.billing_period_end
            having net_months > 0
            """,
            {"customer": customer},
            as_dict=True,
        )

    @staticmethod
    def _recompute_last_billed(customer):
        """Restate how far each person and each machine is billed, credits netted off.

        Called whenever an invoice or a credit note is posted, so crediting someone back
        rolls their date to the period before rather than leaving a mark that no longer
        corresponds to money owed.

        Two marks are written and they answer different questions. `covered_until` is the
        last day paid for, which is what every billing decision reads. `last_billed_on` is
        the day the invoice carrying it was posted — billed in advance, that day comes
        before the coverage it buys, and writing the coverage into both is what had a
        screen announce a billing on a day still to come.
        """
        rows = BillingService.net_billed_periods(customer)

        # the customer's own date is what it was taken on with, and nothing here may write
        # over it: `checkpoint` reads the runs for what the runs charged, so a period
        # credited back in full stops counting without the mark being touched at all

        # how far each person and each machine is billed to, credits already netted off,
        # and the day the latest of that money was asked for
        per_device = {}
        per_user = {}
        charged_device = {}
        charged_user = {}

        for row in rows:
            covered = getdate(row.covered_to or row.period_end)
            charged = getdate(row.charged_on) if row.charged_on else None

            for bucket, asked, key in (
                (per_device, charged_device, row.managed_device),
                (per_user, charged_user, row.client_user),
            ):
                if not key:
                    continue

                known = bucket.get(key)

                if not known or covered > known:
                    bucket[key] = covered

                last = asked.get(key)

                if charged and (not last or charged > last):
                    asked[key] = charged

        # everyone and every machine this customer was ever billed for is restated, not
        # only the ones still billed today: a run that was cancelled or credited back in
        # full has to roll its mark back rather than leave the last one standing
        touched = frappe.db.sql_list(
            """
            select distinct brl.managed_device
            from `tabMSP Billing Run Line` brl
            join `tabMSP Billing Run` br on br.name = brl.parent
            where br.customer = %(customer)s and brl.managed_device is not null
            """,
            {"customer": customer},
        )

        for device in touched:
            frappe.db.set_value(
                "MSP Managed Device",
                device,
                {
                    "last_billed_on": charged_device.get(device),
                    "covered_until": per_device.get(device),
                },
                update_modified=False,
            )

        billed_users = frappe.db.sql_list(
            """
            select distinct brl.client_user
            from `tabMSP Billing Run Line` brl
            join `tabMSP Billing Run` br on br.name = brl.parent
            where br.customer = %(customer)s and brl.client_user is not null
            """,
            {"customer": customer},
        )

        for user in billed_users:
            frappe.db.set_value(
                "MSP Client User",
                user,
                {"last_billed_on": charged_user.get(user), "covered_until": per_user.get(user)},
                update_modified=False,
            )

    @staticmethod
    def billing_contact_email(customer):
        """The one address an invoice notice goes to, or nothing at all.

        Holding a permission on a customer answers "who may sign in", never "who does the
        accounting". Writing to everyone who could sign in is how an invoice reached people
        it was never meant for. One contact is named on the customer, and only that contact
        is written to — their own company's contact, checked here and not merely filtered on
        a screen.
        """
        contact = frappe.db.get_value("Customer", customer, "msp_billing_contact")

        if not contact or not frappe.db.exists("Contact", contact):
            return None, f"{customer} has no billing contact: no invoice notice was sent."

        belongs = frappe.db.exists(
            "Dynamic Link",
            {
                "parenttype": "Contact",
                "parent": contact,
                "link_doctype": "Customer",
                "link_name": customer,
            },
        )

        if not belongs:
            return None, (
                f"{contact} is not a contact of {customer}: no invoice notice was sent."
            )

        email = frappe.db.get_value(
            "Contact Email", {"parent": contact, "is_primary": 1}, "email_id"
        ) or frappe.db.get_value("Contact Email", {"parent": contact}, "email_id")

        if not email:
            return None, f"{contact} has no email address: no invoice notice was sent."
        if not frappe.utils.validate_email_address(email, throw=False):
            return None, f"{contact} has no valid email address: no invoice notice was sent."
        return email.strip(), None

    @staticmethod
    def portal_accounts(customer):
        """The company's own accounts, who may be copied on an invoice notice.

        Holding a permission on a customer still does not make somebody the accounting
        contact — it only makes them somebody of that company, which is the whole test an
        address has to pass before a copy can go to it.
        """
        rows = frappe.db.sql(
            """
            select distinct up.user, u.full_name
            from `tabUser Permission` up
            join `tabUser` u on u.name = up.user
            where up.allow = 'Customer' and up.for_value = %(customer)s and u.enabled = 1
            order by u.full_name
            """,
            {"customer": customer},
            as_dict=True,
        )

        return [
            {"user": row.user, "email": row.user, "full_name": row.full_name or row.user}
            for row in rows
            if set(frappe.get_roles(row.user)).intersection(permissions.CUSTOMER_ROLES)
        ]

    @staticmethod
    def invoice_recipients(name=None):
        """Who this run's notice can go to: the named contact, and the company's accounts.

        The screen shows this list and nothing else, and the submit checks the addresses it
        is handed against this same list — a chosen address is never taken on trust.
        """
        BillingService._guard_admin()

        if not name or not frappe.db.exists("MSP Billing Run", name):
            raise NotFoundError(f"Billing Run {name} not found.", "NOT_FOUND")

        return BillingService.recipients_of(
            frappe.db.get_value("MSP Billing Run", name, "customer")
        )

    @staticmethod
    def recipients_of(customer):
        """The named contact and the company's accounts, as one choice to put on a screen."""
        from nexgen_msp.api.internal.services.customer_service import CustomerService

        named = CustomerService.billing_contact(customer)

        return {
            "customer": customer,
            "billing_contact": named,
            # the contact's own address is the notice itself, never a copy of it
            "portal_users": [
                row
                for row in BillingService.portal_accounts(customer)
                if row["email"] != named["email"]
            ],
        }

    @staticmethod
    def _chosen_recipients(customer, chosen, allow_cc=False):
        """The addresses to write to, kept to the ones this customer actually owns.

        Returns the named contact as the recipient and the rest as copies. Anything the
        screen did not offer is refused rather than quietly dropped: an invoice reaching an
        address nobody named is the fault this whole path exists to prevent.

        `allow_cc` is what #23 asks for and #21 does not: somebody sending one invoice by
        hand chooses who is copied, while the notice that follows a billing run keeps
        writing to the contact alone until that requirement is updated.
        """
        email, _refusal = BillingService.billing_contact_email(customer)
        allowed = {row["email"] for row in BillingService.portal_accounts(customer)}

        if email:
            allowed.add(email)

        wanted = [address.strip() for address in (chosen or []) if (address or "").strip()]
        stranger = next((address for address in wanted if address not in allowed), None)

        if stranger:
            raise ValidationError(
                f"{stranger} is not an address of {customer}, so no notice was sent.",
                "VALIDATION_ERROR",
            )

        to = [address for address in wanted if address == email]
        copies = [address for address in wanted if address != email]

        if not allow_cc:
            # Posting always uses the designated contact alone. A portal account and
            # the historical CC setting cannot replace that accounting designation.
            return to[:1], []
        return (to, copies) if to else (copies, [])

    @staticmethod
    def _manual_cc_enabled():
        """Whether chosen copies may actually be written to, which #21 does not yet allow."""
        return bool(
            frappe.db.get_single_value("MSP Invoice Settings", "billing_manual_cc_enabled")
        )

    @staticmethod
    def _notify_customer(doc, invoice, grouped, chosen=None):
        """Tell the customer that an invoice was issued for the period.

        The designated accounting contact is its only recipient. Manual sends are separate.
        """
        from nexgen_msp.utils import notifications

        copies = []

        if chosen is None:
            recipient, refusal = BillingService.billing_contact_email(doc.customer)
            recipients = [recipient] if recipient else []
        else:
            recipients, copies = BillingService._chosen_recipients(doc.customer, chosen)
            refusal = (
                None
                if recipients
                else f"Nobody was chosen to be told about {invoice.name}: no notice was sent."
            )

        if refusal:
            # said out loud rather than swallowed: an invoice nobody was told about is a
            # thing an administrator has to know, and there is deliberately no fallback
            frappe.log_error(title="MSP invoice notice skipped", message=refusal)
            doc.add_comment("Comment", refusal)
            return {"state": "Skipped", "invoice": invoice.name, "to": [], "cc": [], "error": refusal}

        period = BillingService._period_label(doc)
        currency = invoice.get("currency") or doc.currency or ""

        # the currency decides how many decimals the figure has, here as in the mail somebody
        # sends by hand: a 23.48 that reads 23 is not the amount the run came to
        money = lambda amount: frappe.utils.fmt_money(amount, currency=currency or None)
        rows = [
            (
                frappe.db.get_value("Item", service_item, "item_name") or service_item,
                money(bucket["amount"]),
            )
            for (service_item, _rate, _discount, _period), bucket in grouped.items()
        ]
        if invoice.get("items"):
            rows = [(item.item_name or item.item_code, money(item.amount)) for item in invoice.items]
        total = invoice.get("grand_total")
        rows.append(("Total", money(total if total is not None else doc.total_amount)))

        queued = notifications.send(
            "MSP Invoice Issued",
            recipients,
            {
                "full_name": "there",
                "customer": doc.customer,
                "invoice": invoice.name,
                "period": period,
                "summary": notifications.summary_table(rows),
                "link": notifications.portal_url("/records"),
            },
            reference_doctype="MSP Billing Run",
            reference_name=doc.name,
            cc=copies,
            occurrence=f"invoice-posted:{invoice.name}",
        )
        return {"state": "Queued" if queued else "Failed", "invoice": invoice.name,
                "to": recipients, "cc": copies, "attempt": getattr(queued, "name", None),
                "error": None if queued else "The invoice was posted, but its notice was not queued. "
                         "Open the invoice to review recipients and send it again."}

    @staticmethod
    def _notification_of(run):
        """The latest notice outcome, separate from the invoice's financial status."""
        rows = frappe.get_all("Comment", filters={
            "reference_doctype": "MSP Billing Run", "reference_name": run,
            "content": ["like", "%[invoice-notice]%"],
        }, fields=["content"], order_by="creation desc", limit_page_length=1)
        if not rows:
            return None
        try:
            outcome = frappe.parse_json(html.unescape(rows[0].content.split("[invoice-notice] ", 1)[1]))
        except (ValueError, IndexError, TypeError):
            return None
        if outcome.get("attempt"):
            queued = frappe.db.get_value("Email Queue", outcome["attempt"], ["status", "error"], as_dict=True)
            if queued:
                outcome["state"] = {"Sent": "Sent", "Error": "Failed", "Expired": "Failed"}.get(queued.status, outcome["state"])
                if outcome["state"] == "Failed":
                    outcome["error"] = queued.error or "The email queue reports a notification failure. Review the invoice and resend."
                elif outcome["state"] == "Sent":
                    outcome["error"] = None
        return outcome

    @staticmethod
    def breakdown(name=None, guard=True):
        """The supporting detail behind an invoice: a summary, then one block per service.

        This is the file the customer reconciles against — every person or machine that was
        billed, what they were billed for, and for how many months. The portal passes
        guard=False, having already checked the caller owns the run.
        """
        if guard:
            BillingService._guard_admin()

        if not name or not frappe.db.exists("MSP Billing Run", name):
            raise NotFoundError(f"Billing Run {name} not found.", "NOT_FOUND")

        doc = frappe.get_doc("MSP Billing Run", name)
        detail = BillingService.get_run(name, guard=guard)
        reference = doc.sales_invoice or doc.name

        # the customer reads this file next to their invoice, so the two must name a
        # service the same way
        labels = ServiceDefinitionService.labels_by_item(
            [line["service_item"] for line in detail["lines"]]
        )

        blocks = {}

        for line in detail["lines"]:
            if line.get("exception_code"):
                continue

            service_name = labels.get(line["service_item"], line["service_name"])

            block = blocks.setdefault(
                service_name,
                {
                    "service_name": service_name,
                    "service_item": line["service_item"],
                    "rows": [],
                    "months": 0.0,
                    "total": 0.0,
                },
            )

            block["rows"].append(
                {
                    "count": len(block["rows"]) + 1,
                    "employee_name": line.get("user_name"),
                    "email": line.get("email"),
                    "hostname": line.get("hostname"),
                    "company": doc.customer,
                    "department": line.get("department"),
                    "creation_date": line.get("effective_start_date"),
                    "reference": reference,
                    "status": line.get("operational_status"),
                    "monthly": flt(line.get("unit_rate")),
                    # the days this line was actually covered, which a month count hides
                    "covered_from": line.get("covered_from"),
                    "covered_to": line.get("covered_to"),
                    "months": flt(line.get("billable_months")),
                    "discount_percent": flt(line.get("discount_percent")),
                    "gross": flt(line.get("gross_amount")),
                    "total": flt(line.get("amount")),
                    "comments": line.get("line_comment"),
                }
            )
            block["months"] += flt(line.get("billable_months"))
            block["total"] += flt(line.get("amount"))

        summary = [
            {
                "company": doc.customer,
                "service": block["service_name"],
                "months": flt(block["months"], 2),
                "amount": flt(block["total"], 2),
            }
            for block in blocks.values()
        ]

        return {
            "run": doc.name,
            "customer": doc.customer,
            "contract": doc.contract,
            "invoice": doc.sales_invoice,
            "period_label": detail["period_label"],
            "period_start": doc.billing_period_start,
            "period_end": doc.billing_period_end,
            "currency": doc.currency,
            "summary": summary,
            "blocks": list(blocks.values()),
            "total_amount": flt(doc.total_amount, 2),
        }

    @staticmethod
    def coverage_evidence(customer=None, period_start=None, period_end=None):
        """What this application can find of a charge raised before it existed.

        A customer billed by whatever served them before arrives here with nothing: no run,
        and often no invoice in this ledger either. Crediting a period back still has to
        rest on something, so this gathers what evidence there is — runs that overlap, the
        customer's own posted invoices around those dates — and shows what the period would
        have held, so the person recording it is deciding from facts rather than memory.
        """
        BillingService._guard_admin()

        if not customer or not frappe.db.exists("Customer", customer):
            raise NotFoundError(f"Customer {customer} not found.", "NOT_FOUND")

        if not period_start or not period_end:
            raise ValidationError("Give the period that was invoiced.", "VALIDATION_ERROR")

        if getdate(period_start) > getdate(period_end):
            raise ValidationError(
                f"{period_start} is after {period_end}: that is not a period.",
                "VALIDATION_ERROR",
            )

        runs = frappe.db.sql(
            """
            select name, contract, status, billing_period_start, billing_period_end,
                   total_amount, sales_invoice, reconstructed
            from `tabMSP Billing Run`
            where customer = %(customer)s and docstatus != 2
              and billing_period_start <= %(end)s and billing_period_end >= %(start)s
            order by billing_period_start
            """,
            {"customer": customer, "start": period_start, "end": period_end},
            as_dict=True,
        )

        # an invoice is rarely dated inside the period it covers, so the window is widened
        # rather than missing the one piece of evidence there is
        invoices = frappe.db.sql(
            """
            select name, posting_date, currency, grand_total
            from `tabSales Invoice`
            where customer = %(customer)s and docstatus = 1 and ifnull(is_return, 0) = 0
              and posting_date between %(from)s and %(to)s
            order by posting_date
            """,
            {
                "customer": customer,
                "from": add_days(getdate(period_start), -90),
                "to": add_days(getdate(period_end), 90),
            },
            as_dict=True,
        )

        return {
            "customer": customer,
            "period_start": getdate(period_start),
            "period_end": getdate(period_end),
            "runs": runs,
            "invoices": invoices,
            "contracts": frappe.db.sql(
                """
                select name, title, billing_frequency, billing_timing,
                       proration_method, start_date, end_date
                from `tabMSP Contract`
                where customer = %(customer)s and docstatus != 2
                order by start_date desc
                """,
                {"customer": customer},
                as_dict=True,
            ),
        }

    @staticmethod
    def _charged_on(contract, period_start, period_end, invoice_date=None):
        """The day the original charge went out, which is what it could know about.

        Whoever holds the document knows that day and says so. Without it the terms are
        all there is to go on — billed in advance a period is charged at its start, billed
        in arrears at its end — and that guess is a week or two out on a real invoice,
        which is enough to put a service on a charge it was never on.
        """
        if invoice_date:
            return getdate(invoice_date)

        timing = frappe.db.get_value("MSP Contract", contract, "billing_timing")

        return getdate(period_start) if timing == "In Advance" else getdate(period_end)

    @staticmethod
    def coverage_preview(
        contract=None, period_start=None, period_end=None, invoice_date=None
    ):
        """What that period would have held, line by line, under this contract's terms.

        A proposal, and nothing more: these are the services this application believes were
        running, priced as they stand here. Whether each of them was really on the document
        somebody holds is a question only that document answers, which is why recording the
        coverage asks for the lines to be attested one by one.
        """
        BillingService._guard_admin()

        if not contract or not frappe.db.exists("MSP Contract", contract):
            raise NotFoundError(f"Contract {contract} not found.", "NOT_FOUND")

        as_known_on = BillingService._charged_on(
            contract, period_start, period_end, invoice_date
        )
        lines, terms = BillingService.build_lines(
            contract, period_start, period_end, ignore_coverage=True, as_known_on=as_known_on
        )

        return {
            "contract": contract,
            "customer": terms["customer"],
            "currency": terms["currency"],
            "period_start": getdate(period_start),
            "period_end": getdate(period_end),
            "as_known_on": as_known_on,
            "lines": lines,
            "total_amount": flt(
                sum(flt(line["amount"]) for line in lines if not line["exception_code"]), 2
            ),
        }

    @staticmethod
    def record_past_coverage(
        contract=None,
        period_start=None,
        period_end=None,
        statement=None,
        sales_invoice=None,
        invoice_date=None,
        attested=None,
    ):
        """Write down a charge this application never raised, so it can be reasoned about.

        The result is an ordinary run marked as a reconstruction: it carries the lines of
        that period, who recorded it and on what evidence, and it raises no invoice of its
        own — the charge already happened. From there everything else works unchanged, from
        the coverage a later run respects to the credit an early termination earns.

        What it carries is not what this application guesses: it is what somebody read on
        the original document and attested, line by line. The guess is offered by
        `coverage_preview`; this writes down the lines named in `attested` and no others,
        on the day `invoice_date` says the charge went out. A credit later leans on this
        record, so a line nobody checked has no business being on it.
        """
        BillingService._guard_admin()

        if not contract or not frappe.db.exists("MSP Contract", contract):
            raise NotFoundError(f"Contract {contract} not found.", "NOT_FOUND")

        if not statement or not str(statement).strip():
            raise ValidationError(
                "Say what this records and where the original charge came from — a "
                "coverage nobody can trace back cannot justify a credit later.",
                "VALIDATION_ERROR",
            )

        if not period_start or not period_end or getdate(period_start) > getdate(period_end):
            raise ValidationError(
                "Give the period that was invoiced, earliest day first.", "VALIDATION_ERROR"
            )

        if not invoice_date:
            raise ValidationError(
                "Give the date the original charge went out. Everything this records is "
                "read as it stood on that day, and a date guessed from the period puts "
                "services on a charge they were never on.",
                "VALIDATION_ERROR",
            )

        charged_on = getdate(invoice_date)

        if charged_on > getdate():
            raise ValidationError(
                f"{charged_on} has not happened yet.", "VALIDATION_ERROR"
            )

        if charged_on < getdate(period_start):
            raise ValidationError(
                f"A charge for {period_start} to {period_end} cannot have been issued on "
                f"{charged_on}, before the period it covers opens.",
                "VALIDATION_ERROR",
            )

        named = BillingService._attested_lines(attested)

        customer = frappe.db.get_value("MSP Contract", contract, "customer")
        clash = frappe.db.sql_list(
            """
            select name from `tabMSP Billing Run`
            where customer = %(customer)s and docstatus != 2 and ifnull(credit_note_of, '') = ''
              and ifnull(standalone_credit, 0) = 0
              and billing_period_start <= %(end)s and billing_period_end >= %(start)s
            """,
            {"customer": customer, "start": period_start, "end": period_end},
        )

        if clash:
            raise ValidationError(
                f"{', '.join(clash)} already covers part of {period_start} to {period_end}. "
                "A period cannot be recorded as charged twice.",
                "VALIDATION_ERROR",
            )

        if sales_invoice:
            held = frappe.db.get_value(
                "Sales Invoice", sales_invoice, ["customer", "docstatus"], as_dict=True
            )

            if not held or held.customer != customer or held.docstatus != 1:
                raise ValidationError(
                    f"{sales_invoice} is not a posted invoice of {customer}.",
                    "VALIDATION_ERROR",
                )

        lines, terms = BillingService.build_lines(
            contract,
            period_start,
            period_end,
            ignore_coverage=True,
            as_known_on=charged_on,
        )
        proposed = [line for line in lines if not line["exception_code"]]

        if not proposed:
            raise ValidationError(
                f"Nothing was running for {customer} between {period_start} and "
                f"{period_end}, so there is nothing that charge could have covered.",
                "VALIDATION_ERROR",
            )

        offered = {line["service_assignment"] for line in proposed}
        unknown = sorted(named - offered)

        if unknown:
            raise ValidationError(
                f"{', '.join(unknown[:3])} is not among the services this period could "
                "have charged. Read the proposal again before attesting it.",
                "VALIDATION_ERROR",
            )

        charged = [line for line in proposed if line["service_assignment"] in named]
        dropped = [line for line in proposed if line["service_assignment"] not in named]
        total = flt(sum(flt(line["amount"]) for line in charged), 2)

        if not charged:
            raise ValidationError(
                "Attest the lines that are really on the original document: a coverage "
                "recorded without them proves nothing a credit can lean on.",
                "VALIDATION_ERROR",
            )

        # a reconstruction may not claim more than the document it stands for
        if sales_invoice:
            net = flt(frappe.db.get_value("Sales Invoice", sales_invoice, "net_total"), 2)

            if net and total > net + 0.01:
                raise ValidationError(
                    f"The {len(charged)} line(s) attested come to {total}, more than the "
                    f"{net} {sales_invoice} was issued for. Check the lines, the rates and "
                    "the quantities against it.",
                    "VALIDATION_ERROR",
                )

        doc = frappe.get_doc(
            {
                "doctype": "MSP Billing Run",
                "customer": customer,
                "contract": contract,
                "billing_period_start": period_start,
                "billing_period_end": period_end,
                "cutoff_datetime": frappe.utils.now(),
                "currency": terms["currency"],
                "status": "Validating",
                "generation_version": "1",
                "prepared_by": frappe.session.user,
                "reconstructed": 1,
                "coverage_evidence": BillingService._coverage_statement(
                    statement, charged_on, charged, dropped, sales_invoice
                ),
                "sales_invoice": sales_invoice or None,
                **BillingService._billing_identity(customer),
                "lines": [
                    {k: v for k, v in line.items() if k not in DISPLAY_ONLY} for line in charged
                ],
            }
        ).insert(ignore_permissions=True)

        doc.save(ignore_permissions=True)
        erpnext_bridge.submit(doc)
        # recorded, not raised: submitting stamps it Approved like any run, but this one
        # stands for a charge that already went out
        doc.db_set("status", "Invoiced")
        BillingService._recompute_last_billed(customer)
        doc.add_comment(
            "Comment",
            f"Recorded as already charged on {charged_on} for {period_start} to "
            f"{period_end}"
            f"{f' against {sales_invoice}' if sales_invoice else ' outside this application'}"
            f", by {frappe.session.user}. {len(charged)} line(s) attested, "
            f"{len(dropped)} left off. {str(statement).strip()}",
        )
        frappe.db.commit()

        return BillingService.get_run(doc.name)

    @staticmethod
    def _attested_lines(attested):
        """The services somebody says are really on the original document.

        Nothing is assumed from silence: an empty list is refused rather than taken to
        mean every line this application happened to propose.
        """
        named = frappe.parse_json(attested) if isinstance(attested, str) else attested

        if not named:
            raise ValidationError(
                "Say which lines you have checked against the original document. This "
                "record is what a credit will later stand on, and a line nobody read "
                "there cannot be part of it.",
                "VALIDATION_ERROR",
            )

        read = set()

        for entry in named:
            name = entry.get("service_assignment") if isinstance(entry, dict) else entry

            if name:
                read.add(name)

        if not read:
            raise ValidationError(
                "None of the attested lines names a service assignment.",
                "VALIDATION_ERROR",
            )

        return read

    @staticmethod
    def _coverage_statement(statement, charged_on, charged, dropped, sales_invoice):
        """What this record says about itself: the words, the date, and what was left off."""
        said = [
            str(statement).strip(),
            f"Charge issued on {charged_on}"
            + (f" as {sales_invoice}." if sales_invoice else " outside this application."),
            f"{len(charged)} line(s) attested against the original document.",
        ]

        if dropped:
            said.append(
                f"{len(dropped)} line(s) this application proposed were not on it: "
                + ", ".join(
                    sorted(
                        line.get("user_name") or line.get("hostname") or line["service_item"]
                        for line in dropped
                    )[:10]
                )
                + "."
            )

        return " ".join(said)

    @staticmethod
    def creditable_lines(name=None):
        """The lines of an issued invoice that could still be credited back."""
        BillingService._guard_admin()

        detail = BillingService.get_run(name)

        if not detail["sales_invoice"] and not detail["reconstructed"]:
            raise ValidationError(
                f"Billing Run {name} has no invoice to contest.", "INVALID_TRANSITION"
            )

        # what has already been given back, and over which days. A charge can carry the
        # same assignment twice — two rates over two stretches of the period — so months
        # are attributed to the stretch they were credited over, never to the assignment
        # as a whole, or one line's credit would eat another line's entitlement.
        credited = frappe.db.sql(
            """
            select brl.service_assignment, brl.billable_months as months, brl.amount,
                   brl.covered_from, brl.covered_to, brl.billable_segments_json
            from `tabMSP Billing Run Line` brl
            join `tabMSP Billing Run` br on br.name = brl.parent
            where br.credit_note_of = %(run)s and br.docstatus != 2
            for update
            """,
            {"run": name},
            as_dict=True,
        )

        given = {}

        for row in credited:
            given.setdefault(row.service_assignment, []).append(
                {
                    "months": flt(row.months), "amount": flt(row.amount),
                    "source_line": BillingService._credit_source(row),
                    "stretches": BillingService._billed_stretches(row),
                }
            )

        # a run of several hundred lines used to ask for each end date on its own
        held = [line["service_assignment"] for line in detail["lines"] if line.get("service_assignment")]
        ends = {
            row.name: row.effective_end_date
            for row in frappe.get_all(
                "MSP Service Assignment",
                filters={"name": ("in", held or [""])},
                fields=["name", "effective_end_date"],
            )
        }
        # the pauses recorded against those same services, read once for the whole run:
        # a pause written after the invoice went out leaves days paid for and not served
        pauses = {}

        for row in frappe.get_all(
            "MSP Service Suspension",
            filters={"parenttype": "MSP Service Assignment", "parent": ("in", held or [""])},
            fields=["parent", "suspended_on", "resumed_on"],
            order_by="parent asc, suspended_on asc",
        ):
            pauses.setdefault(row.parent, []).append(row)

        rows = []
        # the terms the run was drawn under: a credit is cut the same way the charge was,
        # and each line carries the convention it was actually priced with — a contract
        # changed since must not reshape a credit on days already invoiced
        method = (
            next(
                (line["proration_method"] for line in detail["lines"] if line.get("proration_method")),
                None,
            )
            or frappe.db.get_value("MSP Contract", detail["contract"], "proration_method")
            or "None"
        )
        advance = (
            frappe.db.get_value("MSP Contract", detail["contract"], "billing_timing")
            == "In Advance"
        )
        # the list and the money this run was drawn in, so a replacement period is priced
        # the way a charge of it would be. Read light rather than through `_terms`, which
        # refuses a contract that has since been closed — and an old invoice still has to
        # be creditable after its contract ends
        governing = frappe.db.get_value(
            "MSP Contract",
            detail["contract"],
            ["customer", "price_list", "currency"],
            as_dict=True,
        ) or {}

        for line in detail["lines"]:
            if line.get("exception_code"):
                continue

            billed = flt(line["billable_months"])
            # the credits that fall inside the days this very line was billed over
            mine = BillingService._billed_stretches(line)
            touching = [
                entry
                for entry in given.get(line["service_assignment"], [])
                if (entry["source_line"] == line.get("line") if entry["source_line"] else
                    not entry["stretches"] or coverage_intervals.intersect(entry["stretches"], mine))
            ]
            done = abs(sum(entry["months"] for entry in touching))
            # the days of this line that have already gone back, so nothing proposes them
            mine_credited = coverage_intervals.merge(
                [
                    stretch
                    for entry in touching
                    for stretch in coverage_intervals.intersect(entry["stretches"], mine)
                ]
            )
            remaining = max(flt(billed - done, 6), 0)

            undated = abs(sum(entry["months"] for entry in touching if not entry["stretches"]))
            owed_back = BillingService._unused_after_billing(
                line, detail["billing_period_start"], detail["billing_period_end"], method,
                remaining + undated, ends, mine_credited, pauses,
                governing.get("customer") or detail.get("customer"), governing,
            ) if advance else None
            # A monetary credit without dates has already consumed quantity on this
            # source line. It cannot leave the same unused quantity proposed forever.
            if owed_back and undated:
                owed_back["months"] = min(max(flt(owed_back["months"] - undated, 6), 0), remaining)
                components = owed_back.get("components") or []
                weight = sum(part["months"] for part in components)
                left = owed_back["months"]
                for index, part in enumerate(components):
                    part["months"] = left if index == len(components) - 1 else flt(
                        owed_back["months"] * part["months"] / weight, 6
                    ) if weight else 0
                    left = flt(left - part["months"], 6)
                if not owed_back["months"]:
                    owed_back = None
            rows.append(
                {
                    **line,
                    "credited_months": done,
                    "remaining_months": remaining,
                    "remaining_amount": max(flt(abs(flt(line.get("amount"))) -
                        abs(sum(entry["amount"] for entry in touching)), 2), 0),
                    # billed ahead of being served, and the service stopped in between:
                    # what is owed back is proposed, never applied on its own
                    "owed_back": owed_back,
                }
            )

        return {
            "run": detail["name"],
            "customer": detail["customer"],
            "invoice": detail["sales_invoice"],
            "invoice_submitted": detail["invoice_submitted"],
            "reconstructed": detail["reconstructed"],
            "coverage_evidence": detail["coverage_evidence"],
            "period_label": detail["period_label"],
            "period_start": detail["billing_period_start"],
            "period_end": detail["billing_period_end"],
            "proration_method": method,
            "billed_in_advance": advance,
            "lines": rows,
            "currency": detail["currency"],
            # how much of this run stopped being served before the period it was paid for
            "owed_back_months": flt(
                sum(row["owed_back"]["months"] for row in rows if row.get("owed_back")), 6
            ),
        }

    @staticmethod
    def create_credit_note(
        name=None, lines=None, reason=None, dry_run=False, only_unserved=True
    ):
        """Credit part of an issued invoice back, as a return against the original.

        Contesting a line does not rewrite history: the original invoice stands and a
        separate credit note carries the negative months, exactly as the printed
        breakdown has always shown a correction.
        """
        BillingService._guard_admin()

        reason = str(reason or "").strip()

        # two people crediting the same charge at the same moment would each read the
        # entitlement as it stood before the other wrote: the charge is held first, so
        # everything below — months left, days already given back — is read under the lock
        if name and frappe.db.exists("MSP Billing Run", name):
            frappe.db.sql(
                "select name from `tabMSP Billing Run` where name = %(run)s for update",
                {"run": name},
            )

        source = BillingService.creditable_lines(name)

        # a recorded charge has no invoice here to be a draft of; anything else must be
        # posted before it can be given back
        if source["invoice"] and not source["invoice_submitted"]:
            raise ValidationError(
                f"{source['invoice']} is still a draft. Post it before crediting it back — "
                "a return can only stand against a posted invoice.",
                "INVALID_TRANSITION",
            )

        lines = frappe.parse_json(lines) if isinstance(lines, str) else lines
        method = source["proration_method"]
        wanted = {}
        # a line can be owed back in pieces worth different amounts a day — three units over
        # one stretch, five over the next. Kept apart, because one total over the merged
        # dates is an average, and an average of two different prices is right for neither
        parts = {}
        windows = {}
        # the exact stretches each credit covers: two stretches with a hole between them
        # must not read later as one unbroken period given back
        segments = {}

        # the stretches already given back on this invoice, so the same days cannot be
        # returned a second time under a different note
        credited_rows = frappe.db.sql(
            """
            select brl.service_assignment, brl.covered_from, brl.covered_to,
                   brl.billable_segments_json
            from `tabMSP Billing Run Line` brl
            join `tabMSP Billing Run` br on br.name = brl.parent
            where br.credit_note_of = %(run)s and br.docstatus != 2
              and brl.covered_from is not null and brl.covered_to is not null
            """,
            {"run": name},
            as_dict=True,
        )
        # a note written over two stretches with a hole between them gave back neither the
        # hole nor any right to it: the days are read as they were written, not end to end
        given_back = {}

        for row in credited_rows:
            given_back.setdefault(row.service_assignment, []).extend(
                BillingService._billed_stretches(row)
            )

        for row in lines or []:
            # a credit is asked for either as a number of months or as the stretch that was
            # not served — a date is what an operator actually knows, and the conversion
            # belongs here rather than in their head
            if row.get("from") and row.get("to"):
                if getdate(row["from"]) > getdate(row["to"]):
                    raise ValidationError(
                        f"{row['from']} is after {row['to']}: that is not a period.",
                        "VALIDATION_ERROR",
                    )

                outside = getdate(row["from"]) < getdate(source["period_start"]) or getdate(
                    row["to"]
                ) > getdate(source["period_end"])

                if outside:
                    raise ValidationError(
                        f"{row['from']} to {row['to']} falls outside "
                        f"{source['period_start']} to {source['period_end']}, which is what "
                        "this invoice covers. A credit cannot give back what was never billed.",
                        "VALIDATION_ERROR",
                    )

                clash = next(
                    (
                        done
                        for done in given_back.get(row["service_assignment"], [])
                        if done[0] <= getdate(row["to"]) and done[1] >= getdate(row["from"])
                    ),
                    None,
                )

                if clash:
                    raise ValidationError(
                        f"{clash[0]} to {clash[1]} was already credited back on this "
                        "invoice. The same days cannot be given back twice.",
                        "VALIDATION_ERROR",
                    )

                candidates = [
                    line
                    for line in source["lines"]
                    if line["service_assignment"] == row["service_assignment"]
                    and (not row.get("line") or line.get("line") == row["line"])
                ]

                if not candidates:
                    raise ValidationError(
                        f"{row['service_assignment']} is not on {name}: it cannot be "
                        "credited against a charge it was never part of.",
                        "VALIDATION_ERROR",
                    )

                # a charge can carry the same assignment twice — two rates over two
                # stretches of the same period. The days asked for are cut across the
                # lines that really billed them, each at its own rate, rather than
                # answered by whichever line was read first, or refused outright.
                asked_span = coverage_intervals.span(row["from"], row["to"])
                shared = [
                    (
                        line,
                        coverage_intervals.intersect(
                            asked_span, BillingService._billed_stretches(line)
                        ),
                    )
                    for line in candidates
                ]
                shared = [(line, days) for line, days in shared if days]

                if not shared:
                    bounds = candidates[0]

                    raise ValidationError(
                        f"{row['from']} to {row['to']} was not billed on this line: it "
                        f"covers {bounds.get('covered_from')} to {bounds.get('covered_to')}.",
                        "VALIDATION_ERROR",
                    )

                for billed, asked_for in shared:
                    # a termination credit answers days nobody was served, and is cut to
                    # them. A dispute settled by hand answers days that were served — a
                    # correction somebody decided — and is held to the entitlement of the
                    # line instead: billed days, not already credited, within its months.
                    owed = billed.get("owed_back")

                    if only_unserved and not owed:
                        raise ValidationError(
                            f"{billed.get('user_name') or billed['service_name']} served "
                            f"every day it was billed for over {row['from']} to "
                            f"{row['to']}. A credit on days that were served is a "
                            "decision somebody makes, not one this detects.",
                            "VALIDATION_ERROR",
                        )

                    if not only_unserved:
                        owed = None

                    if owed:
                        unserved = [
                            (getdate(part["from"]), getdate(part["to"]))
                            for part in owed.get("segments")
                            or [{"from": owed["unused_from"], "to": owed["unused_to"]}]
                        ]
                        asked_for = coverage_intervals.intersect(asked_for, unserved)

                        if not asked_for:
                            raise ValidationError(
                                f"{row['from']} to {row['to']} was served in full: that "
                                f"line was only not served from {owed['unused_from']} to "
                                f"{owed['unused_to']}.",
                                "VALIDATION_ERROR",
                            )

                    key = billed.get("line") or row["service_assignment"]
                    # a line can be asked for twice — the days left either side of what was
                    # already given back — so each stretch is added to what this line is
                    # owed rather than replacing it
                    held = coverage_intervals.merge(
                        [
                            (getdate(part["from"]), getdate(part["to"]))
                            for part in segments.get(key, [])
                        ]
                        + list(asked_for)
                    )
                    segments[key] = [
                        {"from": str(first), "to": str(last)} for first, last in held
                    ]
                    windows[key] = (
                        str(min(first for first, _last in held)),
                        str(max(last for _first, last in held)),
                    )
                    wanted[key] = flt(BillingService._unused_share(method, held), 3)
            else:
                # asked for in months rather than days: it answers the line named, or the
                # only line that assignment has on this charge
                months_of = [
                    line
                    for line in source["lines"]
                    if line["service_assignment"] == row["service_assignment"]
                    and (not row.get("line") or line.get("line") == row["line"])
                ]

                if len(months_of) > 1:
                    raise ValidationError(
                        f"{row['service_assignment']} was billed more than once on this "
                        "charge. Name the billed line to credit, or give the days.",
                        "VALIDATION_ERROR",
                    )

                if not months_of:
                    raise ValidationError(
                        f"{row['service_assignment']} is not on {name}.", "VALIDATION_ERROR"
                    )

                key = months_of[0].get("line") or row["service_assignment"]
                requested_months = flt(row.get("months"))
                if not math.isfinite(requested_months) or requested_months < 0:
                    raise ValidationError("Credit months must be positive and finite.", "VALIDATION_ERROR")
                wanted[key] = flt(wanted.get(key) or 0) + requested_months

                # asked for in months because the money is a part of what those days cost,
                # not all of it — but the days themselves still belong on the credit. Without
                # them nothing downstream can tell which coverage was returned, and the next
                # run would read the whole of it as still paid for
                mine, window = [], (None, None)
                if row.get("segments"):
                    if requested_months <= 0:
                        raise ValidationError("Every dated credit piece must have positive months.", "VALIDATION_ERROR")
                    held = coverage_intervals.merge(
                        [
                            (getdate(part["from"]), getdate(part["to"]))
                            for part in row["segments"]
                        ]
                    )
                    mine = [{"from": str(first), "to": str(last)} for first, last in held]
                    window = (
                        str(min(first for first, _last in held)),
                        str(max(last for _first, last in held)),
                    )
                    segments[key] = mine
                    windows[key] = window
                # Keep undated pieces too: a selection containing both kinds must not
                # silently discard the undated part when the dated pieces are written.
                if requested_months > 0:
                    parts.setdefault(key, []).append(
                        {
                            "months": requested_months,
                            "window": window,
                            "segments": mine,
                        }
                    )

        if not wanted:
            raise ValidationError("Select at least one line to credit.", "VALIDATION_ERROR")

        chosen = []

        for line in source["lines"]:
            key = line.get("line") if line.get("line") in wanted else line["service_assignment"]

            if key not in wanted:
                continue

            asked = flt(wanted[key] or line["remaining_months"], 6)

            if not math.isfinite(asked):
                raise ValidationError("Credit months must be a finite number.", "VALIDATION_ERROR")
            if asked <= 0:
                continue

            if asked > line["remaining_months"] + 0.0000001:
                raise ValidationError(
                    f"{line['user_name'] or line['service_name']} was billed "
                    f"{line['remaining_months']} month(s) that are still creditable, "
                    f"not {asked}.",
                    "VALIDATION_ERROR",
                )

            # what is still owed back on this line, read again under the lock. Months left
            # to credit is not the same question: after three units of eight have been
            # given back there are still months on the line, and asking for the same three
            # units a second time would pass that test and pay them twice. A dispute the
            # operator composes themselves is their own judgement and is not held to this
            if frappe.utils.cint(only_unserved):
                owed = line.get("owed_back") or {}
                still = flt(owed.get("months"))

                if not owed or still <= 0:
                    raise ValidationError(
                        f"{line['user_name'] or line['service_name']} is not owed anything "
                        "back on this charge. Anything further is a dispute, and is raised "
                        "as one.",
                        "VALIDATION_ERROR",
                    )

                if asked > still + 0.000001:
                    raise ValidationError(
                        f"{line['user_name'] or line['service_name']} is owed {still} "
                        f"month(s) back on this charge, not {asked}.",
                        "VALIDATION_ERROR",
                    )

            pieces = parts.get(key)

            if pieces:
                for piece in pieces:
                    if not math.isfinite(flt(piece["months"])) or flt(piece["months"]) <= 0:
                        raise ValidationError("Every credit piece must have positive, finite months.", "VALIDATION_ERROR")
                    chosen.append(
                        (line, flt(piece["months"]), key, piece["window"], piece["segments"])
                    )
            else:
                chosen.append(
                    (line, asked, key, windows.get(key, (None, None)), segments.get(key, []))
                )

        if not chosen:
            raise ValidationError("Nothing left to credit on these lines.", "VALIDATION_ERROR")

        # Allocate once against each original line, including amounts returned on
        # earlier notes. Rounding every selected piece separately can overpay a full
        # return or lose its final cent. Preview and persisted rows use this same list.
        allocated = []
        taken = {}
        for line, months, key, window, mine in chosen:
            original = abs(flt(line.get("amount")))
            original_months = flt(line["billable_months"])
            remaining = flt(line.get("remaining_amount", original))
            remaining_months = flt(line["remaining_months"])
            previous_months, previous_amount = taken.get(key, (0.0, 0.0))
            selected_months = flt(previous_months + months, 6)
            if abs(selected_months - remaining_months) < 0.0000001:
                target = remaining
            else:
                returned_months = max(original_months - remaining_months, 0)
                returned_amount = max(original - remaining, 0)
                cumulative = (original * (returned_months + selected_months) / original_months
                              if original_months else 0)
                target = min(max(flt(cumulative, 2) - returned_amount, 0), remaining)
            amount = flt(min(max(target - previous_amount, 0), max(remaining - previous_amount, 0)), 2)
            taken[key] = (selected_months, flt(previous_amount + amount, 2))
            allocated.append((line, months, key, window, mine, -amount))

        # what the credit comes to, read the same way whether it is shown or written: a
        # preview that computes it differently is a preview of something else
        if frappe.utils.cint(dry_run):
            return {
                "run": name,
                "currency": source["currency"],
                "lines": [
                    {
                        "service_assignment": line["service_assignment"],
                        "service_name": line["service_name"],
                        "user_name": line.get("user_name"),
                        "covered_from": window[0],
                        "covered_to": window[1],
                        "billable_segments_json": frappe.as_json(mine)
                        if mine
                        else None,
                        "months": flt(-months, 6),
                        "unit_rate": line["unit_rate"],
                        "discount_percent": flt(line.get("discount_percent")),
                        "amount": amount,
                    }
                    for line, months, key, window, mine, amount in allocated
                ],
                "total": flt(
                    sum(amount for _line, _months, _key, _w, _m, amount in allocated), 2
                ),
            }

        # a credit note still has to read as something a year from now. Said nothing, it
        # says what it did: the days nobody was served, which is what it is made of.
        if not reason:
            stretches = [
                (str(start), str(stop)) for start, stop in windows.values() if start and stop
            ]
            reason = (
                f"Days not served, {min(start for start, _ in stretches)} to "
                f"{max(stop for _, stop in stretches)}."
                if stretches
                else f"Credit against {source['period_label']}."
            )

        run = frappe.get_doc("MSP Billing Run", name)

        note = frappe.get_doc(
            {
                "doctype": "MSP Billing Run",
                "customer": run.customer,
                "contract": run.contract,
                "billing_period_start": run.billing_period_start,
                "billing_period_end": run.billing_period_end,
                "cutoff_datetime": frappe.utils.now(),
                "currency": run.currency,
                "status": "Validating",
                "credit_note_of": run.name,
                "credit_note_reason": reason,
                "generation_version": "1",
                "prepared_by": frappe.session.user,
                # a credit note stands against one invoice, and is billed to whoever that
                # invoice was billed to, not to whoever the company has since become
                **{
                    field: run.get(field)
                    for field in (
                        "customer_name_snapshot",
                        "tax_id_snapshot",
                        "billing_address_snapshot",
                        "billing_contact_snapshot",
                    )
                },
                "lines": [
                    {
                        "service_assignment": line["service_assignment"],
                        "service_item": line["service_item"],
                        "assignment_scope": line["assignment_scope"],
                        "client_user": line["client_user"],
                        "managed_device": line.get("managed_device"),
                        "quantity": line["quantity"],
                        "billable_days": line["billable_days"],
                        "period_days": line["period_days"],
                        # the stretch given back, when one was named: what makes a second
                        # note over the same days refusable rather than merely unlikely
                        "covered_from": window[0],
                        "covered_to": window[1],
                        # the stretches actually given back: two of them with a hole between
                        # must never read later as one unbroken period credited
                        "billable_segments_json": frappe.as_json(BillingService._credit_segments(line, months, mine)),
                        "billable_months": -months,
                        "unit_rate": line["unit_rate"],
                        "price_source": line["price_source"],
                        "proration_method": line["proration_method"],
                        # a credit gives back what was taken: the discount the original
                        # line carried goes back with it, or the return pays more than the
                        # invoice ever charged
                        "gross_amount": flt(
                            -months * flt(line["unit_rate"]) * flt(line["quantity"]), 2
                        ),
                        "discount_percent": flt(line.get("discount_percent")),
                        "discount_source": line.get("discount_source"),
                        "amount": amount,
                        "line_comment": reason,
                    }
                    for line, months, key, window, mine, amount in allocated
                ],
            }
        ).insert(ignore_permissions=True)

        note.save(ignore_permissions=True)
        erpnext_bridge.submit(note)

        BillingService._issue_credit_note(note)
        frappe.db.commit()

        return BillingService.get_run(note.name)

    @staticmethod
    def create_standalone_credit(
        contract=None,
        period_start=None,
        period_end=None,
        lines=None,
        reason=None,
        dry_run=False,
    ):
        """Give money back when nothing on file says what was charged.

        A customer can be owed something this application never invoiced — a gesture, a
        period billed by whatever served them before, an agreement reached outside it. The
        operator says which service, over which days, and why; the days are priced at the
        service's own rate. There is nothing to check it against, so the reason is what
        this record is made of, and the note stands on its own rather than as a return.
        """
        BillingService._guard_admin()

        reason = str(reason or "").strip()

        if not reason and not frappe.utils.cint(dry_run):
            raise ValidationError(
                "Say why this is being given back. Nothing on file explains a credit that "
                "answers no charge of ours.",
                "VALIDATION_ERROR",
            )

        asked = frappe.parse_json(lines) if isinstance(lines, str) else lines

        if not asked:
            raise ValidationError("Select at least one line to credit.", "VALIDATION_ERROR")

        terms = frappe.db.get_value(
            "MSP Contract",
            contract,
            ["customer", "currency", "proration_method"],
            as_dict=True,
        )

        if not terms:
            raise NotFoundError(f"Contract {contract} not found.", "NOT_FOUND")

        window_start = getdate(period_start)
        window_end = getdate(period_end)
        method = terms.proration_method
        drawn = []

        for row in asked:
            assignment = row.get("service_assignment") or row.get("id")
            first = getdate(row.get("from") or period_start)
            last = getdate(row.get("to") or period_end)

            if first > last:
                raise ValidationError(
                    f"{first} to {last} runs backwards.", "VALIDATION_ERROR"
                )

            if first < window_start or last > window_end:
                raise ValidationError(
                    f"{first} to {last} falls outside {period_start} to {period_end}.",
                    "VALIDATION_ERROR",
                )

            held = frappe.db.get_value(
                "MSP Service Assignment",
                assignment,
                [
                    "name",
                    "customer",
                    "service_item",
                    "assignment_scope",
                    "client_user",
                    "managed_device",
                    "quantity",
                ],
                as_dict=True,
            )

            if not held or held.customer != terms.customer:
                raise ValidationError(
                    f"{assignment} is not a service of {terms.customer}.", "VALIDATION_ERROR"
                )

            priced = ContractService.current_rate(terms.customer, held.service_item, first)
            rate = flt(priced.price_list_rate) if priced else 0.0

            if not rate:
                raise ValidationError(
                    f"{held.service_item} has no rate on {first}, so there is no amount to "
                    "give back.",
                    "VALIDATION_ERROR",
                )

            months = flt(BillingService._unused_share(method, [(first, last)]), 3)
            quantity = flt(held.quantity or 1)
            drawn.append(
                {
                    "service_assignment": held.name,
                    "service_item": held.service_item,
                    "assignment_scope": held.assignment_scope,
                    "client_user": held.client_user,
                    "managed_device": held.managed_device,
                    "quantity": quantity,
                    "billable_days": (last - first).days + 1,
                    "period_days": BillingService._period_days(window_start, window_end),
                    "covered_from": first,
                    "covered_to": last,
                    "billable_months": -months,
                    "unit_rate": rate,
                    "price_source": "Contract",
                    "proration_method": method,
                    "gross_amount": flt(-months * flt(rate) * quantity, 2),
                    "amount": flt(-months * flt(rate) * quantity, 2),
                    "line_comment": reason,
                }
            )

        # the same decision asked for twice is one decision: a double click, a retry or
        # two operators on the same screen must not each write a note of their own. Two
        # credits that really differ — other days, another reason — carry another key.
        key = BillingService._operation_key(contract, window_start, window_end, drawn, reason)
        already = frappe.db.get_value(
            "MSP Billing Run", {"operation_key": key, "docstatus": ["!=", 2]}, "name"
        )

        if already and not frappe.utils.cint(dry_run):
            return BillingService.get_run(already)

        # what it comes to, read the same way whether it is shown or written
        if frappe.utils.cint(dry_run):
            return {
                "run": None,
                "currency": terms.currency,
                "lines": drawn,
                "total": flt(sum(flt(line["amount"]) for line in drawn), 2),
            }

        note = frappe.get_doc(
            {
                "doctype": "MSP Billing Run",
                "customer": terms.customer,
                "contract": contract,
                "billing_period_start": window_start,
                "billing_period_end": window_end,
                "cutoff_datetime": frappe.utils.now(),
                "currency": terms.currency,
                "status": "Validating",
                # a credit that answers no charge of ours still says it is a credit: every
                # reading of coverage, of the last charge and of the listing asks this
                "standalone_credit": 1,
                "operation_key": key,
                "credit_note_reason": reason,
                "generation_version": "1",
                "prepared_by": frappe.session.user,
                **BillingService._billing_identity(terms.customer),
                "lines": drawn,
            }
        ).insert(ignore_permissions=True)

        note.save(ignore_permissions=True)
        erpnext_bridge.submit(note)

        BillingService._issue_credit_note(note)
        frappe.db.commit()

        return BillingService.get_run(note.name)

    @staticmethod
    def _credit_source(row):
        stored = row.get("billable_segments_json") or []
        stored = frappe.parse_json(stored) if isinstance(stored, str) else stored
        return next((part.get("source_line") for part in stored if part.get("source_line")), None)

    @staticmethod
    def _credit_segments(line, months, segments):
        """Keep the source line even when a monetary credit specifies no calendar dates."""
        stored = list(segments or [])
        stored.append({"source_line": line.get("line") or line.get("name")})
        invoice_item = BillingService._invoice_item_of(line)
        if invoice_item:
            stored.append({"sales_invoice_item": invoice_item})
        allocations = BillingService._month_quantities(line)
        spans = coverage_intervals.from_dicts(segments or [])
        if spans:
            allocations = {}
            for first, last, _days in BillingService._calendar_months(spans[0][0], spans[-1][1]):
                held = coverage_intervals.intersect(spans, [(first, last)])
                if held:
                    allocations[first.replace(day=1)] = BillingService._unused_share(line.get("proration_method"), held)
        weight = sum(abs(value) for value in allocations.values())
        remainder = -flt(months, 6)
        for index, (month, value) in enumerate(allocations.items()):
            part = remainder if index == len(allocations) - 1 else -flt(months * abs(value) / weight, 6) if weight else 0
            stored.append({"month": str(month), "charged_months": part})
            remainder = flt(remainder - part, 6)
        return stored

    @staticmethod
    def _operation_key(contract, opens, closes, lines, reason):
        """One fingerprint for one decision: same days, same lines, same words."""
        import hashlib

        said = "|".join(
            [
                str(contract),
                str(opens),
                str(closes),
                " ".join(str(reason or "").split()).lower(),
            ]
            + sorted(
                f"{line['service_assignment']}:{line['covered_from']}:{line['covered_to']}"
                f":{line['billable_months']}"
                for line in lines
            )
        )

        return hashlib.sha1(said.encode()).hexdigest()

    @staticmethod
    def _accounting_of(invoice):
        """What a return takes from the invoice it answers: where it posts, and at what rate.

        Read off the original document rather than off today's defaults. A charge booked
        to one cost centre, converted at one rate and issued on one set of terms is given
        back the same way, or the two documents never meet in the accounts.
        """
        empty = {"document": {}, "item": {}, "rows": {}, "taxes": []}

        if not invoice:
            return empty

        doc = frappe.get_doc("Sales Invoice", invoice, for_update=True)
        document = {
            field: doc.get(field)
            for field in ("cost_center", "payment_terms_template", "taxes_and_charges", "po_no")
            if doc.get(field)
        }

        if flt(doc.conversion_rate):
            document["conversion_rate"] = flt(doc.conversion_rate)

        # whatever analytics this ERPNext actually carries, copied by name rather than guessed
        for dimension in AccountingDimensionService.catalogue(doc.company):
            value = doc.get(dimension["fieldname"])

            if value:
                document[dimension["fieldname"]] = value

        # each credited service answers its own line of the original: a charge split over
        # two cost centres must not give both back through the first one
        dimensions = [entry["fieldname"] for entry in AccountingDimensionService.catalogue(doc.company)]
        per_item, per_row = {}, {}

        for row in doc.items:
            carried = {
                field: row.get(field)
                for field in ["income_account", "cost_center", "project", "item_tax_template"] + dimensions
                if row.get(field)
            }

            carried["sales_invoice_item"] = row.name
            per_row[row.name] = carried

            # one invoice can carry the same service twice, at two rates or on two cost
            # centres: the credit answers the line it came from, so the analytics are
            # keyed the way the charge grouped them
            key = (row.item_code, flt(row.rate, 2), flt(row.discount_percentage, 2))
            per_item[key] = None if key in per_item else carried
            per_item[row.item_code] = None if row.item_code in per_item else carried

        return {
            "document": document,
            "item": per_item,
            "rows": per_row,
            "taxes": [
                {
                    "charge_type": row.charge_type,
                    "account_head": row.account_head,
                    "description": row.description,
                    "rate": flt(row.rate),
                    "cost_center": row.cost_center,
                    "tax_amount": flt(row.tax_amount),
                    **{field: row.get(field) for field in
                       ["row_id", "included_in_print_rate", "included_in_paid_amount", "account_currency"] + dimensions
                       if row.get(field) is not None},
                }
                for row in doc.get("taxes") or []
            ],
        }

    @staticmethod
    def _credited_item(service_item, rate, discount, bucket, period_label, income_account):
        """One line of a return, priced the way the charge it answers was priced.

        A charge given a discount was invoiced net; giving back the list price would
        return more money than the customer ever paid, so the return carries the same
        discount and the same net rate, printed the way ERPNext prints them.
        """
        item = {
            "item_code": service_item,
            "description": f"{ServiceDefinitionService.label_of(service_item)}"
            f" — credit for {period_label}",
            "qty": flt(bucket["months"], 6),
            "uom": BILLING_UOM,
            "conversion_factor": 1,
            "rate": flt(flt(rate, 2) * (1 - flt(discount) / 100.0), 2),
            "income_account": income_account,
        }

        if discount:
            item["price_list_rate"] = flt(rate, 2)
            item["discount_percentage"] = flt(discount, 2)

        money_precision = frappe.get_precision("Sales Invoice Item", "amount") or 2
        rate_precision = frappe.get_precision("Sales Invoice Item", "rate") or 2
        wanted = flt(bucket.get("amount", flt(bucket["months"]) * flt(item["rate"])), money_precision)
        written = flt(item["qty"] * item["rate"], money_precision)
        if written != wanted:
            if not item["qty"]:
                raise ValidationError("This credit quantity cannot be represented. Review it in ERPNext.", "VALIDATION_ERROR")
            carried = flt(wanted / item["qty"], rate_precision)
            if flt(item["qty"] * carried, money_precision) != wanted:
                raise ValidationError("This credit cannot preserve the original amount at the configured precision. Review it in ERPNext.", "VALIDATION_ERROR")
            # Internal provenance, removed before creating the native document. A
            # currency residue changes the effective rate, not the original row's
            # identity or the price against which the return must be checked.
            item["_msp_rounding"] = {
                "rate": item["rate"], "amount": wanted,
                "price_list_rate": item.get("price_list_rate"),
            }
            item["rate"] = carried
            if discount and discount < 100:
                item["price_list_rate"] = flt(carried / (1 - flt(discount) / 100), rate_precision)

        return item

    @staticmethod
    def _issue_credit_note(doc):
        """Draft the return document that carries the credited months.

        Against an invoice of ours it is a return, and everything about where it posts is
        taken from that invoice. Against a charge raised elsewhere — or against no charge
        on file at all — it is a credit note of its own on the company's defaults. The
        money owed is the same either way; the link is the only thing that cannot be
        invented, so it is simply left out.
        """
        source = (
            frappe.db.get_value(
                "MSP Billing Run",
                doc.credit_note_of,
                ["sales_invoice", "reconstructed"],
                as_dict=True,
            )
            if doc.credit_note_of
            else None
        )
        original = source.sales_invoice if source else None

        grouped = {}

        for row in doc.lines:
            months = flt(row.billable_months) * flt(row.quantity or 1)
            bucket = grouped.setdefault(
                (row.service_item, flt(row.unit_rate, 2), flt(row.discount_percent, 2),
                 BillingService._invoice_item_of(row)),
                {"months": 0.0, "amount": 0.0},
            )
            bucket["months"] += months
            bucket["amount"] += flt(row.amount)

        company = (
            frappe.db.get_value("Sales Invoice", original, "company")
            if original
            else frappe.defaults.get_global_default("company")
        )
        income_account = frappe.db.get_value("Company", company, "default_income_account")
        # the receivable is named here rather than left to ERPNext. Drawn from an order, an
        # invoice inherits it; a note that stands alone has nothing to inherit, and ERPNext
        # would resolve it by asking whether the signed-in role may read the chart of
        # accounts — which an MSP administrator has no reason to hold.
        receivable = (
            frappe.db.get_value("Sales Invoice", original, "debit_to")
            if original
            else frappe.db.get_value(
                "Party Account",
                {"parenttype": "Customer", "parent": doc.customer, "company": company},
                "account",
            )
            or frappe.db.get_value("Company", company, "default_receivable_account")
        )

        period_label = BillingService._period_label(doc)
        # a return posts where the charge posted: the document it answers decides the
        # analytics, the rate it was converted at and the terms it was issued under —
        # anything invented here would land the money in a different place
        inherited = BillingService._accounting_of(original)

        items = [{**BillingService._credited_item(service_item, rate, discount, bucket, period_label, income_account),
                  **({"sales_invoice_item": invoice_item} if invoice_item else {})}
                 for (service_item, rate, discount, invoice_item), bucket in grouped.items()]
        taxes = inherited["taxes"]
        if original:
            # Every return against an original is serialized with other MSP returns.
            frappe.db.sql("select name from `tabSales Invoice` where name = %(invoice)s for update",
                          {"invoice": original})
            items, taxes = BillingService._return_against(original, items, inherited)
        else:
            for item in items:
                item.pop("_msp_rounding", None)
        planned = [(item["item_code"], flt(item["qty"], 6),
                    BillingService._return_item_amount(item))
                   for item in items]
        note = frappe.get_doc({
            "doctype": "Sales Invoice", "company": company, "customer": doc.customer,
            "debit_to": receivable, "posting_date": frappe.utils.today(), "set_posting_time": 1,
            "is_return": 1, "return_against": original or None, "currency": doc.currency,
            "remarks": doc.credit_note_reason, "ignore_pricing_rule": 1,
            **inherited["document"], "items": items, "taxes": taxes,
        })

        # crediting is authorised above at `_guard_admin`; the return itself is an ERPNext
        # record no MSP role writes by hand. Resolving the party account needs read on the
        # chart of accounts, which the role carries since
        # `patches/administrator_reads_accounts`.
        note.insert(ignore_permissions=True)
        written = [(item.item_code, flt(item.qty, 6),
                    flt(item.amount, frappe.get_precision("Sales Invoice Item", "amount") or 2))
                   for item in note.items]
        if written != planned:
            raise ValidationError("ERPNext changed the return quantity or amount. Review the original invoice and precision settings before retrying.", "VALIDATION_ERROR")

        doc.db_set("sales_invoice", note.name)
        doc.db_set("status", "Invoice Drafted")

        return note.name

    @staticmethod
    def _next_period(covered_upto, frequency, contract_start, timing="In Arrears"):
        """Where the next invoice picks up, and how far it runs.

        Billed in arrears, a period runs from where the last one stopped for the contract's
        own length — quarters on the anniversary of the contract, which is what a customer
        already being billed that way expects to keep seeing.

        Billed in advance, the customer is paying for a calendar period ahead of using it,
        so the period ends on the calendar boundary. A mark that falls inside one yields a
        short catch-up first, and whole periods from then on.
        """
        span = MONTHS_PER_PERIOD.get(frequency, 1)

        start = add_days(getdate(covered_upto), 1) if covered_upto else getdate(contract_start)

        if timing == "In Advance":
            return start, BillingService._period_end_of(start, frequency)

        end = add_days(frappe.utils.add_months(start, span), -1)

        return start, end

    @staticmethod
    def pending_for(contract=None):
        """What the last charged period of one contract left behind, people named.

        The run screen reads this: it is where somebody decides, so it needs the lines
        themselves and not only how many there are.
        """
        BillingService._guard_admin()

        if not contract or not frappe.db.exists("MSP Contract", contract):
            raise NotFoundError(f"Contract {contract} not found.", "NOT_FOUND")

        customer = frappe.db.get_value("MSP Contract", contract, "customer")
        answer = BillingService.pending_adjustments(contract, customer)
        owed = []

        if answer["owed_back"]["run"]:
            source = BillingService.creditable_lines(answer["owed_back"]["run"])
            owed = [
                {
                    "service_assignment": line["service_assignment"],
                    "who": line["user_name"] or line["hostname"] or line["service_name"],
                    "service_name": line["service_name"],
                    "unit_rate": line["unit_rate"],
                    "quantity": line["quantity"],
                    "months": line["owed_back"]["months"],
                    "amount": flt(
                        line["owed_back"]["months"]
                        * flt(line["unit_rate"])
                        * flt(line["quantity"]),
                        2,
                    ),
                    **line["owed_back"],
                }
                for line in source["lines"]
                if line.get("owed_back")
            ]

        return {
            "contract": contract,
            "customer": customer,
            "currency": frappe.db.get_value("MSP Contract", contract, "currency"),
            **answer,
            "owed_lines": owed,
        }

    @staticmethod
    def _billable_over(contract, customer, period_start, period_end):
        """How many of this contract's services still owe days over the period offered.

        Counting what is live over the window answers a different question from what is
        owed for it. A service whose days are already charged, or held by a run being
        prepared, is covered; proposing it again is how a period gets billed twice, and a
        proposal that counts it reads as work that is not there.
        """
        # the same assignments a run would carry, read with the same filters: a service
        # that has ended still owes the days it ran, and a counter that leaves them out
        # says there is nothing to do on a period the run screen would bill
        rows = frappe.db.sql(
            """
            select sa.name, sa.effective_start_date, sa.effective_end_date,
                   sa.baseline_covered_from, sa.baseline_covered_to, sa.baseline_state
            from `tabMSP Service Assignment` sa
            join `tabMSP Contract Service` cs
              on cs.parent = %(contract)s and cs.service_item = sa.service_item
            where sa.customer = %(customer)s
              and sa.billing_status in %(billing)s
              and sa.operational_status in %(ops)s
              and sa.effective_start_date is not null
              and sa.effective_start_date <= %(end)s
              and (sa.effective_end_date is null or sa.effective_end_date >= %(start)s)
            """,
            {
                "contract": contract,
                "customer": customer,
                "ops": tuple(BILLABLE_OPERATIONAL),
                "billing": tuple(BILLABLE_BILLING_STATUS),
                "start": period_start,
                "end": period_end,
            },
            as_dict=True,
        )

        if not rows:
            return 0

        # the pauses come off before anything is counted, exactly as a run would cut them:
        # a service suspended throughout owes nothing, and offering it reads as work
        paused = {}

        for pause in frappe.get_all(
            "MSP Service Suspension",
            filters={
                "parenttype": "MSP Service Assignment",
                "parent": ("in", [row.name for row in rows]),
            },
            fields=["parent", "suspended_on", "resumed_on"],
            order_by="parent asc, suspended_on asc",
        ):
            paused.setdefault(pause.parent, []).append(pause)

        window = coverage_intervals.span(period_start, period_end)
        covered = coverage_resolver.coverage_of(rows)
        # the history a run would respect, read the same way it reads it: the date the
        # customer was taken on with, for the assignments no baseline speaks for
        terms = (
            frappe.db.get_value(
                "MSP Contract", contract, ["billing_frequency", "billing_timing"], as_dict=True
            )
            or {}
        )
        mark = BillingService.imported_mark(customer)
        already_paid = BillingService.covered_from(
            mark, terms.get("billing_frequency"), terms.get("billing_timing") or "In Arrears"
        )
        owed = 0

        for row in rows:
            live = coverage_intervals.intersect(
                coverage_intervals.span(
                    row.effective_start_date, row.effective_end_date or period_end
                ),
                window,
            )
            live = coverage_intervals.subtract(
                live,
                [
                    (first, last)
                    for first, last in BillingService._suspended_intervals(
                        row, paused.get(row.name, []), period_start, period_end
                    )
                ],
            )

            held = covered[row.name]
            said = coverage_resolver.states(row)

            if (
                not said["spoken_for"]
                and mark
                and already_paid
                and getdate(row.effective_start_date) <= mark
            ):
                held = {
                    **held,
                    "charged": coverage_intervals.merge(
                        held["charged"] + coverage_intervals.span("1900-01-01", already_paid)
                    ),
                }

            # a question nobody has answered is not work waiting to be done either
            unverified = coverage_resolver.unconfirmed_baseline(row, until=period_end)

            if unverified and coverage_intervals.intersect(live, unverified):
                continue

            if coverage_resolver.due_over(live, held):
                owed += 1

        return owed

    @staticmethod
    def _actions_from(due):
        """One entry per thing somebody has to do, rather than per contract.

        A customer can owe several at once — days to give back, people who arrived after
        the invoice, a period coming due — and each is decided on its own. The screen says
        them one per line and sends each straight to where it is confirmed.
        """
        actions = []
        # a run somebody already started on this contract is continued, not drawn twice
        started = BillingService._runs_in_progress([row["contract"] for row in due])

        for row in due:
            owed = row["owed_back"]
            catch_up = row["catch_up"]
            # the run to open covers the arrivals as well as the period: one invoice
            opens_on = catch_up["from"] or row["next_period_start"]
            common = {
                "contract": row["contract"],
                "customer": row["customer"],
                "title": row["title"],
                "currency": row.get("currency"),
                "frequency": row.get("billing_frequency"),
                "timing": row.get("billing_timing"),
                "run_start": opens_on,
                "run_end": row["next_period_end"],
            }
            open_runs = started.get(row["contract"], [])

            if owed["lines"]:
                actions.append({
                    **common,
                    "kind": "credit_note",
                    # an avoir is about the period that was charged, not about the window
                    # the next run opens on
                    "run_start": owed["period_start"],
                    "run_end": owed["period_end"],
                    "period_start": owed["period_start"],
                    "period_end": owed["period_end"],
                    "lines": owed["lines"],
                    "amount": -flt(owed["amount"], 2),
                    "run": owed["run"],
                    "proven": owed["proven"],
                    "state": None,
                    "open_run": BillingService._run_over(
                        open_runs, owed["period_start"], owed["period_end"]
                    ),
                })

            # a coverage nobody has recorded is not a thing to do from here: recording it
            # is a one-off of taking a customer on, and lives in its own screen

            if catch_up["lines"]:
                actions.append({
                    **common,
                    "kind": "additions",
                    "period_start": catch_up["from"],
                    "period_end": catch_up["to"],
                    "lines": catch_up["lines"],
                    "amount": flt(catch_up["amount"], 2),
                    "run": None,
                    "state": None,
                    "open_run": BillingService._run_over(
                        open_runs, catch_up["from"], catch_up["to"]
                    ),
                })

            # a run somebody started covers its period as far as this reading goes, so the
            # next window has moved past it: the thing to do is to finish that run, not to
            # draw the one after it
            started_run = open_runs[0] if open_runs else None

            if started_run:
                actions.append({
                    **common,
                    "kind": BillingService._kind_of_run(started_run),
                    "period_start": started_run.billing_period_start,
                    "period_end": started_run.billing_period_end,
                    "run_start": started_run.billing_period_start,
                    "run_end": started_run.billing_period_end,
                    "lines": frappe.db.count(
                        "MSP Billing Run Line", {"parent": started_run.name}
                    ),
                    "amount": flt(started_run.total_amount, 2),
                    "currency": started_run.currency or common["currency"],
                    "run": None,
                    "state": row["state"],
                    "days_left": row["days_left"],
                    "open_run": started_run.name,
                })
            # a contract with nothing billable behind it is not work waiting to be done:
            # proposing it only leads to a run screen with an empty list
            elif row["billable_assignments"]:
                actions.append({
                    **common,
                    "kind": "period",
                    "period_start": row["next_period_start"],
                    "period_end": row["next_period_end"],
                    "lines": row["billable_assignments"],
                    "amount": None,
                    "run": None,
                    "state": row["state"],
                    "days_left": row["days_left"],
                    "open_run": None,
                })

        weight = {"credit_note": 0, "past_invoice": 1, "additions": 2, "period": 3}
        actions.sort(key=lambda entry: (entry["customer"], weight.get(entry["kind"], 9)))

        return actions

    # a run still being worked on: nothing has been posted, so it is the one to go back to
    IN_PROGRESS = (
        "Draft",
        "Validating",
        "Exception",
        "Ready for Approval",
        "Approved",
        "Invoice Drafted",
    )

    @staticmethod
    def net_covered(values, by="contract"):
        """How far each of these is billed, by the same rule as `checkpoint`.

        One line per assignment and period, credits netted off, and only runs whose invoice
        was really posted: a period given back in full has been billed to nobody, and a run
        still being prepared has charged nobody. Asked of several at once, because a list
        of contracts reads the same question for every row.
        """
        if by not in ("contract", "customer"):
            raise ValidationError(f"Cannot read coverage by {by}.", "VALIDATION_ERROR")

        names = [name for name in set(values or []) if name]

        if not names:
            return {}

        rows = frappe.db.sql(
            f"""
            select br.{by} as subject, br.billing_period_end as period_end,
                   sum(brl.billable_months) as net_months
            from `tabMSP Billing Run Line` brl
            join `tabMSP Billing Run` br on br.name = brl.parent
            where br.{by} in %(names)s and br.status = 'Invoiced'
              and ifnull(br.standalone_credit, 0) = 0
            group by br.{by}, brl.service_assignment,
                     br.billing_period_start, br.billing_period_end
            having net_months > 0
            """,
            {"names": names},
            as_dict=True,
        )

        covered = {}

        for row in rows:
            closes = getdate(row.period_end)

            if row.subject not in covered or closes > covered[row.subject]:
                covered[row.subject] = closes

        return covered

    @staticmethod
    def _kind_of_run(run):
        """Which of the three operations a run is, read off the run itself."""
        if run.get("credit_note_of") or run.get("standalone_credit"):
            return "credit_note"

        if run.get("adjustment_of"):
            return "additions"

        return "period"

    @staticmethod
    def _runs_in_progress(contracts):
        """Runs already started on these contracts, read in one pass rather than per row."""
        names = [name for name in set(contracts or []) if name]

        if not names:
            return {}

        rows = frappe.get_all(
            "MSP Billing Run",
            filters={
                "contract": ["in", names],
                "status": ["in", list(BillingService.IN_PROGRESS)],
                "docstatus": ["!=", 2],
            },
            fields=[
                "name",
                "contract",
                "billing_period_start",
                "billing_period_end",
                "total_amount",
                "currency",
                # a run already started is continued as what it is: a charge, a catch-up
                # or a credit. Calling a credit note "Regular billing" on the way back to
                # it is how somebody opens the wrong screen.
                "credit_note_of",
                "standalone_credit",
                "adjustment_of",
            ],
            order_by="billing_period_end desc",
        )

        started = {}

        for row in rows:
            started.setdefault(row.contract, []).append(row)

        return started

    @staticmethod
    def _run_over(runs, start, end):
        """The run already open on this window, when there is one."""
        if not start or not end:
            return None

        window_start, window_end = getdate(start), getdate(end)

        for run in runs or []:
            if (
                getdate(run.billing_period_start) <= window_end
                and getdate(run.billing_period_end) >= window_start
            ):
                return run.name

        return None

    @staticmethod
    def _latest_charge(contract):
        """The last period actually charged under this contract, credit notes aside."""
        rows = frappe.db.sql(
            """
            select name, billing_period_start, billing_period_end
            from `tabMSP Billing Run`
            where contract = %(contract)s and status = 'Invoiced'
              and docstatus != 2 and ifnull(credit_note_of, '') = ''
              and ifnull(standalone_credit, 0) = 0
            order by billing_period_end desc
            limit 1
            """,
            {"contract": contract},
            as_dict=True,
        )

        return rows[0] if rows else None

    @staticmethod
    def _nothing_pending():
        return {
            "catch_up": {"lines": 0, "amount": 0.0, "from": None, "to": None},
            "owed_back": {
                "lines": 0,
                "months": 0.0,
                "amount": 0.0,
                "run": None,
                "proven": True,
                "period_start": None,
                "period_end": None,
            },
        }

    @staticmethod
    def pending_adjustments(contract, customer):
        """What the last charged period left behind: people to catch up, days to give back.

        Both are read from the periods actually invoiced, never from a schedule. Somebody
        who arrived inside a period already charged was not on that invoice and owes their
        first days; somebody whose service stopped inside a period paid in advance was
        charged for days nobody served.
        """
        charged = BillingService._latest_charge(contract)
        # `proven` says whether the coverage it rests on is a run of ours or a date the
        # customer arrived with, which has to be recorded before anything is given back
        nothing = BillingService._nothing_pending()

        if not charged:
            return BillingService._pending_before_any_run(contract, customer, nothing)

        answer = {"catch_up": dict(nothing["catch_up"]), "owed_back": dict(nothing["owed_back"])}

        # the floor is read per assignment, so a line that was never charged for this
        # window comes back priced and a line that was comes back as Already Invoiced
        try:
            lines, _terms = BillingService.build_lines(
                contract, charged.billing_period_start, charged.billing_period_end
            )
        except Exception:
            frappe.log_error(title="MSP catch-up scan failed", message=frappe.get_traceback())

            return nothing

        missed = [line for line in lines if not line["exception_code"] and flt(line["amount"])]

        if missed:
            answer["catch_up"] = {
                "lines": len(missed),
                "amount": flt(sum(flt(line["amount"]) for line in missed), 2),
                "from": min(getdate(line["covered_from"]) for line in missed),
                "to": charged.billing_period_end,
            }

        owed = BillingService._owed_back_on(charged.name)

        if owed["lines"]:
            answer["owed_back"] = {
                **answer["owed_back"],
                **owed,
                "run": charged.name,
                "period_start": charged.billing_period_start,
                "period_end": charged.billing_period_end,
            }

        return answer

    @staticmethod
    def _pending_before_any_run(contract, customer, nothing):
        """What a customer who arrived with a date and no run of ours already shows.

        Only the people who arrived after that payment went out: they were certainly not
        on it, so their first days are owed and can be billed. What such a payment covered
        is not said anywhere, so nothing is credited back from a date alone — that needs
        the coverage recorded first, which is its own screen.
        """
        mark = BillingService.checkpoint(customer)

        if not mark:
            return nothing

        terms = frappe.db.get_value(
            "MSP Contract", contract,
            ["billing_frequency", "billing_timing", "proration_method"], as_dict=True,
        )
        paid_through = BillingService.covered_through(
            customer, terms.billing_frequency, terms.billing_timing
        )

        if not paid_through or getdate(paid_through) <= getdate(mark):
            return nothing

        answer = {"catch_up": dict(nothing["catch_up"]), "owed_back": dict(nothing["owed_back"])}

        # arrived after the day that payment was made: certainly not on it
        try:
            lines, _terms = BillingService.build_lines(
                contract, add_days(getdate(mark), 1), paid_through
            )
            missed = [line for line in lines if not line["exception_code"] and flt(line["amount"])]
        except Exception:
            frappe.log_error(title="MSP catch-up scan failed", message=frappe.get_traceback())
            missed = []

        if missed:
            answer["catch_up"] = {
                "lines": len(missed),
                "amount": flt(sum(flt(line["amount"]) for line in missed), 2),
                "from": min(getdate(line["covered_from"]) for line in missed),
                "to": getdate(paid_through),
            }

        if terms.billing_timing != "In Advance":
            return answer

        # paid ahead and stopped inside what was paid for: the days owed are read from the
        # period that payment covered, priced as it stood the day it went out. The coverage
        # it rests on is the customer's own mark rather than a run of ours, which is what
        # `proven` says — and what gets written down the moment anything is given back.
        detected = BillingService.owed_back_without_run(contract, customer)

        if detected["lines"]:
            answer["owed_back"] = {
                "lines": len(detected["lines"]),
                "months": flt(
                    sum(entry["owed_back"]["months"] for entry in detected["lines"]), 3
                ),
                # what is owed, as a magnitude: the proposal reads it the same way
                # whether a run of ours carries those days or only the customer's own
                # date does, and the screen is the one place a credit wears its sign
                "amount": flt(
                    sum(-flt(entry["amount"]) for entry in detected["lines"]), 2
                ),
                "run": None,
                "proven": False,
                "period_start": detected["period_start"],
                "period_end": detected["period_end"],
            }

        return answer

    @staticmethod
    def owed_back_without_run(contract, customer=None):
        """The days this customer paid ahead for and nobody served, with no run on file.

        A customer taken on with a date carries no charge of ours to read, which does not
        mean nothing is owed: the date says a period was paid for, and a service that
        stopped inside it was paid for beyond the day it stopped. Those days are read here
        the way a charge of ours would have shown them — priced as they stood on the day
        that payment went out — so the proposal somebody validates is the same whether the
        charge is on file or not.
        """
        empty = {"lines": [], "period_start": None, "period_end": None, "currency": None}
        customer = customer or frappe.db.get_value("MSP Contract", contract, "customer")
        mark = BillingService.checkpoint(customer)

        if not mark:
            return empty

        terms = frappe.db.get_value(
            "MSP Contract",
            contract,
            ["billing_frequency", "billing_timing", "proration_method", "currency"],
            as_dict=True,
        )

        if not terms or terms.billing_timing != "In Advance":
            return empty

        paid_through = BillingService.covered_through(
            customer, terms.billing_frequency, terms.billing_timing
        )

        if not paid_through or getdate(paid_through) <= getdate(mark):
            return empty

        opens = BillingService._period_start_of(paid_through, terms.billing_frequency)
        method = terms.proration_method or "None"

        try:
            covered, _ = BillingService.build_lines(
                contract, opens, paid_through, ignore_coverage=True, as_known_on=mark
            )
        except Exception:
            frappe.log_error(title="MSP owed-back scan failed", message=frappe.get_traceback())

            return empty

        # what has already been given back over this window on a note of its own: those
        # days are not owed twice, so the proposal stops offering them once credited
        given = {}

        for row in frappe.db.sql(
            """
            select brl.service_assignment, brl.covered_from, brl.covered_to,
                   brl.billable_segments_json
            from `tabMSP Billing Run Line` brl
            join `tabMSP Billing Run` br on br.name = brl.parent
            where br.contract = %(contract)s and br.docstatus != 2
              and ifnull(br.standalone_credit, 0) = 1
              and brl.covered_from is not null and brl.covered_to is not null
            """,
            {"contract": contract},
            as_dict=True,
        ):
            given.setdefault(row.service_assignment, []).extend(
                BillingService._billed_stretches(row)
            )

        lines = []

        for line in covered:
            if line["exception_code"]:
                continue

            back = BillingService._unused_after_billing(
                line,
                opens,
                paid_through,
                method,
                flt(line["billable_months"]),
                credited=given.get(line["service_assignment"]),
            )

            if not back:
                continue

            lines.append(
                {
                    **line,
                    "owed_back": back,
                    "amount": flt(
                        -back["months"] * flt(line["unit_rate"]) * flt(line["quantity"]), 2
                    ),
                }
            )

        return {
            "lines": lines,
            "period_start": opens,
            "period_end": getdate(paid_through),
            "currency": terms.currency,
        }

    @staticmethod
    def _period_start_of(day, frequency):
        """The first day of the period the given day closes."""
        end = getdate(day)

        if frequency == "Monthly":
            return end.replace(day=1)

        if frequency == "Annually":
            return end.replace(month=1, day=1)

        quarter_start_month = ((end.month - 1) // 3) * 3 + 1

        return end.replace(month=quarter_start_month, day=1)

    @staticmethod
    def _owed_back_on(run):
        """How much of one charged run stopped being served before the period it paid for."""
        empty = {"lines": 0, "months": 0.0, "amount": 0.0}

        try:
            source = BillingService.creditable_lines(run)
        except Exception:
            return empty

        if not source["billed_in_advance"]:
            return empty

        owed = [line for line in source["lines"] if line.get("owed_back")]

        if not owed:
            return empty

        return {
            "lines": len(owed),
            "months": flt(sum(line["owed_back"]["months"] for line in owed), 3),
            "amount": flt(
                sum(
                    line["owed_back"]["months"] * flt(line["unit_rate"]) * flt(line["quantity"])
                    for line in owed
                ),
                2,
            ),
        }

    @staticmethod
    def due(horizon_days=30):
        """Which contracts are running out of billed coverage, and what to bill next.

        Coverage is read from the periods already billed, so the answer follows the
        invoices that were actually issued rather than a separate schedule to maintain.
        """
        BillingService._guard_admin()

        horizon = frappe.utils.cint(horizon_days) or 30
        today = getdate()

        rows = frappe.db.sql(
            """
            select
                c.name as contract, c.customer, c.title, c.billing_frequency,
                c.billing_timing, c.currency, c.start_date, c.end_date,
                count(br.name) as runs
            from `tabMSP Contract` c
            join `tabCustomer` cust on cust.name = c.customer
            left join `tabMSP Billing Run` br
                on br.contract = c.name and br.customer = c.customer and br.docstatus != 2 and br.status != 'Cancelled'
            where c.status = 'Active' and ifnull(cust.msp_free_of_charge, 0) = 0
            group by c.name
            """,
            as_dict=True,
        )

        # how far each contract is really billed, read the one way the whole application
        # reads it: invoices posted, credits netted off, plus whatever history the customer
        # was taken on with. A draft or an approved run has charged nobody yet.
        billed = BillingService.net_covered([row.contract for row in rows])
        due = []

        for row in rows:
            marks = [
                mark
                for mark in (
                    billed.get(row.contract),
                    BillingService.imported_mark(row.customer),
                )
                if mark
            ]
            covered = max(marks) if marks else None

            timing = row.billing_timing or "In Arrears"
            start, end = BillingService._next_period(
                covered, row.billing_frequency, row.start_date, timing
            )
            owed_over = BillingService._billable_over(row.contract, row.customer, start, end)

            # a mark that falls inside a period leaves a short catch-up window first. When
            # nothing is owed over it — everybody there was already paid for — that window
            # is not work waiting to be done, and the period to propose is the next whole
            # one. Said otherwise: the payment is read for everything it covered.
            if not owed_over:
                reached = BillingService.covered_from(
                    covered, row.billing_frequency, timing
                )

                if reached and covered and getdate(reached) > getdate(covered):
                    covered = getdate(reached)
                    start, end = BillingService._next_period(
                        covered, row.billing_frequency, row.start_date, timing
                    )
                    owed_over = BillingService._billable_over(
                        row.contract, row.customer, start, end
                    )

            if row.end_date:
                contract_end = getdate(row.end_date)

                if start > contract_end:
                    continue

                end = min(end, contract_end)

            if covered is None:
                state = "Never billed"
                days_left = None
            else:
                # in arrears a period is owed once it has been served; in advance it is owed
                # as it opens, so the countdown runs to the start and not to the coverage
                days_left = ((start if timing == "In Advance" else covered) - today).days
                if days_left < 0:
                    state = "Overdue"
                elif days_left <= horizon:
                    state = "Due soon"
                else:
                    state = "Scheduled"

            row.update(
                {
                    "covered_upto": covered,
                    "next_period_start": start,
                    "next_period_end": end,
                    "days_left": days_left,
                    "state": state,
                    # what a charged period left behind is owed whatever the next one does:
                    # a quantity that dropped inside a period paid in advance has to be
                    # given back now, not when the following period comes near enough
                    **BillingService.pending_adjustments(row.contract, row.customer),
                    "billable_assignments": owed_over,
                }
            )
            due.append(row)

        order = {"Overdue": 0, "Never billed": 1, "Due soon": 2, "Scheduled": 3}
        due.sort(key=lambda entry: (order.get(entry["state"], 9), entry["customer"]))

        return {
            "as_of": today,
            "horizon_days": horizon,
            "rows": due,
            # one line per thing to do, which is how the screen reads it
            "actions": BillingService._actions_from(due),
            "action_needed": len(
                [
                    e
                    for e in due
                    if e["state"] != "Scheduled"
                    or e["owed_back"]["lines"]
                    or e["catch_up"]["lines"]
                ]
            ),
            # what the last charged period left behind, across every contract
            "catch_up_lines": sum(e["catch_up"]["lines"] for e in due),
            "owed_back_lines": sum(e["owed_back"]["lines"] for e in due),
        }

    @staticmethod
    def _return_item_amount(item):
        """ERPNext's amount rule for normal and zero-quantity return adjustments."""
        qty, rate = flt(item["qty"]), flt(item["rate"])
        return flt(qty * rate if qty else -rate,
                   frappe.get_precision("Sales Invoice Item", "amount") or 2)

    @staticmethod
    def _return_against(original, items, inherited):
        """Bound each native ERPNext return row by its original quantity and amount.

        `sales_invoice_item` is ERPNext's supported row reference. Ambiguous legacy
        grouping is refused for accounting review instead of choosing another account.
        Draft returns reserve entitlement as well as submitted returns.
        """
        invoice = frappe.get_doc("Sales Invoice", original, for_update=True)
        if invoice.get("discount_amount"):
            raise ValidationError("This invoice has a document-level discount. Prepare its return in ERPNext so the original discount allocation is preserved.", "VALIDATION_ERROR")
        returned = frappe.db.sql(
            """select sii.sales_invoice_item, sii.item_code, sum(abs(sii.qty)) as quantity,
                      sum(abs(sii.amount)) as amount
               from `tabSales Invoice Item` sii join `tabSales Invoice` si on si.name = sii.parent
               where si.return_against = %(invoice)s and si.is_return = 1 and si.docstatus < 2
               group by sii.sales_invoice_item, sii.item_code for update""",
            {"invoice": original}, as_dict=True,
        )
        by_name = {row.name: row for row in invoice.items}
        requested_net = 0.0
        requested = {}
        rounding_rows = []
        money_precision = frappe.get_precision("Sales Invoice Item", "amount") or 2
        for item in items:
            rounding = item.pop("_msp_rounding", None)
            source_rate = flt(rounding["rate"] if rounding else item["rate"], 2)
            key = (item["item_code"], source_rate, flt(item.get("discount_percentage"), 2))
            source = (inherited["rows"].get(item["sales_invoice_item"]) if item.get("sales_invoice_item")
                      else inherited["item"].get(key))
            if not source:
                raise ValidationError(f"The original row for {item['item_code']} is ambiguous or its rate changed. Review the original invoice before creating this credit.", "VALIDATION_ERROR")
            original_row = by_name[source["sales_invoice_item"]]
            if (original_row.item_code != item["item_code"] or
                    flt(original_row.rate, 2) != source_rate or
                    flt(original_row.discount_percentage, 2) != flt(item.get("discount_percentage"), 2) or
                    (rounding and BillingService._return_item_amount(item) != flt(rounding["amount"], money_precision))):
                raise ValidationError("The invoice row's pricing changed. Reconcile it before creating the credit.", "VALIDATION_ERROR")
            if not source.get("income_account"):
                raise ValidationError("The original invoice row has no revenue account.", "VALIDATION_ERROR")
            used = [row for row in returned if row.sales_invoice_item == original_row.name or
                    (not row.sales_invoice_item and row.item_code == original_row.item_code)]
            planned_qty, planned_amount = requested.get(original_row.name, (0.0, 0.0))
            left_qty = max(flt(original_row.qty) - sum(flt(row.quantity) for row in used) - planned_qty, 0)
            left_amount = max(abs(flt(original_row.amount)) - sum(flt(row.amount) for row in used) - planned_amount, 0)
            asked_amount = abs(BillingService._return_item_amount(item))
            if abs(item["qty"]) > left_qty + 0.0000001 or asked_amount > left_amount + 0.0000001:
                raise ValidationError(f"The credit exceeds the remaining original quantity or amount for {item['item_code']}. Reconcile prior ERPNext returns first.", "VALIDATION_ERROR")
            requested[original_row.name] = (planned_qty + abs(item["qty"]), planned_amount + asked_amount)
            item.update(source)
            if rounding:
                at_original_rate = abs(flt(item["qty"] * source_rate, money_precision))
                residue = flt(asked_amount - at_original_rate, money_precision)
                if residue > 0:
                    # A native zero-quantity return row adjusts money without adding
                    # units. Keep it within a currency rounding unit or the actual
                    # residue left by previous returns; it cannot correct an arbitrary
                    # price difference. FIFO's original-rate validator still applies.
                    residual_balance = flt(left_amount - left_qty * source_rate, money_precision)
                    limit = max(10 ** -money_precision, residual_balance)
                    if residue > limit + 0.0000001 or residue > source_rate:
                        raise ValidationError("This return needs more than a currency rounding residue. Reconcile its original price and prior returns in ERPNext.", "VALIDATION_ERROR")
                    rounding_rows.append({
                        **source, "item_code": item["item_code"],
                        "description": f"{item['description']} — currency rounding adjustment",
                        "qty": 0, "uom": item["uom"], "conversion_factor": item["conversion_factor"],
                        "rate": residue, "price_list_rate": residue, "discount_percentage": 0,
                    })
                    item["rate"] = source_rate
                    if rounding.get("price_list_rate") is not None:
                        item["price_list_rate"] = rounding["price_list_rate"]
            if flt(original_row.amount):
                requested_net += abs(flt(original_row.net_amount or original_row.amount)) * asked_amount / abs(flt(original_row.amount))
        prior_net = flt(frappe.db.sql(
            """select coalesce(sum(abs(net_total)), 0) from `tabSales Invoice`
               where return_against = %(invoice)s and is_return = 1 and docstatus < 2 for update""",
            {"invoice": original},
        )[0][0])
        prior_taxes = frappe.db.sql(
            """select tax.idx, tax.account_head, sum(tax.tax_amount) as amount
               from `tabSales Taxes and Charges` tax join `tabSales Invoice` si on si.name = tax.parent
               where si.return_against = %(invoice)s and si.is_return = 1 and si.docstatus < 2
               group by tax.idx, tax.account_head for update""", {"invoice": original}, as_dict=True,
        )
        tax_precision = frappe.get_precision("Sales Taxes and Charges", "tax_amount") or 2
        taxes = []
        for index, row in enumerate(inherited["taxes"], 1):
            tax = dict(row)
            if tax["charge_type"] == "Actual":
                previous = sum(flt(entry.amount) for entry in prior_taxes
                               if entry.idx == index and entry.account_head == tax["account_head"])
                tax["tax_amount"] = BillingService._fixed_tax_credit(
                    flt(tax["tax_amount"]), abs(flt(invoice.net_total)), prior_net,
                    requested_net, previous, tax_precision,
                )
            else:
                # Percentage taxes are recalculated by ERPNext from the inherited rate,
                # row dependency, inclusivity and accounting dimensions.
                tax.pop("tax_amount", None)
            taxes.append(tax)
        # ERPNext rejects a zero-quantity adjustment after the final quantity row has
        # exhausted the source. The adjustment must precede those quantity rows.
        return rounding_rows + items, taxes

    @staticmethod
    def _fixed_tax_credit(original_tax, original_net, prior_net, requested_net, prior_tax, precision=2):
        """Allocate Actual tax by cumulative returned net value, including the last cent."""
        if original_net <= 0:
            raise ValidationError("A fixed tax on a zero-value invoice needs accounting review.", "VALIDATION_ERROR")
        fraction = min(max((prior_net + requested_net) / original_net, 0), 1)
        target = flt(original_tax * fraction, precision)
        remaining = max(abs(original_tax) - abs(prior_tax), 0)
        value = flt(-target - prior_tax, precision)
        if value * original_tax > 0:
            return 0.0
        return (-1 if original_tax >= 0 else 1) * min(abs(value), remaining)
