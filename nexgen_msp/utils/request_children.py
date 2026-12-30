"""Keep existing request/work-order children attached to their stored parent.

Frappe's child permission check uses the submitted parent, and parent saves update
child rows directly without running their hooks. Both save boundaries therefore
check current stored ownership before any child update.
"""

import frappe

PARENT_CHILD_TABLES = {
	"MSP Request": {
		"lines": "MSP Request Line",
		"subjects": "MSP Request Subject",
		"action_groups": "MSP Request Action Group",
	},
	"MSP Work Order": {"checklist": "MSP Work Order Checklist Item"},
}
CHILD_TYPES = frozenset(doctype for fields in PARENT_CHILD_TABLES.values() for doctype in fields.values())
OWNER_FIELDS = ("parent", "parenttype", "parentfield")


def _owner(row):
	return tuple(row.get(field) for field in OWNER_FIELDS)


def _reject_move():
	raise frappe.PermissionError("Existing request work rows cannot be moved between parent documents.")


def validate_child_owner(doc, method=None):
	"""Reject direct child saves that forge the parent used for permission checks."""
	if frappe.session.user == "Administrator" or doc.doctype not in CHILD_TYPES or not doc.name:
		return
	stored = frappe.db.get_value(doc.doctype, doc.name, OWNER_FIELDS, as_dict=True, for_update=True)
	if stored and _owner(stored) != _owner(doc):
		_reject_move()


def validate_parent_children(doc, method=None):
	"""Check named rows in batches before a parent save's direct child db_updates."""
	if frappe.session.user == "Administrator":
		return
	for field, doctype in PARENT_CHILD_TABLES.get(doc.doctype, {}).items():
		# Never trust __islocal: it is supplied in a generic client.save payload too.
		names = tuple(sorted({row.name for row in doc.get(field) or [] if row.name}))
		if not names:
			continue
		rows = frappe.db.sql(
			f"""select name, parent, parenttype, parentfield from `tab{doctype}`
			where name in %(names)s order by name for update""",
			{"names": names},
			as_dict=True,
		)
		expected = (doc.name, doc.doctype, field)
		if any(_owner(row) != expected for row in rows):
			_reject_move()
