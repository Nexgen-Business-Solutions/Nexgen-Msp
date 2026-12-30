"""Financial acceptance regressions for the MSP billing corrections.

Run only on an isolated ERPNext test site. These tests create and tear down synthetic
accounting documents. They are intentionally separate from the offline boundary tests.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event, Lock
from unittest.mock import patch

import frappe
from frappe.utils import add_days, flt, getdate

from nexgen_msp.api.internal.services.billing_service import BillingService
from nexgen_msp.utils import notifications
from nexgen_msp.utils.errors import ValidationError as ServiceRefused
from .test_billing_history import BillingHistoryCase
from .test_billing_operations import CreditCase


class TestCumulativeBillingQuantities(BillingHistoryCase):
    def test_one_run_with_four_price_pieces_has_one_month_of_entitlement(self):
        start, end = next(self.month(back=back) for back in range(1, 13)
                          if getdate(self.month(back=back)[1]).day == 30)
        service = self.offering('RATES', rate=100, valid_from=start, valid_upto=str(add_days(start, 3)))
        self.price(service, 200, valid_from=str(add_days(start, 4)), valid_upto=str(add_days(start, 7)))
        self.price(service, 100, valid_from=str(add_days(start, 8)), valid_upto=str(add_days(start, 11)))
        self.price(service, 200, valid_from=str(add_days(start, 12)), valid_upto=end)
        self.running(service, client_user=self.john)
        frappe.db.set_value('MSP Contract', self.contract, 'proration_method', '30-Day Convention')
        frappe.db.commit()
        run = self.drawn(start=start, end=end)
        rows = self.lines_of(run)
        self.assertEqual([row.billable_months for row in rows], [.167, .166, .166, .501])
        self.assertEqual(flt(sum(row.billable_months for row in rows), 6), 1)
        self.assertEqual(flt(sum(row.amount for row in rows), 2), 166.70)

    def test_reserved_partitions_cannot_charge_more_than_a_full_month(self):
        service = self.offering('CUM', rate=300)
        self.running(service, client_user=self.john)
        start, end = self.month()
        frappe.db.set_value('MSP Contract', self.contract, 'proration_method', '30-Day Convention')
        frappe.db.commit()
        first = self.drawn(start=start, end=start)
        rest = self.drawn(start=start, end=end)
        charged = self.lines_of(first) + self.lines_of(rest)
        self.assertEqual(flt(sum(row.billable_months for row in charged if not row.exception_code), 6), 1)
        self.assertEqual(flt(sum(row.amount for row in charged if not row.exception_code), 2), 300)

    def test_split_discount_survives_real_revalidation_and_invoice_grouping(self):
        start, end = self.month()
        middle = str(add_days(start, 14))
        service = self.offering('SPLIT', rate=100, valid_upto=middle)
        self.price(service, 200, valid_from=str(add_days(middle, 1)))
        self.running(service, client_user=self.john)
        run = self.drawn(start=start, end=end)
        rows = self.lines_of(run)
        self.assertEqual(len(rows), 2)
        selected = rows[1].segment_id
        BillingService.set_line_discount(name=run, service_assignment=rows[1].service_assignment,
                                         segment_id=selected, discount_percent=20)
        BillingService.revalidate(run)
        rebuilt = self.lines_of(run)
        self.assertEqual([row.discount_percent for row in rebuilt], [0, 20])
        self.assertEqual(rebuilt[1].segment_id, selected)
        BillingService.approve(run)
        grouped = BillingService._invoice_groups(frappe.get_doc('MSP Billing Run', run))
        self.assertEqual(sorted(key[2] for key in grouped), [0, 20])


class TestAccountingCorrectionIntegration(CreditCase):
    def prepared(self):
        self.billed_ahead()
        start, end = self.month()
        run = self.drawn(start=start, end=end)
        BillingService.approve(run)
        return run

    def test_two_database_sessions_create_exactly_one_order_invoice_pair(self):
        run = self.prepared()
        site, sites_path = frappe.local.site, frappe.local.sites_path
        entered, release, second_started, second_order = Event(), Event(), Event(), Event()
        counter_lock = Lock()
        calls = []
        real_create_order = BillingService._create_order

        def held_order(*args, **kwargs):
            with counter_lock:
                calls.append(1)
                if len(calls) > 1:
                    second_order.set()
            entered.set()
            if not release.wait(20):
                raise AssertionError('Test did not release the first order creation')
            return real_create_order(*args, **kwargs)

        def create(second=False):
            frappe.init(site=site, sites_path=sites_path)
            frappe.connect()
            frappe.set_user('Administrator')
            frappe.flags.in_test = True
            frappe.flags.mute_emails = True
            try:
                if second:
                    second_started.set()
                return BillingService.create_invoice(run)['sales_invoice']
            except Exception:
                frappe.db.rollback()
                raise
            finally:
                frappe.destroy()

        with patch.object(BillingService, '_create_order', side_effect=held_order):
            with ThreadPoolExecutor(max_workers=2) as workers:
                first = workers.submit(create)
                try:
                    self.assertTrue(entered.wait(20))
                    other = workers.submit(create, True)
                    self.assertTrue(second_started.wait(20))
                    # The second database session must wait at the run's row lock,
                    # not reach order creation while the first transaction holds it.
                    self.assertFalse(second_order.wait(0.5))
                finally:
                    release.set()
                names = [first.result(timeout=60), other.result(timeout=60)]
        frappe.db.rollback()
        self.assertEqual(len(calls), 1)
        self.assertEqual(names[0], names[1])
        self.assertEqual(frappe.db.count('Sales Order', {'customer': self.customer}), 1)
        self.assertEqual(frappe.db.count('Sales Invoice', {'customer': self.customer}), 1)
        self.assertEqual(BillingService.create_invoice(run)['sales_invoice'], names[0])

    def test_failed_draft_creation_rolls_back_the_order_then_retry_creates_one_pair(self):
        run = self.prepared()
        with patch.object(BillingService, '_invoice_from_order', side_effect=RuntimeError('Injected interruption')):
            with self.assertRaisesRegex(RuntimeError, 'Injected interruption'):
                BillingService.create_invoice(run)
        # A failed HTTP transaction rolls back; reproduce that boundary explicitly.
        frappe.db.rollback()
        self.assertEqual(frappe.db.count('Sales Order', {'customer': self.customer}), 0)
        result = BillingService.create_invoice(run)
        self.assertTrue(result['sales_invoice'])
        self.assertEqual(frappe.db.count('Sales Order', {'customer': self.customer}), 1)
        self.assertEqual(frappe.db.count('Sales Invoice', {'customer': self.customer}), 1)

    def test_posted_invoice_survives_notification_failure_and_keeps_installments(self):
        run = self.prepared()
        BillingService.create_invoice(run)
        name = frappe.db.get_value('MSP Billing Run', run, 'sales_invoice')
        invoice = frappe.get_doc('Sales Invoice', name)
        invoice.flags.ignore_permissions = True
        invoice.payment_terms_template = None
        invoice.set('payment_schedule', [
            {'invoice_portion': 50, 'due_date': add_days(invoice.posting_date, 30)},
            {'invoice_portion': 50, 'due_date': add_days(invoice.posting_date, 60)},
        ])
        invoice.due_date = add_days(invoice.posting_date, 60)
        invoice.save()
        before = [(str(row.due_date), row.invoice_portion) for row in invoice.payment_schedule]
        with patch.object(BillingService, '_notify_customer', side_effect=RuntimeError('Captured queue failure')):
            result = BillingService.submit_invoice(run, notify=1)
        self.assertTrue(result['invoice_submitted'])
        self.assertEqual(result['notification']['state'], 'Failed')
        self.assertEqual(BillingService.get_run(run)['notification']['state'], 'Failed')
        invoice.reload()
        self.assertEqual([(str(row.due_date), row.invoice_portion) for row in invoice.payment_schedule], before)
        with patch.object(notifications, 'send') as sender:
            again = BillingService.submit_invoice(run, notify=1)
        self.assertTrue(again['invoice_submitted'])
        sender.assert_not_called()

    def account(self, suffix, like, kind):
        company = frappe.defaults.get_global_default('company')
        parent = frappe.db.get_value('Account', like, 'parent_account')
        doc = frappe.get_doc({'doctype': 'Account', 'account_name': f'ZZTEST {suffix} {self.tag}',
                              'company': company, 'parent_account': parent, 'is_group': 0, 'account_type': kind})
        doc.insert(ignore_permissions=True)
        return self.track('Account', doc.name)

    def test_partial_then_full_return_reconciles_original_revenue_and_fixed_tax(self):
        run = self.prepared()
        BillingService.create_invoice(run)
        invoice_name = frappe.db.get_value('MSP Billing Run', run, 'sales_invoice')
        invoice = frappe.get_doc('Sales Invoice', invoice_name)
        company = invoice.company
        income = self.account('Revenue', frappe.db.get_value('Company', company, 'default_income_account'), 'Income Account')
        tax = self.account('Fixed tax', frappe.db.get_value('Company', company, 'default_receivable_account'), 'Tax')
        invoice.flags.ignore_permissions = True
        invoice.items[0].income_account = income
        invoice.set('taxes', [{'charge_type': 'Actual', 'account_head': tax, 'description': 'Fixed tax', 'tax_amount': 10,
                               'cost_center': invoice.items[0].cost_center}])
        invoice.save()
        BillingService.submit_invoice(run, notify=0)
        original_item = invoice.items[0].name
        source = BillingService.creditable_lines(run)['lines'][0]
        returns = []
        for months in (0.333, 0.667):
            credited = BillingService.create_credit_note(name=run, reason='ZZTEST accounting reconciliation', only_unserved=False,
                lines=[{'service_assignment': source['service_assignment'], 'line': source['line'], 'months': months}])
            self.track('MSP Billing Run', credited['name'])
            note = frappe.get_doc('Sales Invoice', credited['sales_invoice'])
            self.assertEqual(note.items[0].sales_invoice_item, original_item)
            self.assertEqual(note.items[0].income_account, income)
            self.assertEqual(note.items[0].cost_center, invoice.items[0].cost_center)
            BillingService.submit_invoice(credited['name'], notify=0)
            returns.append(note.name)
        self.assertEqual(BillingService.creditable_lines(run)['lines'][0]['remaining_months'], 0)
        self.assertEqual(flt(sum(frappe.get_doc('Sales Invoice', name).taxes[0].tax_amount for name in returns), 2), -10)
        for account in (income, tax):
            balance = frappe.db.sql('''select coalesce(sum(debit-credit),0) from `tabGL Entry`
                where voucher_no in %(invoices)s and account=%(account)s and is_cancelled=0''',
                {'invoices': tuple([invoice_name] + returns), 'account': account})[0][0]
            self.assertEqual(flt(balance, 2), 0, account)


class TestExactCreditRounding(CreditCase):
    RATE = 100.0

    @contextmanager
    def native_quantity_precision(self, precision):
        """A disposable-site fixture, never an application schema migration."""
        from frappe.custom.doctype.property_setter.property_setter import make_property_setter

        name = frappe.db.get_value('Property Setter', {
            'doc_type': 'Sales Invoice Item', 'field_name': 'qty', 'property': 'precision'}, 'name')
        previous = frappe.get_doc('Property Setter', name) if name else None
        old_value = previous.value if previous else None
        setter = previous or make_property_setter('Sales Invoice Item', 'qty', 'precision', str(precision), 'Int')
        if previous:
            setter.value = str(precision)
            setter.save(ignore_permissions=True)
        frappe.clear_cache(doctype='Sales Invoice Item')
        frappe.db.commit()
        try:
            yield
        finally:
            frappe.db.rollback()
            if previous:
                setter.reload()
                setter.value = old_value
                setter.save(ignore_permissions=True)
            else:
                frappe.delete_doc('Property Setter', setter.name, ignore_permissions=True)
            frappe.clear_cache(doctype='Sales Invoice Item')
            frappe.db.commit()

    def posted_month(self):
        self.billed_ahead()
        # FIFO exercises ERPNext's original-rate ceiling; Moving Average would conceal
        # an invalid attempt to return the last cent by raising the service row's rate.
        frappe.db.set_value('Item', self.service, 'valuation_method', 'FIFO')
        frappe.clear_document_cache('Item', self.service)
        start, end = next(self.month(back=back) for back in range(1, 13)
                          if getdate(self.month(back=back)[1]).day == 30)
        run = self.drawn(start=start, end=end)
        BillingService.approve(run)
        BillingService.create_invoice(run)
        invoice = frappe.get_doc('Sales Invoice', frappe.db.get_value('MSP Billing Run', run, 'sales_invoice'))
        self.assertEqual(invoice.items[0].qty, 1)
        self.assertEqual(invoice.items[0].rate, 100)
        self.assertEqual(invoice.items[0].amount, 100)
        parent = frappe.db.get_value('Account', invoice.debit_to, 'parent_account')
        tax_account = frappe.get_doc({'doctype': 'Account', 'account_name': f'ZZTEST Rounding tax {self.tag}',
            'company': invoice.company, 'parent_account': parent, 'is_group': 0, 'account_type': 'Tax'})
        tax_account.insert(ignore_permissions=True)
        self.track('Account', tax_account.name)
        invoice.set('taxes', [{'charge_type': 'Actual', 'account_head': tax_account.name,
            'description': 'Fixed tax', 'tax_amount': 10, 'cost_center': invoice.items[0].cost_center}])
        invoice.save(ignore_permissions=True)
        BillingService.submit_invoice(run, notify=0)
        return run, invoice, tax_account.name

    def assert_reconciled(self, run, original, returns, tax):
        source = BillingService.creditable_lines(run)['lines'][0]
        self.assertEqual(source['remaining_months'], 0)
        self.assertEqual(source['remaining_amount'], 0)
        for account in (original.items[0].income_account, tax):
            balance = frappe.db.sql('''select coalesce(sum(debit-credit),0) from `tabGL Entry`
                where voucher_no in %(invoices)s and account=%(account)s and is_cancelled=0''',
                {'invoices': tuple([original.name] + returns), 'account': account})[0][0]
            self.assertEqual(flt(balance, 2), 0, account)

    def test_six_selected_pieces_return_exactly_the_original_money(self):
        run, original, tax = self.posted_month()
        source = BillingService.creditable_lines(run)['lines'][0]
        start = frappe.db.get_value('MSP Billing Run', run, 'billing_period_start')
        selected = [{'service_assignment': source['service_assignment'], 'line': source['line'],
            'months': .166667 if index < 5 else .166665,
            'segments': [{'from': str(add_days(start, index * 5)), 'to': str(add_days(start, index * 5 + 4))}]}
            for index in range(6)]
        preview = BillingService.create_credit_note(run, lines=selected, only_unserved=False, dry_run=True)
        self.assertEqual(preview['total'], -100)
        credited = BillingService.create_credit_note(run, lines=selected, only_unserved=False,
                                                     reason='ZZTEST six-piece monetary allocation')
        self.track('MSP Billing Run', credited['name'])
        note = frappe.get_doc('Sales Invoice', credited['sales_invoice'])
        self.assertEqual(flt(sum(row.qty for row in note.items), 6), -1)
        self.assertEqual(flt(sum(row.amount for row in note.items), 2), -100)
        self.assertTrue(all(row.sales_invoice_item == original.items[0].name for row in note.items))
        BillingService.submit_invoice(credited['name'], notify=0)
        self.assert_reconciled(run, original, [note.name], tax)

    def test_fifo_final_fractional_return_reconciles_quantity_money_and_gl(self):
        # Six decimal places are an explicit native configuration prerequisite for
        # this quantity, not a global change MSP is allowed to impose on ERP billing.
        with self.native_quantity_precision(6):
            self.check_fifo_fractional_remainder()

    def test_default_native_precision_supports_an_exact_partial_credit(self):
        run, original, _tax = self.posted_month()
        source = BillingService.creditable_lines(run)['lines'][0]
        credited = BillingService.create_credit_note(run, only_unserved=False,
            reason='ZZTEST default native precision',
            lines=[{'service_assignment': source['service_assignment'], 'line': source['line'], 'months': .25}])
        self.track('MSP Billing Run', credited['name'])
        note = frappe.get_doc('Sales Invoice', credited['sales_invoice'])
        self.assertEqual(note.items[0].qty, -.25)
        self.assertEqual(note.items[0].amount, -25)
        self.assertEqual(note.items[0].sales_invoice_item, original.items[0].name)
        BillingService.submit_invoice(credited['name'], notify=0)
        remaining = BillingService.creditable_lines(run)['lines'][0]
        self.assertEqual(remaining['remaining_months'], .75)
        self.assertEqual(remaining['remaining_amount'], 75)

    def test_unrepresentable_native_quantity_refuses_and_rolls_back(self):
        with self.native_quantity_precision(3):
            run, original, _tax = self.posted_month()
            source = BillingService.creditable_lines(run)['lines'][0]
            before = frappe.db.count('Sales Invoice', {'customer': self.customer})
            with self.assertRaisesRegex(ServiceRefused, 'ERPNext changed the return quantity or amount'):
                BillingService.create_credit_note(run, only_unserved=False,
                    reason='ZZTEST unrepresentable quantity',
                    lines=[{'service_assignment': source['service_assignment'], 'line': source['line'], 'months': .333334}])
            # The same rollback is applied to a failed service call at the HTTP boundary.
            frappe.db.rollback()
            self.assertEqual(frappe.db.count('Sales Invoice', {'customer': self.customer}), before)
            self.assertEqual(frappe.db.count('MSP Billing Run', {'credit_note_of': run}), 0)
            self.assertEqual(frappe.get_doc('Sales Invoice', original.name).docstatus, 1)

    def check_fifo_fractional_remainder(self):
        run, original, tax = self.posted_month()
        source = BillingService.creditable_lines(run)['lines'][0]
        original_run = frappe.get_doc('MSP Billing Run', run)
        # Seed an old, independently rounded return without editing financial history:
        # 0.666666 months and 66.66 money were returned, leaving 0.333334 / 33.34.
        frozen = original_run.lines[0].as_dict()
        for field in ('name', 'parent', 'parenttype', 'parentfield', 'idx', 'docstatus',
                      'creation', 'modified', 'modified_by', 'owner'):
            frozen.pop(field, None)
        frozen.update(billable_months=-.666666, amount=-66.66, gross_amount=-66.66,
                      covered_from=None, covered_to=None,
                      billable_segments_json=frappe.as_json(BillingService._credit_segments(source, .666666, [])))
        prior = frappe.get_doc({'doctype': 'MSP Billing Run', 'customer': original_run.customer,
            'contract': original_run.contract, 'currency': original_run.currency,
            'billing_period_start': original_run.billing_period_start,
            'billing_period_end': original_run.billing_period_end,
            'status': 'Validating', 'credit_note_of': run,
            'credit_note_reason': 'ZZTEST legacy rounded return', 'lines': [frozen]}).insert(ignore_permissions=True)
        self.track('MSP Billing Run', prior.name)
        prior.submit()
        BillingService._issue_credit_note(prior)
        BillingService.submit_invoice(prior.name, notify=0)
        remaining = BillingService.creditable_lines(run)['lines'][0]
        self.assertEqual(remaining['remaining_months'], .333334)
        self.assertEqual(remaining['remaining_amount'], 33.34)

        credited = BillingService.create_credit_note(run, only_unserved=False,
            reason='ZZTEST exact final fractional return',
            lines=[{'service_assignment': source['service_assignment'], 'line': source['line'], 'months': .333334}])
        self.track('MSP Billing Run', credited['name'])
        note = frappe.get_doc('Sales Invoice', credited['sales_invoice'])
        self.assertEqual([row.qty for row in note.items], [0, -.333334])
        self.assertEqual([row.rate for row in note.items], [.01, 100])
        self.assertEqual(flt(sum(row.amount for row in note.items), 2), -33.34)
        self.assertIn('currency rounding', note.items[0].description)
        for row in note.items:
            self.assertEqual(row.sales_invoice_item, original.items[0].name)
            self.assertEqual(row.income_account, original.items[0].income_account)
            self.assertEqual(row.cost_center, original.items[0].cost_center)
        self.assertEqual(BillingService._item_differences(frappe.get_doc('MSP Billing Run', credited['name'])), [])
        BillingService.submit_invoice(credited['name'], notify=0)
        self.assert_reconciled(run, original, [prior.sales_invoice, note.name], tax)
