"""New API inputs keep their legitimate wire forms and reject object-shaped values."""

import inspect
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from frappe.exceptions import FrappeTypeError
from frappe.utils.typing_validations import transform_parameter_types, validate_argument_types

from nexgen_msp.api.internal.endpoints import v1 as endpoints

from .base import MSPTestCase

SCALAR_INPUTS = (
	("run_request_action", "remaining_work_disposition", "The technician will follow up tomorrow."),
	("run_request_action", "follow_up_owner", "technician@example.test"),
	("get_account_rights", "customer", "CUSTOMER-A"),
	("set_account_rights", "customer", "CUSTOMER-A"),
	("download_sales_invoice_email_pdf", "name", "INV-A"),
	("send_sales_invoice_email", "subject", "Reviewed invoice"),
	("send_sales_invoice_email", "message", "Please review the attached invoice.\nThank you."),
	("set_billing_line_discount", "segment_id", "ASSIGNMENT-A|2026-12-01|2026-12-31"),
)


class TestIntroducedEndpointArgumentTypes(MSPTestCase):
	def test_scalar_inputs_accept_strings_and_optional_none(self):
		for name, argument, value in SCALAR_INPUTS:
			for candidate in (value, "", None):
				with self.subTest(endpoint=name, argument=argument, value=candidate):
					args, kwargs = transform_parameter_types(
						getattr(endpoints, name), (), {argument: candidate}
					)
					self.assertFalse(args)
					self.assertEqual(kwargs, {argument: candidate})

	def test_scalar_inputs_reject_objects_and_collections(self):
		for name, argument, _value in SCALAR_INPUTS:
			for candidate in ({"name": "unexpected"}, ["unexpected"], [{"nested": True}]):
				with self.subTest(endpoint=name, argument=argument, value=candidate):
					with self.assertRaises(FrappeTypeError):
						transform_parameter_types(getattr(endpoints, name), (), {argument: candidate})

	def test_manual_recipient_channels_keep_supported_wire_forms(self):
		addresses = ["first@example.test", "second@example.test"]
		for channel in ("to", "cc"):
			for candidate in (
				None,
				"",
				"first@example.test, second@example.test",
				json.dumps(addresses),
				addresses,
				tuple(addresses),
			):
				with self.subTest(channel=channel, value=candidate):
					_args, kwargs = transform_parameter_types(
						endpoints.send_sales_invoice_email, (), {channel: candidate}
					)
					self.assertEqual(kwargs[channel], candidate)
					self.assertIs(type(kwargs[channel]), type(candidate))

	def test_manual_recipient_channels_reject_nested_objects(self):
		for channel in ("to", "cc"):
			for candidate in (
				{"email": "first@example.test"},
				[{"email": "first@example.test"}],
				[["first@example.test"]],
				("first@example.test", {"email": "second@example.test"}),
			):
				with self.subTest(channel=channel, value=candidate):
					with self.assertRaises(FrappeTypeError):
						transform_parameter_types(
							endpoints.send_sales_invoice_email, (), {channel: candidate}
						)

	def test_annotations_survive_the_error_and_whitelist_wrappers(self):
		inputs = [(name, argument) for name, argument, _value in SCALAR_INPUTS]
		inputs.extend(("send_sales_invoice_email", channel) for channel in ("to", "cc"))
		for name, argument in inputs:
			with self.subTest(endpoint=name, argument=argument):
				endpoint = getattr(endpoints, name)
				original = inspect.unwrap(endpoint)
				self.assertIsNot(endpoint, original)
				self.assertIn(argument, endpoint.__annotations__)
				self.assertNotIsInstance(endpoint.__annotations__[argument], str)
				self.assertEqual(endpoint.__annotations__[argument], original.__annotations__[argument])

	def test_reviewed_payload_reaches_the_service_unchanged(self):
		send = Mock(return_value={"state": "Queued"})
		payload = {
			"name": "INV-A",
			"request_id": "reviewed-type-contract",
			"to": json.dumps(["first@example.test"]),
			"cc": ["copy@example.test"],
			"subject": "Reviewed invoice",
			"message": "Please review the attached invoice.",
		}
		validated = validate_argument_types(endpoints.send_sales_invoice_email)
		with patch.object(endpoints, "_invoice_email", return_value=SimpleNamespace(send=send)):
			self.assertEqual(validated(**payload), {"state": "Queued"})
		send.assert_called_once_with(**payload, recipients=None)

	def test_nested_recipient_is_refused_before_service_dispatch(self):
		validated = validate_argument_types(endpoints.send_sales_invoice_email)
		with patch.object(endpoints, "_invoice_email") as service:
			with self.assertRaises(FrappeTypeError):
				validated(name="INV-A", to=[{"email": "first@example.test"}])
		service.assert_not_called()

	def test_legacy_send_keeps_omitted_reviewed_fields_optional(self):
		send = Mock(return_value={"state": "Queued"})
		recipients = json.dumps(["billing@example.test"])
		validated = validate_argument_types(endpoints.send_sales_invoice_email)
		with patch.object(endpoints, "_invoice_email", return_value=SimpleNamespace(send=send)):
			self.assertEqual(
				validated(name="INV-A", recipients=recipients, request_id="legacy-type-contract"),
				{"state": "Queued"},
			)
		send.assert_called_once_with(
			name="INV-A",
			recipients=recipients,
			request_id="legacy-type-contract",
			to=None,
			cc=None,
			subject=None,
			message=None,
		)
