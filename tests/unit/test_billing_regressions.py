"""Offline billing regressions executing the production class bodies.

The small Frappe boundary is deliberate: these checks exercise pricing, state transitions
and adapter payloads, not database locking, ERPNext posting, PDF rendering or mail delivery.
Run real billing integration modules under bench before release.
"""

import ast
import calendar
import datetime
import hashlib
import html
import json
import math
import re
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]


class Row(dict):
	def __getattribute__(self, key):
		if key in self:
			return self[key]
		try:
			return super().__getattribute__(key)
		except AttributeError:
			return None

	__setattr__ = dict.__setitem__

	def append(self, field, value):
		self.setdefault(field, []).append(Row(value))

	def as_dict(self, **kwargs):
		return dict(self)


def date(value=None):
	return (
		value
		if isinstance(value, datetime.date)
		else datetime.date.fromisoformat(str(value or "2026-09-01")[:10])
	)


def flt(value, precision=None):
	result = float(value or 0)
	return round(result, precision) if precision is not None else result


class Refused(Exception):
	pass


def load_class(path, name, values):
	tree = ast.parse((ROOT / path).read_text())
	tree.body = [node for node in tree.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
	exec(compile(tree, str(path), "exec"), values)
	return values[name]


class BillingBoundary(unittest.TestCase):
	def setUp(self):
		self.utils = types.ModuleType("frappe.utils")
		self.utils.getdate = date
		self.utils.add_days = lambda d, n: date(d) + datetime.timedelta(days=n)
		self.utils.flt = flt
		self.utils.cint = lambda n: int(n or 0)
		self.utils.now_datetime = lambda: datetime.datetime(2026, 9, 30, 12)
		self.utils.now = lambda: "2026-09-30 12:00:00"
		self.utils.today = lambda: "2026-09-30"
		self.utils.formatdate = lambda d, fmt: str(d)
		self.utils.fmt_money = lambda n, **kw: f"{n:.2f}"
		self.utils.escape_html = html.escape
		self.utils.validate_email_address = (
			lambda s, **kw: s if re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", s) else None
		)
		self.frappe = types.ModuleType("frappe")
		self.frappe.utils = self.utils
		self.frappe._dict = Row
		self.frappe.parse_json = json.loads
		self.frappe.as_json = lambda value: json.dumps(value, default=str, sort_keys=True)
		self.frappe.db = Mock()
		self.frappe.db.exists.return_value = True
		self.frappe.db.sql.return_value = []
		self.frappe.db.get_value.return_value = None
		self.frappe.get_doc = Mock()
		self.frappe.get_all = Mock(return_value=[])
		self.frappe.session = Row(user="admin@example.test")
		self.frappe.log_error = Mock()
		self.frappe.get_traceback = lambda: "Captured failure"
		self.frappe.get_precision = lambda dt, field: 6 if field == "qty" else 2
		self.frappe.defaults = Row(get_global_default=lambda field: "Nexgen")
		self.notifications = types.ModuleType("nexgen_msp.utils.notifications")
		self.notifications.send = Mock(return_value=Row(name="MAIL-1"))
		self.notifications.hand_to_queue = Mock(return_value=Row(name="MAIL-1"))
		self.notifications.summary_table = lambda rows: str(rows)
		self.notifications.portal_url = lambda route: route
		self.notifications.render = Mock(return_value=("Invoice INV-1", "<p>Your invoice is ready.</p>"))
		notice_tree = ast.parse((ROOT / "nexgen_msp/utils/notifications.py").read_text())
		notice_tree.body = [
			node
			for node in notice_tree.body
			if isinstance(node, (ast.ClassDef, ast.FunctionDef))
			and node.name in ("UncertainDelivery", "delivery_state", "_queue_id")
		]
		exec(compile(notice_tree, "notifications receipt", "exec"), self.notifications.__dict__)
		self.pdf = Row(render=Mock(return_value=b"%PDF-example"))
		utilities_package = types.ModuleType("nexgen_msp.utils")
		utilities_package.notifications = self.notifications
		self.modules = patch.dict(
			sys.modules,
			{
				"nexgen_msp.utils": utilities_package,
				"frappe": self.frappe,
				"frappe.utils": self.utils,
				"nexgen_msp.utils.notifications": self.notifications,
			},
		)
		self.modules.start()
		self.addCleanup(self.modules.stop)
		interval_values = {"getdate": date, "add_days": self.utils.add_days}
		interval_path = ROOT / "nexgen_msp/utils/intervals.py"
		tree = ast.parse(interval_path.read_text())
		tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
		exec(compile(tree, str(interval_path), "exec"), interval_values)
		self.intervals = types.SimpleNamespace(**interval_values)
		self.bridge = Row(submit=Mock(side_effect=lambda invoice: invoice.update(docstatus=1)))
		self.accounting = Row(mark_posted=Mock())
		self.dimensions = Row(
			catalogue=Mock(return_value=[{"fieldname": "project"}]), resolve=lambda value: value
		)
		self.coverage = Row(CHARGED_STATUSES=("Invoiced",), RESERVED_STATUSES=("Approved",))
		values = dict(
			frappe=self.frappe,
			flt=flt,
			getdate=date,
			add_days=self.utils.add_days,
			calendar=calendar,
			datetime=datetime,
			hashlib=hashlib,
			json=json,
			html=html,
			math=math,
			coverage_intervals=self.intervals,
			ValidationError=Refused,
			NotFoundError=Refused,
			ContractService=Row(_guard_admin=lambda: None),
			AccountingDimensionService=self.dimensions,
			ServiceDefinitionService=Row(label_of=lambda item: item),
			erpnext_bridge=self.bridge,
			accounting=self.accounting,
			money=Row(),
			BILLING_UOM="Month",
			coverage_resolver=self.coverage,
			billing_marks=Row(BILLED_TO="NULL"),
		)
		self.B = load_class("nexgen_msp/api/internal/services/billing_service.py", "BillingService", values)
		self.B._guard_admin = lambda: None
		self.E = load_class(
			"nexgen_msp/api/internal/services/invoice_email_service.py",
			"InvoiceEmailService",
			dict(
				frappe=self.frappe,
				BillingService=self.B,
				access=Row(),
				invoice_pdf=self.pdf,
				notifications=self.notifications,
				ValidationError=Refused,
				NotFoundError=Refused,
				now_datetime=self.utils.now_datetime,
				json=json,
				re=re,
				html=html,
				hashlib=hashlib,
				escape=html.escape,
				unescape=html.unescape,
			),
		)

	def run_doc(self, **kwargs):
		return Row(
			name="RUN-1",
			customer="Customer A",
			contract="CON-1",
			currency="USD",
			billing_period_start="2026-09-01",
			billing_period_end="2026-09-30",
			sales_invoice="INV-1",
			sales_order="SO-1",
			total_amount=100,
			docstatus=1,
			status="Invoice Drafted",
			discount_percent=0,
			lines=[],
			add_comment=Mock(),
			save=Mock(),
			db_set=Mock(),
			**kwargs,
		)

	def line(self, **kwargs):
		base = Row(
			name="LINE-1",
			service_assignment="SA-1",
			service_item="Service",
			assignment_scope="User",
			quantity=1,
			unit_rate=100,
			billable_months=1,
			amount=100,
			gross_amount=100,
			discount_percent=0,
			discount_source=None,
			exception_code=None,
			uom_snapshot="User",
			covered_from="2026-09-01",
			covered_to="2026-09-30",
			proration_method="30-Day Convention",
			price_source="Contract",
		)
		base.update(kwargs)
		return base

	def test_notice_supports_user_device_and_customer_grouping(self):
		self.B.billing_contact_email = lambda _: ("accounts@example.test", None)
		for scope in ("User", "Device", "Customer"):
			with self.subTest(scope=scope):
				run = self.run_doc()
				run.lines = [self.line(assignment_scope=scope)]
				result = self.B._notify_customer(run, Row(name="INV-1"), self.B._invoice_groups(run))
				self.assertEqual(result["state"], "Queued")
		self.assertEqual(self.notifications.send.call_count, 3)

	def test_automatic_notice_never_promotes_portal_account(self):
		self.B.billing_contact_email = lambda _: (None, "Missing contact")
		self.B.portal_accounts = lambda _: [{"email": "portal@example.test"}]
		self.B._manual_cc_enabled = lambda: True
		self.assertEqual(self.B._chosen_recipients("Customer A", ["portal@example.test"]), ([], []))

	def test_automatic_notice_has_no_cc_even_when_old_switch_is_enabled(self):
		self.B.billing_contact_email = lambda _: ("accounts@example.test", None)
		self.B.portal_accounts = lambda _: [{"email": "portal@example.test"}]
		self.B._manual_cc_enabled = lambda: True
		self.assertEqual(
			self.B._chosen_recipients("Customer A", ["accounts@example.test", "portal@example.test"]),
			(["accounts@example.test"], []),
		)

	def test_automatic_notice_does_not_describe_an_unknown_queue_as_safe_to_resend(self):
		self.B.billing_contact_email = lambda _: ("accounts@example.test", None)
		self.notifications.send.return_value = self.notifications.UncertainDelivery("Review the queue.")
		run = self.run_doc()
		run.lines = [self.line()]
		result = self.B._notify_customer(run, Row(name="INV-1"), self.B._invoice_groups(run))
		self.assertEqual(result["state"], "Unknown")
		self.assertIn("before", result["error"])
		self.assertNotIn("send it again", result["error"])
		self.assertIsNone(result["attempt"])

	def test_posting_preserves_explicit_terms_and_reports_mail_failure(self):
		run = self.run_doc()
		schedule = [
			Row(invoice_portion=50, due_date="2026-10-15"),
			Row(invoice_portion=50, due_date="2026-11-15"),
		]
		invoice = Row(
			name="INV-1",
			company="Nexgen",
			docstatus=0,
			flags=Row(),
			payment_terms_template="Contract 50/50",
			payment_schedule=schedule,
			due_date="2026-11-15",
		)
		self.frappe.get_doc.side_effect = lambda dt, name, **kw: run if dt == "MSP Billing Run" else invoice
		self.B._accounting_gaps = lambda _: []
		self.B._payment_terms_template = Mock(return_value="Net 15 Days")
		self.B._notify_customer = Mock(side_effect=RuntimeError("mail unavailable"))
		self.B.get_run = lambda name: {"name": name, "invoice_submitted": invoice.docstatus == 1}
		result = self.B.submit_invoice("RUN-1")
		self.assertTrue(result["invoice_submitted"])
		self.assertEqual(result["notification"]["state"], "Unknown")
		self.assertIs(invoice.payment_schedule, schedule)
		self.assertEqual(invoice.payment_terms_template, "Contract 50/50")
		self.assertEqual(invoice.due_date, "2026-11-15")
		self.B._payment_terms_template.assert_not_called()

	def test_new_invoice_fetches_order_terms_when_native_mapping_omits_them(self):
		# ERPNext's mapper deliberately does not map payment_terms_template.
		# Its optional global setting may therefore leave a same-day fallback
		# schedule even though the MSP order carries the agreed payment terms.
		order = Row(
			name="SO-1",
			payment_terms_template="Contract 50/50",
			payment_schedule=[Row(invoice_portion=50), Row(invoice_portion=50)],
		)
		events = []
		invoice = Row(
			payment_terms_template=None,
			payment_schedule=[Row(invoice_portion=100, due_date="2026-09-30")],
			calculate_taxes_and_totals=Mock(
				side_effect=lambda: events.append(("totals", invoice.conversion_rate))
			),
			get_payment_schedule_grand_totals=Mock(side_effect=lambda: events.append("read") or (120, 180)),
			fetch_payment_terms_from_order=Mock(side_effect=lambda *args, **kwargs: events.append("terms")),
		)
		mapper = types.ModuleType("erpnext.selling.doctype.sales_order.sales_order")
		mapper.make_sales_invoice = Mock(return_value=invoice)
		self.dimensions.stamp = Mock(side_effect=lambda doc, _: doc)
		self.bridge.insert = Mock(side_effect=lambda doc, **kwargs: doc)
		with patch.dict(sys.modules, {mapper.__name__: mapper}):
			self.assertIs(self.B._invoice_from_order(order, 1.5), invoice)
		invoice.fetch_payment_terms_from_order.assert_called_once_with(
			"SO-1", "Sales Order", 120, 180, automatically_fetch_payment_terms=True
		)
		self.assertEqual(invoice.posting_date, "2026-09-30")
		self.assertEqual(invoice.conversion_rate, 1.5)
		self.assertEqual(events, [("totals", 1.5), "read", "terms"])
		self.bridge.insert.assert_called_once_with(invoice, ignore_permissions=True)

	def test_legacy_payment_schedule_totals_keep_native_currency_and_advance_semantics(self):
		party_module = types.ModuleType("erpnext.accounts.party")
		party_module.get_party_account_currency = Mock(return_value="USD")
		cases = [
			({}, (120.0, 180.0)),
			({"rounded_total": 0, "base_rounded_total": 0}, (120.25, 180.375)),
			({"write_off_amount": 0.5, "base_write_off_amount": 0.75}, (119.5, 179.25)),
			({"party_account_currency": "CAD", "total_advance": 30}, (100.0, 150.0)),
			({"party_account_currency": "USD", "total_advance": 30}, (90.0, 135.0)),
			({"party_account_currency": None, "total_advance": 30}, (90.0, 135.0)),
		]
		with patch.dict(sys.modules, {party_module.__name__: party_module}):
			for changes, expected in cases:
				with self.subTest(changes=changes):
					invoice = Row(
						doctype="Sales Invoice",
						company="Nexgen",
						party_account_currency="USD",
						company_currency="CAD",
						conversion_rate=1.5,
						grand_total=120.25,
						base_grand_total=180.375,
						rounded_total=120,
						base_rounded_total=180,
						write_off_amount=0,
						base_write_off_amount=0,
						total_advance=0,
						get_party=Mock(return_value=("Customer", "Customer A")),
						precision=lambda field: 2,
					)
					invoice.update(changes)
					self.assertEqual(self.B._payment_schedule_totals(invoice), expected)
		party_module.get_party_account_currency.assert_called_once_with("Customer", "Customer A", "Nexgen")

	def test_legacy_company_currency_property_controls_advance_conversion(self):
		class LegacyInvoice(Row):
			@property
			def company_currency(self):
				return "CAD"

		invoice = LegacyInvoice(
			doctype="Sales Invoice",
			party_account_currency="CAD",
			conversion_rate=1.5,
			grand_total=120,
			base_grand_total=180,
			total_advance=30,
			precision=lambda field: 2,
		)
		self.assertIsNone(invoice.get("company_currency"))
		self.assertEqual(self.B._payment_schedule_totals(invoice), (100.0, 150.0))

	def test_repeated_invoice_creation_returns_existing_under_lock(self):
		run = self.run_doc()
		events = []
		self.frappe.db.sql.side_effect = lambda *a, **kw: events.append("locked") or [run]
		self.frappe.get_doc.side_effect = lambda *a, **kw: events.append("read") or run
		self.B.get_run = lambda name: {"name": name, "sales_invoice": run.sales_invoice}
		self.B._create_order = Mock()
		result = self.B.create_invoice("RUN-1")
		self.assertEqual(result["sales_invoice"], "INV-1")
		self.assertEqual(events[0], "locked")
		self.B._create_order.assert_not_called()

	def test_ambiguous_legacy_discount_is_refused(self):
		run = self.run_doc()
		run.lines = [self.line(), self.line(name="LINE-2", covered_from="2026-09-16", unit_rate=200)]
		self.B._open_run = lambda _: run
		self.B.get_run = lambda _: {}
		with self.assertRaises(Refused):
			self.B.set_line_discount("RUN-1", "SA-1", 20)

	def test_only_selected_segment_keeps_discount_after_revalidation(self):
		run = self.run_doc()
		run.lines = [
			self.line(covered_to="2026-09-15"),
			self.line(name="LINE-2", covered_from="2026-09-16", unit_rate=200, gross_amount=200, amount=200),
		]
		original = [dict(line) for line in run.lines]
		self.B._open_run = lambda _: run
		self.B.get_run = lambda _: {}
		self.B.set_line_discount("RUN-1", "SA-1", 20, segment_id=self.B._segment_id(run.lines[1]))
		self.assertEqual([line.amount for line in run.lines], [100, 160])
		self.B.build_lines = lambda *a, **kw: (original, {"currency": "USD"})
		self.B.revalidate("RUN-1")
		self.assertEqual([line.discount_percent for line in run.lines], [0, 20])
		self.assertEqual([line.amount for line in run.lines], [100, 160])

	def test_credit_availability_does_not_inflate_or_truncate_original_quantity(self):
		for months in (0.167, 0.333, 0.667, 0.000125):
			with self.subTest(months=months):
				line = self.line(billable_months=months)
				detail = dict(
					name="RUN-1",
					customer="Customer A",
					contract="CON-1",
					sales_invoice="INV-1",
					reconstructed=False,
					invoice_submitted=True,
					coverage_evidence=None,
					period_label="September",
					billing_period_start="2026-09-01",
					billing_period_end="2026-09-30",
					currency="USD",
					lines=[line],
				)
				self.B.get_run = lambda _: detail
				result = self.B.creditable_lines("RUN-1")
				self.assertEqual(result["lines"][0]["remaining_months"], months)

	def test_original_revenue_account_and_actual_tax_are_carried(self):
		invoice = Row(
			company="Nexgen",
			conversion_rate=1,
			items=[
				Row(
					name="SII-1",
					item_code="Service",
					rate=100,
					discount_percentage=0,
					income_account="Service Revenue",
					cost_center="Support",
					project="Migration",
					qty=1,
					amount=100,
				)
			],
			taxes=[
				Row(
					charge_type="Actual",
					account_head="Fixed Tax",
					description="Fixed",
					rate=0,
					tax_amount=10,
					cost_center="Support",
					row_id=None,
				)
			],
		)
		self.frappe.get_doc.return_value = invoice
		inherited = self.B._accounting_of("INV-1")
		self.assertEqual(inherited["item"][("Service", 100, 0)]["income_account"], "Service Revenue")
		self.assertEqual(inherited["taxes"][0]["tax_amount"], 10)

	def test_manual_send_accepts_reviewed_external_to_and_cc_and_escapes_message(self):
		invoice = Row(
			name="INV-1", customer="Customer A", customer_name="Customer A", posting_date="2026-09-30"
		)
		self.E._invoice = lambda *a, **kw: invoice
		self.E._attempt_of = Mock(return_value=None)
		self.E._record = Mock()
		result = self.E.send(
			"INV-1",
			request_id="review-1",
			to=["NEW@example.test", "new@example.test"],
			cc=["copy@example.test", "new@example.test"],
			subject="Reviewed invoice",
			message="Hello <script>alert(1)</script>\nPlease review.",
		)
		self.assertEqual(result["to"], ["NEW@example.test"])
		self.assertEqual(result["cc"], ["copy@example.test"])
		queued = self.notifications.hand_to_queue.call_args.kwargs
		self.assertEqual(queued["subject"], "Reviewed invoice")
		self.assertNotIn("<script>", queued["html"])
		self.assertIn("&lt;script&gt;", queued["html"])
		self.assertEqual(queued["attachments"][0]["fcontent"], b"%PDF-example")
		self.frappe.db.set_value.assert_not_called()

	def test_partitioned_months_equal_one_full_charge(self):
		for year, month in ((2026, 2), (2028, 2), (2026, 9), (2026, 7)):
			for method in ("30-Day Convention", "Daily Actual Days", "None"):
				first = datetime.date(year, month, 1)
				last = datetime.date(year, month, calendar.monthrange(year, month)[1])
				assignment = Row(name="SA-1", effective_start_date=first, effective_end_date=None)
				history = []
				blocked = []
				total = 0
				for start, end in (
					(first, first),
					(first + datetime.timedelta(days=1), first + datetime.timedelta(days=5)),
					(first + datetime.timedelta(days=6), last),
				):
					if hasattr(self.B, "_incremental_months"):
						q, _, segments = self.B._incremental_months(
							method, assignment, start, end, [], blocked, history, rate=100, quantity=1
						)
					else:
						q, _ = self.B._billable_months(method, assignment, start, end, [], blocked)
						segments = self.B._billable_segments(assignment, start, end, [], blocked)
					history.append(
						self.line(
							billable_months=q,
							unit_rate=100,
							proration_method=method,
							covered_from=start,
							covered_to=end,
							billable_segments_json=json.dumps(segments),
						)
					)
					blocked.append((start, end))
					total += q
				with self.subTest(month=first, method=method):
					self.assertAlmostEqual(total, 1, places=6)

	def test_build_lines_mixed_rates_match_successive_reserved_runs(self):
		assignment = self.line(
			name="SA-1",
			service_name="Service",
			user_name="Person",
			effective_start_date="2026-09-01",
			effective_end_date=None,
		)
		self.frappe.db.sql.return_value = [assignment]
		self.B.imported_mark = lambda _: None
		self.B._holder_contexts = lambda *a: {}
		self.B._invoiced_in = lambda *a: {}
		self.B._prepaid_before = lambda *a: ([], [], [])
		self.coverage.states = lambda _: {"spoken_for": False}
		self.coverage.unconfirmed_baseline = lambda *a, **kw: []
		stretches = [
			("2026-09-01", "2026-09-04", 100),
			("2026-09-05", "2026-09-08", 200),
			("2026-09-09", "2026-09-12", 100),
			("2026-09-13", "2026-09-30", 200),
		]
		self.B._rate_periods = lambda customer, row, terms, start, end: [
			(max(date(first), date(start)), min(date(last), date(end)), rate, "Contract", None, None, 0)
			for first, last, rate in stretches
			if date(first) <= date(end) and date(last) >= date(start)
		]
		for method in ("30-Day Convention", "Daily Actual Days", "None"):
			with self.subTest(method=method):
				self.B._terms = lambda *a: dict(
					customer="Customer A",
					services=["Service"],
					proration_method=method,
					billing_frequency="Monthly",
					billing_timing="In Arrears",
				)
				held, history = [], []
				self.coverage.coverage_of = lambda *a, **kw: {"SA-1": {"reserved": list(held)}}
				self.B._quantity_history = lambda *a: list(history)
				together, _ = self.B.build_lines("CON-1", "2026-09-01", "2026-09-30")
				separately = []
				for first, last, _rate in stretches:
					rows, _ = self.B.build_lines("CON-1", first, last)
					separately.extend(rows)
					history.extend(rows)
					for row in rows:
						held.extend(self.B._billed_stretches(row))
				self.assertEqual(
					[row["billable_months"] for row in together],
					[row["billable_months"] for row in separately],
				)
				self.assertEqual(flt(sum(row["billable_months"] for row in together), 6), 1)
				self.assertEqual(
					sum(row["amount"] for row in together), sum(row["amount"] for row in separately)
				)

	def credit_source(self, **kwargs):
		source = self.line(
			line="LINE-1",
			service_name="Service",
			user_name="Person",
			client_user="U-1",
			remaining_months=1,
			remaining_amount=100,
			billable_days=30,
			period_days=30,
		)
		source.update(kwargs)
		self.B.creditable_lines = lambda name: dict(
			name=name,
			run=name,
			customer="Customer A",
			contract="CON-1",
			invoice=None,
			reconstructed=True,
			invoice_submitted=False,
			period_start="2026-09-01",
			period_end="2026-09-30",
			currency="USD",
			proration_method="30-Day Convention",
			lines=[source],
			period_label="September",
		)
		return source

	def test_six_credit_pieces_share_one_original_monetary_balance_in_preview_and_save(self):
		self.credit_source()
		selected = [
			{
				"service_assignment": "SA-1",
				"line": "LINE-1",
				"months": 0.166667 if index < 5 else 0.166665,
				"segments": [{"from": f"2026-09-{index * 5 + 1:02d}", "to": f"2026-09-{index * 5 + 5:02d}"}],
			}
			for index in range(6)
		]
		preview = self.B.create_credit_note("RUN-1", lines=selected, dry_run=True, only_unserved=False)
		self.assertEqual(preview["total"], -100)
		self.assertEqual(flt(sum(row["months"] for row in preview["lines"]), 6), -1)
		saved = []
		run = self.run_doc()

		def get_doc(payload, *args, **kwargs):
			if not isinstance(payload, dict):
				return run
			note = Row(payload, name="CREDIT-1", save=Mock())
			note.insert = Mock(return_value=note)
			saved.append(note)
			return note

		self.frappe.get_doc.side_effect = get_doc
		self.B._issue_credit_note = Mock()
		self.B.get_run = lambda _: {}
		self.B.create_credit_note("RUN-1", lines=selected, only_unserved=False)
		self.assertEqual(
			[row["amount"] for row in saved[0].lines], [row["amount"] for row in preview["lines"]]
		)
		self.assertEqual(flt(sum(row["amount"] for row in saved[0].lines), 2), -100)

	def test_split_final_credit_uses_only_remaining_money_after_prior_rounding(self):
		self.credit_source(remaining_months=0.333334, remaining_amount=33.34)
		selected = [
			{
				"service_assignment": "SA-1",
				"line": "LINE-1",
				"months": months,
				"segments": [
					{"from": f"2026-09-{21 + index * 3:02d}", "to": f"2026-09-{23 + index * 3:02d}"}
				],
			}
			for index, months in enumerate((0.111111, 0.111111, 0.111112))
		]
		preview = self.B.create_credit_note("RUN-1", lines=selected, dry_run=True, only_unserved=False)
		self.assertEqual(preview["total"], -33.34)
		self.assertEqual(flt(sum(row["months"] for row in preview["lines"]), 6), -0.333334)

	def test_credit_allocation_keeps_both_dated_and_undated_selected_pieces(self):
		self.credit_source()
		selected = [
			{"service_assignment": "SA-1", "line": "LINE-1", "months": 0.5},
			{
				"service_assignment": "SA-1",
				"line": "LINE-1",
				"months": 0.5,
				"segments": [{"from": "2026-09-16", "to": "2026-09-30"}],
			},
		]
		preview = self.B.create_credit_note("RUN-1", lines=selected, dry_run=True, only_unserved=False)
		self.assertEqual(preview["total"], -100)
		self.assertEqual([row["months"] for row in preview["lines"]], [-0.5, -0.5])

	def test_final_fractional_native_return_keeps_source_and_original_caps(self):
		original = Row(
			name="INV-1",
			company="Nexgen",
			conversion_rate=1,
			net_total=100,
			items=[
				Row(
					name="SII-1",
					item_code="Service",
					rate=100,
					discount_percentage=0,
					qty=1,
					amount=100,
					net_amount=100,
					income_account="Original Revenue",
				)
			],
			taxes=[],
		)
		self.frappe.get_doc.return_value = original
		inherited = self.B._accounting_of("INV-1")
		item = self.B._credited_item(
			"Service", 100, 0, {"months": -0.333334, "amount": -33.34}, "September", "Current Revenue"
		)
		item["sales_invoice_item"] = "SII-1"
		self.frappe.db.sql.side_effect = [
			[Row(sales_invoice_item="SII-1", item_code="Service", quantity=0.666666, amount=66.66)],
			[(66.66,)],
			[],
		]
		rows, _ = self.B._return_against("INV-1", [item], inherited)
		self.assertEqual(len(rows), 2)
		self.assertEqual([row["qty"] for row in rows], [0, -0.333334])
		self.assertEqual([row["rate"] for row in rows], [0.01, 100])
		self.assertEqual(flt(sum(self.B._return_item_amount(row) for row in rows), 2), -33.34)
		self.assertIn("currency rounding", rows[0]["description"])
		for row in rows:
			self.assertEqual(row["sales_invoice_item"], "SII-1")
			self.assertEqual(row["income_account"], "Original Revenue")
			self.assertFalse(any(key.startswith("_msp_") for key in row))
		for amount in (-33.35,):
			too_much = self.B._credited_item(
				"Service", 100, 0, {"months": -0.333334, "amount": amount}, "September", "Current Revenue"
			)
			too_much["sales_invoice_item"] = "SII-1"
			self.frappe.db.sql.side_effect = [
				[Row(sales_invoice_item="SII-1", item_code="Service", quantity=0.666666, amount=66.66)]
			]
			with self.assertRaisesRegex(Refused, "exceeds the remaining"):
				self.B._return_against("INV-1", [too_much], inherited)
		for changed in ({"rate": 101}, {"item_code": "Different service"}):
			self.frappe.db.sql.side_effect = [[]]
			with self.assertRaisesRegex(Refused, "pricing changed"):
				self.B._return_against("INV-1", [{**rows[1], **changed}], inherited)
		inflated = self.B._credited_item(
			"Service", 100, 0, {"months": -0.5, "amount": -75}, "September", "Current Revenue"
		)
		inflated["sales_invoice_item"] = "SII-1"
		self.frappe.db.sql.side_effect = [[]]
		with self.assertRaisesRegex(Refused, "more than a currency rounding residue"):
			self.B._return_against("INV-1", [inflated], inherited)

	def test_native_row_caps_include_all_selected_groups(self):
		original = Row(
			name="INV-1",
			company="Nexgen",
			conversion_rate=1,
			net_total=100,
			items=[
				Row(
					name="SII-1",
					item_code="Service",
					rate=100,
					discount_percentage=0,
					qty=1,
					amount=100,
					net_amount=100,
					income_account="Revenue",
				)
			],
			taxes=[],
		)
		self.frappe.get_doc.return_value = original
		inherited = self.B._accounting_of("INV-1")
		self.frappe.db.sql.side_effect = [[]]
		with self.assertRaisesRegex(Refused, "exceeds the remaining"):
			self.B._return_against(
				"INV-1",
				[
					{"item_code": "Service", "sales_invoice_item": "SII-1", "rate": 100, "qty": -0.6},
					{"item_code": "Service", "sales_invoice_item": "SII-1", "rate": 100, "qty": -0.6},
				],
				inherited,
			)

	def test_return_comparison_preserves_fractional_quantity_and_rounding_amount(self):
		run = self.run_doc(credit_note_of="ORIGINAL", standalone_credit=False)
		run.lines = [self.line(billable_months=-0.333334, amount=-33.34)]
		self.frappe.get_all.return_value = [
			Row(item_code="Service", qty=0, amount=-0.01, uom="Month"),
			Row(item_code="Service", qty=-0.333334, amount=-33.33, uom="Month"),
		]
		self.assertEqual(self.B._item_differences(run), [])

	def test_suspensions_and_credited_quantity_do_not_break_month_cap(self):
		assignment = Row(name="SA-1", effective_start_date="2026-09-01", effective_end_date=None)
		pause = [Row(suspended_on="2026-09-06", resumed_on="2026-09-11")]
		q1, _, spans1 = self.B._incremental_months(
			"30-Day Convention", assignment, "2026-09-01", "2026-09-03", pause, [], [], 100, 1
		)
		history = [
			self.line(billable_months=q1, covered_to="2026-09-03", billable_segments_json=json.dumps(spans1))
		]
		q2, _, spans2 = self.B._incremental_months(
			"30-Day Convention",
			assignment,
			"2026-09-01",
			"2026-09-30",
			pause,
			[("2026-09-01", "2026-09-03")],
			history,
			100,
			1,
		)
		self.assertAlmostEqual(q1 + q2, 0.833, places=6)
		self.assertEqual(sum((date(part["to"]) - date(part["from"])).days + 1 for part in spans2), 22)
		# A posted/reserved return reduces the charged quantity, never the monthly cap.
		history.append(self.line(billable_months=-0.067, covered_from="2026-09-01", covered_to="2026-09-02"))
		remaining, _, _ = self.B._incremental_months(
			"30-Day Convention",
			assignment,
			"2026-09-04",
			"2026-09-30",
			pause,
			[("2026-09-01", "2026-09-03")],
			history,
			100,
			1,
		)
		self.assertLessEqual(q1 - 0.067 + remaining, 0.8330001)

	def test_incremental_legacy_allocation_cannot_exceed_cap_by_rounding(self):
		assignment = Row(name="SA-1", effective_start_date="2026-09-01", effective_end_date=None)
		history = [self.line(billable_months=0.1665, covered_to="2026-09-01")]
		remaining, _, _ = self.B._incremental_months(
			"30-Day Convention",
			assignment,
			"2026-09-02",
			"2026-09-30",
			[],
			[("2026-09-01", "2026-09-01")],
			history,
			100,
			1,
		)
		self.assertEqual(remaining, 0.8335)
		self.assertEqual(remaining + 0.1665, 1)

	def test_changed_segment_cannot_silently_move_a_manual_discount(self):
		run = self.run_doc()
		run.lines = [self.line(discount_percent=20, discount_source="Manual")]
		self.B._open_run = lambda _: run
		self.B.build_lines = lambda *a, **kw: ([self.line(unit_rate=200)], {"currency": "USD"})
		with self.assertRaisesRegex(Refused, "changed coverage or pricing"):
			self.B.revalidate("RUN-1")
		self.assertEqual(run.lines[0].discount_percent, 20)
		run.save.assert_not_called()

	def test_credit_source_metadata_stays_with_the_selected_split_line(self):
		first = self.line(
			line="LINE-1", billable_months=0.167, amount=167, unit_rate=1000, covered_to="2026-09-15"
		)
		second = self.line(
			line="LINE-2", billable_months=0.333, amount=666, unit_rate=2000, covered_from="2026-09-16"
		)
		credit = Row(
			service_assignment="SA-1",
			months=-0.067,
			amount=-134,
			billable_segments_json=json.dumps([{"source_line": "LINE-2"}]),
		)
		self.frappe.db.sql.return_value = [credit]
		self.B.get_run = lambda _: dict(
			name="RUN-1",
			customer="Customer A",
			contract="CON-1",
			sales_invoice="INV-1",
			reconstructed=False,
			invoice_submitted=True,
			coverage_evidence=None,
			period_label="September",
			billing_period_start="2026-09-01",
			billing_period_end="2026-09-30",
			currency="USD",
			lines=[first, second],
		)
		rows = self.B.creditable_lines("RUN-1")["lines"]
		self.assertEqual([row["remaining_months"] for row in rows], [0.167, 0.266])
		self.assertEqual([row["remaining_amount"] for row in rows], [167, 532])

	def test_tiny_high_rate_return_keeps_the_original_quantity(self):
		item = self.B._credited_item(
			"Service", 1000000, 0, {"months": -0.000125, "amount": -125}, "September", "Revenue"
		)
		self.assertEqual(item["qty"], -0.000125)
		self.assertEqual(item["qty"] * item["rate"], -125)

	def test_fixed_tax_partitions_reconcile_with_full_return(self):
		first = self.B._fixed_tax_credit(10, 100, 0, 33.33, 0)
		second = self.B._fixed_tax_credit(10, 100, 33.33, 33.33, first)
		final = self.B._fixed_tax_credit(10, 100, 66.66, 33.34, first + second)
		self.assertEqual([first, second, final], [-3.33, -3.34, -3.33])
		self.assertEqual(first + second + final, -10)
		self.assertEqual(self.B._fixed_tax_credit(10, 100, 100, 100, -10), 0)
		self.assertEqual(self.B._fixed_tax_credit(-10, 100, 0, 50, 0), 5)

	def test_return_uses_native_original_row_and_cannot_exceed_prior_return_balance(self):
		original = Row(
			name="INV-1",
			company="Nexgen",
			conversion_rate=1,
			net_total=100,
			items=[
				Row(
					name="SII-1",
					item_code="Service",
					rate=100,
					discount_percentage=0,
					qty=1,
					amount=100,
					net_amount=100,
					income_account="Special Revenue",
					cost_center="Support",
					project="Project A",
				)
			],
			taxes=[
				Row(
					charge_type="Actual",
					account_head="Tax",
					description="Fixed",
					tax_amount=10,
					rate=0,
					cost_center="Support",
				)
			],
		)
		self.frappe.get_doc.return_value = original
		inherited = self.B._accounting_of("INV-1")
		self.frappe.db.sql.side_effect = [[], [(0,)], []]
		rows, taxes = self.B._return_against(
			"INV-1", [{"item_code": "Service", "rate": 100, "qty": -0.25}], inherited
		)
		self.assertEqual(rows[0]["income_account"], "Special Revenue")
		self.assertEqual(rows[0]["sales_invoice_item"], "SII-1")
		self.assertEqual(rows[0]["project"], "Project A")
		self.assertEqual(taxes[0]["tax_amount"], -2.5)
		self.frappe.db.sql.side_effect = [
			[Row(sales_invoice_item="SII-1", item_code="Service", quantity=0.9, amount=90)]
		]
		with self.assertRaisesRegex(Refused, "exceeds the remaining"):
			self.B._return_against("INV-1", [{"item_code": "Service", "rate": 100, "qty": -0.25}], inherited)

	def test_ambiguous_original_invoice_account_is_refused(self):
		original = Row(
			company="Nexgen",
			conversion_rate=1,
			items=[
				Row(
					name="SII-1",
					item_code="Service",
					rate=100,
					discount_percentage=0,
					income_account="Revenue A",
				),
				Row(
					name="SII-2",
					item_code="Service",
					rate=100,
					discount_percentage=0,
					income_account="Revenue B",
				),
			],
		)
		self.frappe.get_doc.return_value = original
		inherited = self.B._accounting_of("INV-1")
		self.assertIsNone(inherited["item"][("Service", 100, 0)])
		with self.assertRaisesRegex(Refused, "ambiguous"):
			self.B._return_against("INV-1", [{"item_code": "Service", "rate": 100, "qty": -0.25}], inherited)

	def test_manual_send_validation_stops_before_pdf_or_queue(self):
		self.E._invoice = lambda *a, **kw: Row(name="INV-1")
		valid = dict(
			name="INV-1",
			request_id="review-1",
			to=["a@example.test"],
			cc=[],
			subject="Invoice",
			message="Please review.",
		)
		for changed in (
			{"to": []},
			{"to": ["bad address"]},
			{"to": ["a@example.test\rBcc: b@example.test"]},
			{"subject": "Invoice\nBcc: leak@example.test"},
			{"message": ""},
			{"request_id": None},
		):
			with self.subTest(changed=changed), self.assertRaises(Refused):
				self.E.send(**{**valid, **changed})
		self.pdf.render.assert_not_called()
		self.notifications.hand_to_queue.assert_not_called()

	def test_manual_replay_never_requeues_or_rerenders_pdf(self):
		self.E._invoice = lambda *a, **kw: Row(name="INV-1")
		prior = dict(
			invoice="INV-1",
			request_id="repeat-1",
			state="Queued",
			to=["a@example.test"],
			cc=[],
			attempt="MAIL-1",
		)
		self.E._attempt_of = lambda *a: prior
		result = self.E.send(
			"INV-1",
			request_id="repeat-1",
			to=["a@example.test"],
			cc=[],
			subject="Invoice",
			message="Please review.",
		)
		self.assertTrue(result["repeated"])
		self.pdf.render.assert_not_called()
		self.notifications.hand_to_queue.assert_not_called()

	def test_queue_or_pdf_failure_is_recorded_as_failed(self):
		self.E._invoice = lambda *a, **kw: Row(name="INV-1")
		self.E._attempt_of = lambda *a: None
		self.E._record = Mock()
		self.notifications.hand_to_queue.side_effect = RuntimeError("mail down")
		result = self.E.send(
			"INV-1",
			request_id="failure-1",
			to=["a@example.test"],
			cc=[],
			subject="Invoice",
			message="Please review.",
		)
		self.assertEqual(result["state"], "Failed")
		self.assertIn("invoice is unchanged", result["error"])
		self.assertEqual(self.E._record.call_args.args[1]["state"], "Failed")
		self.frappe.db.rollback.assert_called_once_with(save_point="invoice_email_queue")
		self.frappe.db.commit.assert_called_once()

	def test_manual_replay_reads_the_audit_with_a_current_locking_read(self):
		self.E._invoice = lambda *a, **kw: Row(name="INV-1", customer="Customer A")
		attempt = dict(
			invoice="INV-1",
			attempt="MAIL-1",
			request_id="retry-current",
			state="Queued",
			to=["accounts@example.test"],
			cc=[],
			on="2026-09-30 12:00:00",
		)
		said = Row(
			content="[invoice-email] " + html.escape(json.dumps(attempt)), creation="2026-09-30 12:00:00"
		)
		# The ordinary consistent read is stale after another transaction wins the
		# invoice lock. A current locking read sees the newly committed audit.
		self.frappe.get_all.return_value = []
		self.frappe.db.sql.side_effect = (
			lambda sql, *a, **kw: [said] if "tabComment" in sql and "for update" in sql.lower() else []
		)
		result = self.E.send(
			name="INV-1",
			to=["accounts@example.test"],
			cc=[],
			subject="Invoice",
			message="Reviewed message",
			request_id="retry-current",
		)
		self.assertTrue(result["repeated"])
		self.pdf.render.assert_not_called()
		self.notifications.hand_to_queue.assert_not_called()

	def test_automatic_invoice_rule_rejects_configured_cc_and_bcc(self):
		values = dict(frappe=self.frappe)
		rules = load_class("nexgen_msp/api/internal/services/notification_registry.py", "RULES", values)
		registry = Row(rule=lambda key: rules.get(key), copy_sources=lambda key: rules[key]["copies"])
		policy = load_class(
			"nexgen_msp/api/internal/services/notification_recipient_policy_service.py",
			"NotificationRecipientPolicyService",
			dict(frappe=self.frappe, registry=registry, access=Row(), ValidationError=Refused),
		)
		policy.rows = lambda key: [
			Row(email="copy@example.test", kind="CC", enabled=1),
			Row(email="hidden@example.test", kind="BCC", enabled=1),
		]
		policy._bounded = lambda channels, customer, skipped: {
			"to": channels["To"],
			"cc": channels["CC"],
			"bcc": channels["BCC"],
			"skipped": skipped,
		}
		result = policy.resolve(
			"invoice_issued", ["accounts@example.test"], cc=["injected@example.test"], customer="Customer A"
		)
		self.assertEqual(result["to"], ["accounts@example.test"])
		self.assertEqual(result["cc"], [])
		self.assertEqual(result["bcc"], [])
		self.assertEqual(len(result["skipped"]), 3)

	def test_new_customer_segments_retain_distinct_native_invoice_rows(self):
		run = self.run_doc()
		run.lines = [
			self.line(name="LINE-1", service_assignment="SA-1", assignment_scope="Customer"),
			self.line(name="LINE-2", service_assignment="SA-2", assignment_scope="Customer"),
		]
		order = Row(items=[Row(name="SOI-1"), Row(name="SOI-2")])
		invoice = Row(
			items=[Row(name="SII-2", so_detail="SOI-2", qty=1), Row(name="SII-1", so_detail="SOI-1", qty=1)]
		)
		self.B._link_invoice_lines(run, order, invoice, self.B._invoice_groups(run))
		writes = self.frappe.db.set_value.call_args_list
		self.assertEqual(json.loads(writes[0].args[3])[-1]["sales_invoice_item"], "SII-1")
		self.assertEqual(json.loads(writes[1].args[3])[-1]["sales_invoice_item"], "SII-2")

	def test_native_row_reference_disambiguates_same_service_and_rate_accounts(self):
		original = Row(
			company="Nexgen",
			conversion_rate=1,
			net_total=200,
			items=[
				Row(
					name="SII-1",
					item_code="Service",
					rate=100,
					discount_percentage=0,
					qty=1,
					amount=100,
					income_account="Revenue A",
				),
				Row(
					name="SII-2",
					item_code="Service",
					rate=100,
					discount_percentage=0,
					qty=1,
					amount=100,
					income_account="Revenue B",
				),
			],
		)
		self.frappe.get_doc.return_value = original
		inherited = self.B._accounting_of("INV-1")
		self.frappe.db.sql.side_effect = [[], [(0,)], []]
		rows, _ = self.B._return_against(
			"INV-1",
			[{"item_code": "Service", "rate": 100, "qty": -0.25, "sales_invoice_item": "SII-2"}],
			inherited,
		)
		self.assertEqual(rows[0]["income_account"], "Revenue B")
		self.assertEqual(rows[0]["sales_invoice_item"], "SII-2")

	def test_dated_credit_quantity_is_allocated_only_to_its_own_month(self):
		source = self.line(
			line="LINE-1", covered_from="2026-07-01", covered_to="2026-09-30", billable_months=3
		)
		stored = self.B._credit_segments(source, 0.2, [{"from": "2026-09-25", "to": "2026-09-30"}])
		credit = self.line(billable_months=-0.2, billable_segments_json=json.dumps(stored))
		self.assertEqual(self.B._month_quantities(credit), {date("2026-09-01"): -0.2})
		self.assertEqual(self.B._credit_source(credit), "LINE-1")

	def test_fixed_due_date_is_preserved_and_missing_terms_receive_the_default(self):
		for explicit in ("2026-12-31", None):
			run = self.run_doc()
			invoice = Row(
				name="INV-1",
				company="Nexgen",
				docstatus=0,
				flags=Row(),
				payment_terms_template=None,
				payment_schedule=[],
				due_date=explicit,
			)
			self.frappe.get_doc.side_effect = (
				lambda dt, name, **kw: run if dt == "MSP Billing Run" else invoice
			)
			self.B._accounting_gaps = lambda _: []
			self.B._payment_terms_template = Mock(return_value="Net 15 Days")
			self.B.get_run = lambda name: {"name": name, "invoice_submitted": invoice.docstatus == 1}
			self.B.submit_invoice("RUN-1", notify=0)
			if explicit:
				self.B._payment_terms_template.assert_not_called()
				self.assertEqual(invoice.due_date, explicit)
			else:
				self.assertEqual(invoice.payment_terms_template, "Net 15 Days")

	def test_undated_unused_credits_deduct_once_from_the_unused_entitlement(self):
		source = self.line(line="LINE-1", billable_months=1, amount=100)
		self.B.get_run = lambda _: dict(
			name="RUN-1",
			customer="Customer A",
			contract="CON-1",
			sales_invoice="INV-1",
			reconstructed=False,
			invoice_submitted=True,
			coverage_evidence=None,
			period_label="September",
			billing_period_start="2026-09-01",
			billing_period_end="2026-09-30",
			currency="USD",
			lines=[source],
		)
		self.frappe.db.get_value.side_effect = (
			lambda dt, name, fields, **kw: "In Advance" if fields == "billing_timing" else None
		)
		self.B._was_replaced = lambda _: False
		for ended, credited, expected in [
			("2026-08-31", 0.3, 0.7),
			("2026-09-15", 0.2, 0.3),
			("2026-09-24", 0.2, 0),
		]:
			with self.subTest(ended=ended, credited=credited):
				self.frappe.get_all.side_effect = (
					lambda dt, **kw: [Row(name="SA-1", effective_end_date=ended)]
					if dt == "MSP Service Assignment"
					else []
				)
				self.frappe.db.sql.return_value = [
					Row(
						service_assignment="SA-1",
						months=-credited,
						amount=-credited * 100,
						billable_segments_json=json.dumps([{"source_line": "LINE-1"}]),
					)
				]
				line = self.B.creditable_lines("RUN-1")["lines"][0]
				self.assertEqual(line["remaining_months"], 1 - credited)
				self.assertEqual((line["owed_back"] or {}).get("months", 0), expected)

	def test_unused_credit_preserves_a_tiny_remaining_quantity(self):
		source = self.line(line="LINE-1", billable_months=0.000125, amount=125, unit_rate=1000000)
		self.B._was_replaced = lambda _: False
		owed = self.B._unused_after_billing(
			source, "2026-09-01", "2026-09-30", "30-Day Convention", 0.000125, {"SA-1": "2026-08-31"}, [], {}
		)
		self.assertEqual(owed["months"], 0.000125)


if __name__ == "__main__":
	unittest.main()
