"""Real account documents keep their success separate from the mail boundary receipt.

Queue outcomes are injected; this suite does not send mail or claim native delivery.
"""

from unittest.mock import patch

import frappe

from nexgen_msp.api.internal.services.team_service import TeamService
from nexgen_msp.utils import notifications

from .base import MSPTestCase


class TestTeamInvitationDelivery(MSPTestCase):
	def receipts(self):
		return (
			(False, "Failed"),
			(notifications.UncertainDelivery("Review before deciding whether to resend."), "Unknown"),
			(frappe._dict(name="INVITATION-QUEUE-FIXTURE"), "Queued"),
		)

	def create(self, send_email=1):
		email = self.track("User", f"zztest.invitation-{frappe.generate_hash(length=8)}@example.test")
		return TeamService.create_account(
			email=email,
			first_name="Invitation fixture",
			kind="internal",
			role="MSP Technician",
			send_email=send_email,
		)

	def test_resend_preserves_the_address_and_reports_the_queue_receipt(self):
		email = self.make_account("internal", "MSP Technician", suffix="invitation-receipt")
		for receipt, state in self.receipts():
			with self.subTest(state=state), patch.object(notifications, "send", return_value=receipt) as send:
				answer = TeamService.send_invitation(email)
				self.assertEqual((answer["sent_to"], answer["state"]), (email, state))
				self.assertEqual(bool(answer.get("error")), state != "Queued")
				send.assert_called_once()

	def test_account_creation_preserves_all_existing_success_fields_for_every_delivery_state(self):
		for receipt, state in self.receipts():
			with self.subTest(state=state), patch.object(notifications, "send", return_value=receipt) as send:
				answer = self.create()
				self.assertTrue(frappe.db.exists("User", answer["name"]))
				self.assertIn("MSP Technician", frappe.get_roles(answer["name"]))
				self.assertEqual(answer["invitation"]["state"], state)
				self.assertEqual(answer["invitation"]["sent_to"], answer["name"])
				self.assertEqual(
					{key: value for key, value in answer.items() if key != "invitation"},
					TeamService.get_member(answer["name"]),
				)
				send.assert_called_once()

	def test_skipping_the_invitation_is_an_explicit_no_attempt(self):
		with patch.object(notifications, "send") as send:
			answer = self.create(send_email=0)
		self.assertIn("invitation", answer)
		self.assertIsNone(answer["invitation"])
		self.assertTrue(frappe.db.exists("User", answer["name"]))
		send.assert_not_called()

	def test_an_unexpected_mail_exception_preserves_the_created_account_without_claiming_delivery(self):
		with patch.object(
			notifications, "send", side_effect=RuntimeError("Interrupted mail response")
		) as send:
			answer = self.create()
		self.assertTrue(frappe.db.exists("User", answer["name"]))
		self.assertEqual(answer["invitation"]["state"], "Unknown")
		self.assertIn("before deciding whether to resend", answer["invitation"]["error"])
		send.assert_called_once()
