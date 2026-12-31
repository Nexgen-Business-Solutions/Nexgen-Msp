"""Accounting defaults for the disposable site created by the native CI workflow."""

import frappe
from frappe.utils import cint


def configure_accounting():
	"""Use ERPNext's synthetic USD company without changing production defaults."""
	if (
		frappe.local.site != "test_site"
		or not cint(frappe.conf.allow_tests)
		or not cint(frappe.conf.mute_emails)
		or frappe.session.user != "Administrator"
	):
		raise RuntimeError("CI accounting setup requires the muted, disposable test_site as Administrator.")

	company = frappe.get_doc("Company", "_Test Company 1")
	price_list = frappe.db.get_value(
		"Price List", {"selling": 1, "enabled": 1}, ["name", "currency"], as_dict=True
	)
	if not price_list or price_list.currency != company.default_currency:
		raise RuntimeError("The synthetic selling price list and CI company must use the same currency.")

	for field in ("default_income_account", "default_receivable_account", "round_off_account"):
		if not company.get(field):
			raise RuntimeError(f"ERPNext's synthetic company is missing {field}.")
		account = frappe.db.get_value(
			"Account", company.get(field), ["company", "is_group", "disabled"], as_dict=True
		)
		if not account or account.company != company.name or account.is_group or account.disabled:
			raise RuntimeError(f"ERPNext's synthetic company needs a valid {field}.")

	for field in ("cost_center", "round_off_cost_center"):
		if not company.get(field):
			raise RuntimeError(f"ERPNext's synthetic company is missing {field}.")
		center = frappe.db.get_value(
			"Cost Center", company.get(field), ["company", "is_group", "disabled"], as_dict=True
		)
		if not center or center.company != company.name or center.is_group or center.disabled:
			raise RuntimeError(f"ERPNext's synthetic company needs a valid {field}.")

	frappe.defaults.set_global_default("company", company.name)
	frappe.defaults.set_global_default("currency", company.default_currency)
	# ERPNext's general-purpose bootstrap sets two float decimals. Ordinary MSP
	# whole-unit monthly proration needs three. Finer fractions use scoped native
	# precision fixtures; the explicit insufficient-precision refusals stay tested.
	system = frappe.get_single("System Settings")
	system.float_precision = 3
	system.currency_precision = 2
	system.save(ignore_permissions=True)
	frappe.clear_cache()
	quantity_precision = {
		doctype: frappe.new_doc(doctype).precision("qty")
		for doctype in ("Sales Order Item", "Sales Invoice Item")
	}
	if set(quantity_precision.values()) != {3}:
		raise RuntimeError("CI's ordinary accounting fixture must use three quantity decimals.")
	settings = frappe.get_single("MSP Invoice Settings")
	settings.default_cost_center = company.cost_center
	settings.save(ignore_permissions=True)
	# Split service rates and invoice print fixtures legitimately use multiple
	# rows for one Item. Enable ERPNext's documented selling configuration on
	# this guarded disposable site; production settings remain untouched.
	selling = frappe.get_single("Selling Settings")
	selling.allow_multiple_items = 1
	selling.save(ignore_permissions=True)
	frappe.db.commit()

	return {
		"company": company.name,
		"currency": company.default_currency,
		"cost_center": company.cost_center,
		"selling_price_list": price_list.name,
		"native_quantity_precision": quantity_precision,
		"currency_precision": 2,
		"allow_multiple_items": bool(cint(selling.allow_multiple_items)),
		"mute_emails": bool(cint(frappe.conf.mute_emails)),
	}
