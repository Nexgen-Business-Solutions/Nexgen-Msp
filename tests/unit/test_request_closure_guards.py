"""Request closure cannot bypass record authority or use a pre-lock read view.

Production method bodies with explicit Frappe current/stale-read doubles; real DB
serialization remains covered by the isolated framework acceptance gate.
"""
import ast
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]

class Row(dict):
    def __getattr__(self, key):
        return self.get(key)
    __setattr__ = dict.__setitem__

class Refused(Exception):
    pass

def production(path, values):
    tree = ast.parse((ROOT / path).read_text())
    tree.body = [node for node in tree.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
    exec(compile(tree, str(path), 'exec'), values)
    return values

class ClosureGuardTests(unittest.TestCase):
    def setUp(self):
        self.frappe = types.ModuleType('frappe')
        self.frappe.session = Row(user='tech@example.invalid')
        self.roles = ['MSP Technician']
        self.frappe.get_roles = lambda user=None: self.roles
        self.frappe.utils = Row(now=lambda: '2026-12-30 13:00:00')
        self.frappe.as_json = json.dumps
        self.frappe.db = Row(exists=Mock(return_value=True), get_value=Mock(return_value='REQ-1'),
                             sql=Mock(return_value=[]), commit=Mock())
        self.frappe.get_all = Mock(return_value=[])
        self.frappe.get_doc = Mock()
        self.closure = types.ModuleType('nexgen_msp.utils.request_closure')
        self.closure.__dict__.update(production('nexgen_msp/utils/request_closure.py',
            dict(frappe=self.frappe, json=json, ValidationError=Refused)))
        self.locks = types.ModuleType('nexgen_msp.utils.request_locks')
        self.locks.lock_parent = Mock(return_value=Row(status='In Progress'))
        self.modules = patch.dict(sys.modules, {'frappe': self.frappe,
            'nexgen_msp.utils.request_closure': self.closure, 'nexgen_msp.utils.request_locks': self.locks})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        scope = production('nexgen_msp/api/internal/services/request_service.py',
            dict(frappe=self.frappe, access=Row(is_staff=lambda: True), ValidationError=Refused, NotFoundError=Refused))
        self.service = scope['RequestService']
        self.service._notify_requester = Mock()
        self.service.get_request = lambda name: {'name': name}

    def document(self, **over):
        return Row(name='REQ-1', status='In Progress', request_type='Mixed', requester=self.frappe.session.user,
                   refused_by_customer=0, lines=[], save=Mock(), add_comment=Mock()) | over

    def test_record_specific_restrictions_are_enforced_before_saving(self):
        for fields in ({'request_type': 'Billing Dispute', 'status': 'Submitted'},
                       {'requester': 'other@example.invalid', 'status': 'Draft'},
                       {'status': 'Awaiting Customer Approval'}, {'refused_by_customer': 1}):
            with self.subTest(fields=fields):
                doc = Row(self.document(**fields))
                self.frappe.get_doc.return_value = doc
                with self.assertRaises(Refused):
                    self.service.run_action('REQ-1', 'reject', reason='Direct call')
                doc.save.assert_not_called()

    def test_admin_can_close_dispute_and_technician_can_close_own_draft(self):
        for roles, fields in ((['MSP System Admin', 'MSP Customer Manager'], {'request_type': 'Billing Dispute'}),
                              (['MSP Technician'], {'status': 'Draft'})):
            with self.subTest(roles=roles):
                self.roles = roles
                doc = Row(self.document(**fields))
                self.frappe.get_doc.return_value = doc
                self.service.run_action('REQ-1', 'reject', reason='Declined')
                self.assertEqual(doc.status, 'Rejected')
                doc.save.assert_called_once()

    def test_second_closer_cannot_overwrite_a_status_committed_before_lock_acquisition(self):
        stale = Row(self.document())
        current = Row(self.document(status='Cancelled'))
        self.frappe.get_doc.side_effect = lambda *a, **kw: current if kw.get('for_update') else stale
        with self.assertRaises(Refused):
            self.service.run_action('REQ-1', 'reject', reason='Stale screen')
        stale.save.assert_not_called()
        current.save.assert_not_called()

    def test_closure_sees_performed_work_committed_while_waiting_for_parent_lock(self):
        doc = Row(self.document())
        self.frappe.get_doc.return_value = doc
        self.frappe.get_all.return_value = []  # ordinary transaction read view predates execution
        current = [Row(name='WORK-1', status='Completed', activity_label='Install VPN', request_line_name='L-1'),
                   Row(name='WORK-2', status='Ready', activity_label='Install email', request_line_name='L-2')]
        self.frappe.db.sql.side_effect = lambda sql, *a, **kw: current if 'tabMSP Work Order' in sql else []
        with self.assertRaisesRegex(Refused, 'remaining work'):
            self.service.run_action('REQ-1', 'reject', reason='Vendor unavailable')
        doc.save.assert_not_called()

    def test_claimed_work_uses_the_current_completed_child_state(self):
        scope = production('nexgen_msp/api/internal/services/request_execution_service.py',
            dict(frappe=self.frappe, RequestService=self.service, ValidationError=Refused, NotFoundError=Refused))
        execution = scope['RequestExecutionService']
        execution._settle_targets = Mock()
        stale = Row(name='WORK-1', status='Ready', work_type='Service Action', request='REQ-1')
        current = Row(stale, status='Completed')
        self.frappe.get_doc.side_effect = lambda *a, **kw: current if kw.get('for_update') else stale
        with self.assertRaisesRegex(Refused, 'already carried out'):
            execution._claimed('WORK-1', 'Service Action')
        execution._settle_targets.assert_not_called()

if __name__ == '__main__':
    unittest.main()
