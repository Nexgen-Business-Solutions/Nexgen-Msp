"""Candidate parent fields cannot move another request's existing child rows."""

import ast
import importlib.util
import sqlite3
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
TABLES = {
	"MSP Request": {
		"lines": "MSP Request Line",
		"subjects": "MSP Request Subject",
		"action_groups": "MSP Request Action Group",
	},
	"MSP Work Order": {"checklist": "MSP Work Order Checklist Item"},
}


class Row(dict):
	__getattr__ = dict.get
	__setattr__ = dict.__setitem__


class Refused(Exception):
	pass


class RequestChildOwnershipTests(unittest.TestCase):
	def setUp(self):
		self.connection = sqlite3.connect(":memory:")
		self.connection.row_factory = sqlite3.Row
		self.addCleanup(self.connection.close)
		for parenttype, fields in TABLES.items():
			for field, doctype in fields.items():
				self.connection.execute(
					f"create table `tab{doctype}` (name text, parent text, parenttype text, parentfield text)"
				)
				self.connection.executemany(
					f"insert into `tab{doctype}` values (?, ?, ?, ?)",
					[
						("foreign", "hidden-parent", parenttype, field),
						("own", "visible-parent", parenttype, field),
					],
				)
		self.frappe = types.ModuleType("frappe")
		self.frappe.session = Row(user="tech@example.test")
		self.frappe.PermissionError = Refused
		self.frappe.db = Row(
			get_value=Mock(side_effect=self.get_value), get_values=Mock(side_effect=self.get_values)
		)
		modules = patch.dict(sys.modules, {"frappe": self.frappe})
		modules.start()
		self.addCleanup(modules.stop)
		path = ROOT / "nexgen_msp/utils/request_children.py"
		if path.exists():
			spec = importlib.util.spec_from_file_location("nexgen_msp.utils.request_children", path)
			module = importlib.util.module_from_spec(spec)
			sys.modules[spec.name] = module
			spec.loader.exec_module(module)
		tree = ast.parse((ROOT / "nexgen_msp/hooks.py").read_text())
		value = next(
			node.value
			for node in tree.body
			if isinstance(node, ast.Assign)
			and any(isinstance(target, ast.Name) and target.id == "doc_events" for target in node.targets)
		)
		self.hooks = ast.literal_eval(value)

	def get_value(self, doctype, name, fields, as_dict=False, for_update=False):
		self.assertTrue(for_update, "Ownership must use the current child row.")
		row = self.connection.execute(f"select * from `tab{doctype}` where name = ?", (name,)).fetchone()
		return Row(row) if row else None

	def get_values(self, doctype, filters, fieldname, order_by=None, as_dict=False, for_update=False):
		self.assertTrue(for_update, "Ownership must use the current child rows.")
		self.assertTrue(as_dict)
		self.assertEqual(order_by, "name")
		self.assertEqual(fieldname, ["name", "parent", "parenttype", "parentfield"])
		operator, names = filters["name"]
		self.assertEqual(operator, "in")
		placeholders = ",".join("?" for _ in names)
		query = f"select * from `tab{doctype}` where name in ({placeholders}) order by name"
		return [Row(row) for row in self.connection.execute(query, names)]

	def before_validate(self, doc):
		method = self.hooks.get(doc.doctype, {}).get("before_validate")
		if method:
			module, name = method.rsplit(".", 1)
			getattr(sys.modules[module], name)(doc, "before_validate")

	def row(self, doctype, parenttype, field, name="foreign", parent="visible-parent"):
		return Row(doctype=doctype, name=name, parent=parent, parenttype=parenttype, parentfield=field)

	def update(self, row):
		self.connection.execute(
			f"update `tab{row.doctype}` set parent=?, parenttype=?, parentfield=? where name=?",
			(row.parent, row.parenttype, row.parentfield, row.name),
		)

	def save_child(self, row):
		self.before_validate(row)
		self.update(row)

	def save_parent(self, doc):
		self.before_validate(doc)
		# Frappe's parent save performs direct child db_update calls, without child hooks.
		for field in TABLES[doc.doctype]:
			for row in doc.get(field) or []:
				self.update(row)

	def test_direct_child_save_rejects_a_forged_parent_for_each_confirmed_child_type(self):
		for parenttype, fields in TABLES.items():
			for field, doctype in fields.items():
				with self.subTest(doctype=doctype):
					with self.assertRaises(Refused):
						self.save_child(self.row(doctype, parenttype, field))
					self.assertEqual(
						self.get_value(doctype, "foreign", [], for_update=True).parent, "hidden-parent"
					)

	def test_parent_save_rejects_grafting_foreign_child_names_before_direct_db_updates(self):
		for parenttype, fields in TABLES.items():
			for field, doctype in fields.items():
				with self.subTest(doctype=doctype):
					child = self.row(doctype, parenttype, field)
					doc = Row(doctype=parenttype, name="visible-parent", **{field: [child]})
					with self.assertRaises(Refused):
						self.save_parent(doc)
					self.assertEqual(
						self.get_value(doctype, "foreign", [], for_update=True).parent, "hidden-parent"
					)

	def test_parenttype_and_parentfield_cannot_be_rewritten_on_existing_children(self):
		for field in ("parenttype", "parentfield"):
			with self.subTest(field=field):
				child = self.row("MSP Request Line", "MSP Request", "lines", name="own")
				child[field] = "forged"
				with self.assertRaises(Refused):
					self.save_child(child)

	def test_normal_staff_and_portal_composition_keeps_own_children_and_new_rows(self):
		for user in ("tech@example.test", "customer@example.test"):
			self.frappe.session.user = user
			for parenttype, fields in TABLES.items():
				doc = Row(doctype=parenttype, name="visible-parent")
				for field, doctype in fields.items():
					own = self.row(doctype, parenttype, field, name="own")
					new = self.row(doctype, parenttype, field, name="new-row")
					doc[field] = [own, new]
					self.save_child(own)
					self.before_validate(new)
				self.save_parent(doc)

	def test_parent_checks_are_batched_per_table_and_do_not_trust_islocal_flags(self):
		doc = Row(doctype="MSP Request", name="visible-parent")
		for field, doctype in TABLES[doc.doctype].items():
			doc[field] = [self.row(doctype, doc.doctype, field, name=f"new-{index}") for index in range(250)]
		self.before_validate(doc)
		self.assertEqual(self.frappe.db.get_values.call_count, 3)
		doc.lines[0].update(name="foreign", __islocal=1)
		with self.assertRaises(Refused):
			self.before_validate(doc)

	def test_framework_administrator_remains_the_explicit_maintenance_exception(self):
		self.frappe.session.user = "Administrator"
		child = self.row("MSP Request Line", "MSP Request", "lines")
		self.before_validate(child)
		self.before_validate(Row(doctype="MSP Request", name="visible-parent", lines=[child]))
		self.frappe.db.get_value.assert_not_called()
		self.frappe.db.get_values.assert_not_called()


if __name__ == "__main__":
	unittest.main()
