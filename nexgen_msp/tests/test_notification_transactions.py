"""Real Frappe queue/savepoint boundaries; all addresses and records are disposable.

The CI site mutes mail. Immediate-send tests additionally replace EmailQueue.send,
so they exercise transaction sequencing without contacting an SMTP server.
"""

from unittest.mock import Mock, patch

import frappe

from nexgen_msp.api.internal.services.notification_template_service import NotificationTemplateService
from nexgen_msp.utils import notifications

from .base import PREFIX
from .test_notification_settings import DISPATCH, REFERENCE, NotificationCase


class TestNotificationTransactions(NotificationCase):
	def marker(self, label):
		name = f"{PREFIX}-notice-{label}-{self.tag}"
		self.track("Email Template", name)
		return frappe.get_doc(
			{
				"doctype": "Email Template",
				"name": name,
				"subject": "Test marker",
				"use_html": 1,
				"response_html": "<p>Disposable transaction marker.</p>",
			}
		).insert(ignore_permissions=True)

	def event(self, reference, address=None, **kwargs):
		return notifications.send(
			"MSP Request Received",
			[address or self.address()],
			self.context(),
			reference_doctype=REFERENCE,
			reference_name=reference,
			**kwargs,
		)

	def queues(self, reference):
		return frappe.get_all(
			"Email Queue",
			filters={"reference_doctype": REFERENCE, "reference_name": reference},
			pluck="name",
		)

	def test_runtime_template_render_preserves_the_outer_savepoint(self):
		name = f"{PREFIX}-missing-notice-{self.tag}"
		self.track("Email Template", name)
		frappe.db.savepoint("notice_outer")
		marker = self.marker("render")
		with patch.dict(
			notifications.TEMPLATES, {name: {"subject": "Test", "body": "<p>Test</p>"}}, clear=True
		):
			notifications.render(name, {})
		self.assertTrue(frappe.db.exists("Email Template", name))
		frappe.db.rollback(save_point="notice_outer")
		self.assertFalse(frappe.db.exists("Email Template", marker.name))
		self.assertFalse(frappe.db.exists("Email Template", name))

	def test_template_overview_does_not_commit_a_pending_caller_record(self):
		name = f"{PREFIX}-overview-notice-{self.tag}"
		self.track("Email Template", name)
		frappe.db.savepoint("notice_overview")
		marker = self.marker("overview")
		with patch.dict(notifications.TEMPLATES, {name: {"subject": "Test", "body": "<p>Test</p>"}}):
			NotificationTemplateService.overview()
		frappe.db.rollback(save_point="notice_overview")
		self.assertFalse(frappe.db.exists("Email Template", marker.name))
		self.assertFalse(frappe.db.exists("Email Template", name))

	def test_post_insert_exception_removes_only_its_own_real_queue(self):
		reference = self.reference("rollback-queue")
		frappe.db.savepoint("notice_caller")
		marker = self.marker("queue-failure")
		hand_over = notifications._hand_over

		def queue_then_fail(*args, **kwargs):
			queued = hand_over(*args, **kwargs)
			self.assertTrue(queued.name)
			self.assertEqual(self.queues(reference), [queued.name])
			raise RuntimeError("Injected failure after native queue insertion")

		with patch.object(notifications, "_hand_over", side_effect=queue_then_fail):
			self.assertIs(self.event(reference), False)
		self.assertEqual(self.queues(reference), [])
		self.assertTrue(frappe.db.exists("Email Template", marker.name))
		frappe.db.rollback(save_point="notice_caller")
		self.assertFalse(frappe.db.exists("Email Template", marker.name))

	def test_native_filtered_empty_queue_is_not_a_successful_delivery(self):
		reference = self.reference("filtered-queue")
		# Unlike positive mail fixtures, this deliberately uses Frappe's refused domain.
		address = f"zztest.filtered-{self.tag}@example.invalid"
		self.assertIs(self.event(reference, address), False)
		self.assertEqual(self.queues(reference), [])
		self.assertFalse(frappe.db.exists(DISPATCH, {"business_name": reference, "status": "Queued"}))

	def test_failed_queue_drops_only_its_new_after_commit_callback(self):
		reference = self.reference("callback-queue")
		outer, queue_callback = Mock(), Mock()
		frappe.db.after_commit.add(outer)

		def no_receipt(*args):
			frappe.db.after_commit.add(queue_callback)
			return None

		with patch.object(notifications, "_hand_over", side_effect=no_receipt):
			self.assertIs(self.event(reference), False)
		frappe.db.commit()
		outer.assert_called_once_with()
		queue_callback.assert_not_called()

	def test_committed_queue_with_lost_response_stays_unknown_and_is_not_deleted(self):
		reference = self.reference("unknown-queue")
		hand_over = notifications._hand_over

		def commit_then_fail(*args, **kwargs):
			hand_over(*args, **kwargs)
			# Simulate an extension settling the transaction, outside the app's
			# queue contract. A savepoint rollback can no longer prove non-delivery.
			frappe.db.commit()
			raise RuntimeError("Injected response loss after a committed queue")

		with patch.object(notifications, "_hand_over", side_effect=commit_then_fail):
			receipt = self.event(reference)
		self.assertEqual(notifications.delivery_state(receipt), "Unknown")
		self.assertFalse(receipt)
		self.assertEqual(len(self.queues(reference)), 1)
		self.assertTrue(frappe.db.exists(DISPATCH, {"business_name": reference, "status": "Unknown"}))

	def test_more_than_one_hundred_recipients_keep_one_receipt_and_unduplicated_copies(self):
		reference = self.reference("large-queue")
		addresses = [f"zztest.large-{self.tag}-{n}@example.test" for n in range(101)]
		cc, bcc = self.address("copy"), self.address("blind")
		queued = notifications.hand_to_queue(
			addresses,
			"Disposable large notification",
			"<p>Test</p>",
			cc=[cc],
			bcc=[bcc],
			reference_doctype=REFERENCE,
			reference_name=reference,
		)
		self.assertTrue(queued.name)
		self.assertEqual(self.queues(reference), [queued.name])
		carried = frappe.get_all("Email Queue Recipient", filters={"parent": queued.name}, pluck="recipient")
		self.assertCountEqual(carried, [*addresses, cc, bcc])
		self.assertEqual(carried.count(cc), 1)
		self.assertEqual(carried.count(bcc), 1)

	def test_plaintext_immediate_delivery_runs_after_the_caller_commits(self):
		from frappe.email.doctype.email_queue.email_queue import EmailQueue

		reference = self.reference("immediate-queue")
		frappe.db.savepoint("notice_immediate")
		marker = self.marker("immediate")
		with patch.object(EmailQueue, "send", autospec=True) as send:
			queued = notifications.hand_to_queue(
				[self.address()],
				"Disposable immediate notification",
				"<p>Test</p>",
				text="Test",
				reference_doctype=REFERENCE,
				reference_name=reference,
				now=True,
			)
			self.assertTrue(queued.name)
			send.assert_not_called()
			self.assertTrue(frappe.db.exists("Email Template", marker.name))
			# Its savepoint still exists, proving no inline send committed the caller.
			frappe.db.release_savepoint("notice_immediate")
			frappe.db.commit()
			send.assert_called_once()
