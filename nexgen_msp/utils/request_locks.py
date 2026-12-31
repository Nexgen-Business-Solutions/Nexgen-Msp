"""One lock order for request closure, work execution and requested-entity resolution."""

import frappe

from nexgen_msp.utils.errors import NotFoundError


def lock_parent(doctype, name):
	request = frappe.db.get_value(doctype, name, "request")
	if not request:
		raise NotFoundError("The work no longer belongs to an available request.", "NOT_FOUND")
	parent = frappe.db.get_value(
		"MSP Request",
		request,
		["name", "status", "requester", "request_type", "refused_by_customer"],
		as_dict=True,
		for_update=True,
	)
	if not parent:
		raise NotFoundError("The request is no longer available.", "NOT_FOUND")
	return parent
