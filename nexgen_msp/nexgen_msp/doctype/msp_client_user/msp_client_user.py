# Copyright (c) 2026, Nexgen Business Solutions and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

LINKED_DOCTYPES = ("MSP Managed Device",)


class MSPClientUser(Document):
	def validate(self):
		self.normalize_full_name()
		self.validate_lifecycle_dates()
		self.validate_unique_username()
		self.validate_department()

	def on_trash(self):
		self.prevent_delete_with_history()

	def normalize_full_name(self):
		if self.full_name:
			self.full_name = " ".join(self.full_name.split())

	def validate_lifecycle_dates(self):
		if self.lifecycle_status == "Disabled" and not self.disabled_date:
			frappe.throw(_("Disabled Date is required when Lifecycle Status is Disabled."))

		if self.lifecycle_status in ("Pending", "Active"):
			self.disabled_date = None
			self.disabled_reason = None

		if self.start_date and self.disabled_date and getdate(self.disabled_date) < getdate(self.start_date):
			frappe.throw(_("Disabled Date cannot be earlier than Start Date."))

	def validate_unique_username(self):
		if not self.username:
			return

		duplicate = frappe.db.exists(
			"MSP Client User",
			{
				"username": self.username,
				"customer": self.customer,
				"name": ("!=", self.name),
			},
		)
		if duplicate:
			frappe.throw(
				_("Username {0} already exists for customer {1} on {2}.").format(
					frappe.bold(self.username), frappe.bold(self.customer), duplicate
				)
			)

	def validate_department(self):
		"""A new choice comes from the live catalogue; a department already borne is kept.

		A request approved last month named a department that has since been retired. That
		is not a reason to refuse the person it asked for: the choice was valid when it was
		made, and whoever carries the work out is told so rather than blocked.
		"""
		from nexgen_msp.api.internal.services.department_service import DepartmentService

		if self.department:
			previous = self.get_doc_before_save()
			unchanged = bool(
				previous
				and previous.customer == self.customer
				and DepartmentService._normalized(previous.department)
				== DepartmentService._normalized(self.department)
			)
			settled = bool(self.flags.department_already_agreed)
			self.department = DepartmentService.validate_department(
				self.department, allow_disabled=unchanged or settled
			)

	def prevent_delete_with_history(self):
		for doctype in LINKED_DOCTYPES:
			count = frappe.db.count(doctype, {"assigned_client_user": self.name})
			if count:
				frappe.throw(
					_(
						"Cannot delete {0} because {1} {2} record(s) are linked. Disable or archive instead."
					).format(frappe.bold(self.name), count, doctype)
				)
