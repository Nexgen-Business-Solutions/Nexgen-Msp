"""Scoped accounting configuration for a disposable ERPNext test site."""

from contextlib import contextmanager

import frappe


@contextmanager
def native_quantity_precision(precision):
	"""Restore the site's prior Sales Invoice Item precision after one test scope."""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	name = frappe.db.get_value(
		"Property Setter",
		{"doc_type": "Sales Invoice Item", "field_name": "qty", "property": "precision"},
		"name",
	)
	previous = frappe.get_doc("Property Setter", name) if name else None
	old_value = previous.value if previous else None
	setter = previous or make_property_setter("Sales Invoice Item", "qty", "precision", str(precision), "Int")
	if previous:
		setter.value = str(precision)
		setter.save(ignore_permissions=True)
	frappe.clear_cache(doctype="Sales Invoice Item")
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
			frappe.delete_doc("Property Setter", setter.name, ignore_permissions=True)
		frappe.clear_cache(doctype="Sales Invoice Item")
		frappe.db.commit()
