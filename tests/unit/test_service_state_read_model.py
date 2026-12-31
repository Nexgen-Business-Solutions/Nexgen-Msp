"""Date-sensitive service reads use real Python and executable SQL, without a bench."""

import ast
import datetime
import importlib.util
import sqlite3
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]


class ServiceStateReadModelTests(unittest.TestCase):
	def setUp(self):
		fake = types.ModuleType("frappe")
		fake.utils = types.SimpleNamespace(
			getdate=lambda value: datetime.date.fromisoformat(value) if isinstance(value, str) else value,
			today=lambda: "2026-12-30",
		)
		fake.get_all = Mock(return_value=[])
		self.frappe = fake
		environment = patch.dict(sys.modules, {"frappe": fake})
		environment.start()
		self.addCleanup(environment.stop)
		spec = importlib.util.spec_from_file_location(
			"read_model_under_test", ROOT / "nexgen_msp/utils/assignments.py"
		)
		self.assignments = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(self.assignments)

	def row(self, **changes):
		return dict(
			name="service-1",
			operational_status="Active",
			billing_status="Billable",
			effective_start_date="2026-01-01",
			effective_end_date=None,
			**changes,
		)

	def test_future_resume_is_suspended_and_retains_recorded_decision(self):
		row = self.row()
		pauses = [{"suspended_on": "2026-12-01", "resumed_on": "2027-01-04"}]
		state = self.assignments.current_state(row, pauses)
		self.assertEqual(state["operational_status"], "Suspended")
		self.assertEqual(state["billing_status"], "On Hold")
		self.assertEqual(state["recorded_operational_status"], "Active")
		self.assertEqual(state["recorded_billing_status"], "Billable")
		self.assertEqual(state["state_as_of"], "2026-12-30")
		self.assertTrue(state["dated_change"])
		self.assertEqual(
			state["scheduled_changes"],
			[{"action": "resume", "effective_date": "2027-01-04", "status": "Active"}],
		)
		self.assertEqual(row["operational_status"], "Active", "Reading must not mutate stored decisions")
		resumed = self.assignments.current_state(row, pauses, on_date="2027-01-04")
		self.assertEqual(resumed["operational_status"], "Active")
		self.assertEqual(resumed["scheduled_changes"], [])
		self.assertFalse(resumed["dated_change"])

	def test_scheduled_sequence_is_described_in_order(self):
		row = self.row()
		row.update(operational_status="Ended", billing_status="Ended", effective_end_date="2027-01-08")
		state = self.assignments.current_state(
			row, [{"suspended_on": "2027-01-02", "resumed_on": "2027-01-05"}]
		)
		self.assertEqual(state["operational_status"], "Active")
		self.assertEqual(state["billing_status"], "Billable")
		self.assertEqual(
			[change["action"] for change in state["scheduled_changes"]], ["suspend", "resume", "end"]
		)
		self.assertTrue(state["dated_change"], "Even a sequence ending in today's state is already scheduled")

	def test_document_get_signature_is_not_treated_as_dict_get(self):
		row = self.row()

		class Document:
			def get(self, key, filters=None, limit=None, default=None):
				if filters is not None:
					raise AssertionError("Document.get's second argument is a child filter")
				return row.get(key, default)

		self.assertEqual(self.assignments.current_state(Document())["billing_status"], "Billable")

	def test_future_resume_accepts_non_mapping_child_documents(self):
		# Frappe Document exposes get(), but no __getitem__. Lifecycle outcomes pass
		# actual suspension child documents, whereas SQL readers pass dictionaries.
		class ChildDocument:
			def __init__(self, **fields):
				self.__dict__.update(fields)

			def get(self, key, filters=None, limit=None, default=None):
				return self.__dict__.get(key, default)

		pause = ChildDocument(suspended_on="2026-12-01", resumed_on="2027-01-04")
		state = self.assignments.current_state(self.row(), [pause])
		self.assertEqual(state["operational_status"], "Suspended")
		self.assertEqual(state["suspended_from"], "2026-12-01")
		self.assertEqual(
			state["scheduled_changes"],
			[{"action": "resume", "effective_date": "2027-01-04", "status": "Active"}],
		)
		resumed = self.assignments.current_state(self.row(), [pause], on_date="2027-01-04")
		self.assertEqual(resumed["operational_status"], "Active")
		self.assertIsNone(resumed["suspended_from"])
		self.assertEqual(resumed["scheduled_changes"], [])
		self.assertEqual(pause.resumed_on, "2027-01-04", "Reading must preserve the dated decision")

	def test_future_start_is_not_counted_as_running_or_offered_for_setup(self):
		row = self.row()
		row["effective_start_date"] = "2027-01-04"
		state = self.assignments.current_state(row, [])
		self.assertEqual((state["operational_status"], state["billing_status"]), ("Pending Setup", "Pending"))
		self.assertTrue(state["dated_change"])
		self.assertEqual(
			state["scheduled_changes"],
			[{"action": "activate", "effective_date": "2027-01-04", "status": "Active"}],
		)

	def test_history_is_not_reopened_by_a_future_resume_outside_the_period(self):
		row = self.row()
		row.update(operational_status="Ended", billing_status="Ended", effective_end_date="2026-12-20")
		state = self.assignments.current_state(
			row, [{"suspended_on": "2026-12-01", "resumed_on": "2027-01-04"}]
		)
		self.assertEqual(state["operational_status"], "Ended")
		self.assertEqual(state["scheduled_changes"], [])
		self.assertFalse(state["dated_change"])

	def test_decorating_a_page_fetches_pause_history_once_including_duplicate_associations(self):
		rows = [self.row() for _ in range(100)]
		self.frappe.get_all.return_value = [
			dict(parent="service-1", suspended_on="2026-12-01", resumed_on="2027-01-04")
		]
		self.assignments.decorate_current_state(rows)
		self.frappe.get_all.assert_called_once()
		self.assertEqual(self.frappe.get_all.call_args.kwargs["filters"]["parent"], ("in", ["service-1"]))
		self.assertTrue(all(row["operational_status"] == "Suspended" for row in rows))
		self.frappe.get_all.reset_mock()
		self.assignments.decorate_current_state([])
		self.frappe.get_all.assert_not_called()

	def test_pending_transition_blocks_new_requests_and_earlier_direct_writes(self):
		row = self.row()
		pauses = [{"suspended_on": "2026-12-01", "resumed_on": "2027-01-04"}]
		with self.assertRaisesRegex(Exception, "scheduled change"):
			self.assignments.assert_transition_day(row, pauses, "2026-12-30")
		with self.assertRaisesRegex(Exception, "scheduled change"):
			self.assignments.assert_transition_day(row, pauses, "2027-01-10", within_request=True)
		# Staff may record an ordered sequence; this does not repeat the pending resume.
		self.assignments.assert_transition_day(row, pauses, "2027-01-05")

	def test_chronological_suspend_resume_end_remains_permitted(self):
		row = self.row()
		row["operational_status"] = "Suspended"
		pauses = [{"suspended_on": "2027-01-02", "resumed_on": None}]
		self.assignments.assert_transition_day(row, pauses, "2027-01-05")
		pauses[0]["resumed_on"] = "2027-01-05"
		row["operational_status"] = "Active"
		self.assignments.assert_transition_day(row, pauses, "2027-01-08")

	def production_methods(self, path, class_name, methods, **namespace):
		source = ROOT / path
		tree = ast.parse(source.read_text())
		cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
		cls.body = [node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name in methods]
		namespace.update(frappe=self.frappe, assignments=self.assignments)
		exec(compile(ast.Module(body=[cls], type_ignores=[]), str(source), "exec"), namespace)
		return namespace[class_name]

	def test_person_actions_are_suppressed_after_batch_enrichment(self):
		service = self.production_methods(
			"nexgen_msp/api/internal/services/user_360_service.py",
			"User360Service",
			{"_describe_service"},
			request_intents=types.SimpleNamespace(allowed_actions=lambda state: ["Resume"]),
		)
		row = self.row()
		row.update(
			self.assignments.current_state(row, [{"suspended_on": "2026-12-01", "resumed_on": "2027-01-04"}])
		)
		self.assertEqual(service._describe_service(row, {})["allowed_actions"], [])

	def test_production_lifecycle_guard_runs_before_any_write(self):
		from nexgen_msp.utils.errors import ValidationError

		doc = types.SimpleNamespace(operational_status="Active")
		data = self.row()
		data["suspension_log"] = [{"suspended_on": "2026-12-01", "resumed_on": "2027-01-04"}]
		doc.get = data.get
		service = self.production_methods(
			"nexgen_msp/api/internal/services/service_lifecycle_service.py",
			"ServiceLifecycleService",
			{"suspend"},
			RequestService=types.SimpleNamespace(_guard_internal=lambda: None),
			ValidationError=ValidationError,
		)
		service._assignment = Mock(return_value=doc)
		service._day = Mock(return_value=datetime.date(2026, 12, 30))
		service._write = Mock()
		with self.assertRaisesRegex(ValidationError, "scheduled change"):
			service.suspend("service-1", effective_date="2026-12-30")
		service._write.assert_not_called()

	def test_lifecycle_reads_the_locked_document_and_its_child_history(self):
		from nexgen_msp.utils.errors import NotFoundError, ValidationError

		self.frappe.db = types.SimpleNamespace(exists=Mock(return_value=True), sql=Mock())
		self.frappe.get_doc = Mock(return_value=object())
		service = self.production_methods(
			"nexgen_msp/api/internal/services/service_lifecycle_service.py",
			"ServiceLifecycleService",
			{"_assignment"},
			NotFoundError=NotFoundError,
			ValidationError=ValidationError,
		)
		service._assignment("service-1")
		self.frappe.get_doc.assert_called_once_with("MSP Service Assignment", "service-1", for_update=True)
		self.frappe.db.sql.assert_not_called()

	def test_open_uses_latest_assignment_after_target_lock_not_an_earlier_snapshot(self):
		from nexgen_msp.utils.errors import NotFoundError, ValidationError

		sequence = []
		self.frappe.db = types.SimpleNamespace(exists=Mock(return_value=True))
		# A nonlocking reader would still see the snapshot taken during pricing checks.
		self.frappe.get_all = Mock(return_value=[])
		self.frappe.get_doc = Mock()

		def current_read(query, params):
			self.assertEqual(sequence, ["target locked"])
			self.assertIn("for update", query.lower())
			self.assertEqual(params["target"], "person-1")
			sequence.append("current assignment read")
			return [("just-committed-assignment",)]

		self.frappe.db.sql = current_read
		service = self.production_methods(
			"nexgen_msp/api/internal/services/service_lifecycle_service.py",
			"ServiceLifecycleService",
			{"_open", "_open_assignment"},
			NotFoundError=NotFoundError,
			ValidationError=ValidationError,
			UserService=types.SimpleNamespace(_checked_request=lambda *args: None),
			OPEN_ASSIGNMENT_STATUSES=self.assignments.OPEN_ASSIGNMENT_STATUSES,
			TARGET_FIELD={"User": "client_user", "Device": "managed_device"},
		)
		service._service = lambda item: types.SimpleNamespace(name=item, stock_uom="Month")
		service._scope = lambda item, scope: scope
		service._target = lambda *args: types.SimpleNamespace(name="person-1", label="Person")
		service._day = lambda *args: datetime.date(2026, 12, 30)
		service._quantity = lambda value: value
		service._contract = lambda *args: None
		service._rate = lambda *args: {}
		service._lock_target = lambda *args: sequence.append("target locked")
		service._write = Mock()
		service._label = lambda item: item
		service._outcome = lambda doc: {"name": "duplicate"}
		self.frappe.utils.formatdate = str
		with self.assertRaisesRegex(ValidationError, "just-committed-assignment"):
			service._open("Active", customer="customer", service_item="service", target_scope="User")
		self.assertEqual(sequence, ["target locked", "current assignment read"])
		self.frappe.get_all.assert_not_called()
		self.frappe.get_doc.assert_not_called()
		service._write.assert_not_called()

	def test_locking_overlap_query_preserves_exact_target_and_follow_on_dates(self):
		db = sqlite3.connect(":memory:")
		self.addCleanup(db.close)
		db.execute(
			'create table "tabMSP Service Assignment" (name text, customer text, service_item text, assignment_scope text, client_user text, managed_device text, operational_status text, effective_end_date text)'
		)
		db.executemany(
			'insert into "tabMSP Service Assignment" values (?, ?, ?, ?, ?, ?, ?, ?)',
			[
				("closing", "customer", "service", "User", "person-1", None, "Ended", "2027-01-04"),
				("another-target", "customer", "service", "User", "person-2", None, "Active", None),
				("device", "customer", "service", "Device", None, "device-1", "Active", None),
			],
		)
		import re

		def sql(query, params):
			self.assertTrue(query.rstrip().lower().endswith("for update"))
			query = re.sub(r"\s+for update\s*$", "", query, flags=re.IGNORECASE)
			query = query.replace("%(open)s", "('Pending Setup','Active','Suspended')")
			query = re.sub(r"%\(([^)]+)\)s", r":\1", query)
			params = {
				key: (value.isoformat() if isinstance(value, datetime.date) else value)
				for key, value in params.items()
				if key != "open"
			}
			return db.execute(query, params).fetchall()

		self.frappe.db = types.SimpleNamespace(sql=sql)
		service = self.production_methods(
			"nexgen_msp/api/internal/services/service_lifecycle_service.py",
			"ServiceLifecycleService",
			{"_open_assignment"},
			OPEN_ASSIGNMENT_STATUSES=self.assignments.OPEN_ASSIGNMENT_STATUSES,
			TARGET_FIELD={"User": "client_user", "Device": "managed_device"},
		)
		self.assertEqual(
			service._open_assignment("customer", "service", "User", "person-1", "2027-01-04"), "closing"
		)
		self.assertIsNone(service._open_assignment("customer", "service", "User", "person-1", "2027-01-05"))
		self.assertEqual(service._open_assignment("customer", "service", "Device", "device-1"), "device")
		self.assertIsNone(service._open_assignment("customer", "service", "Device", "other-device"))

	def test_paginated_production_list_filters_before_counting_and_paging(self):
		# Execute the actual public read method's SQL against a local relational fixture.
		db = sqlite3.connect(":memory:")
		self.addCleanup(db.close)
		db.row_factory = sqlite3.Row
		db.execute(
			'create table "tabMSP Service Assignment" (name text, customer text, operational_status text, billing_status text, effective_start_date text, effective_end_date text, creation text)'
		)
		db.execute(
			'create table "tabMSP Service Suspension" (parent text, parenttype text, suspended_on text, resumed_on text)'
		)
		for index in range(3):
			db.execute(
				'insert into "tabMSP Service Assignment" values (?, ?, ?, ?, ?, ?, ?)',
				(
					f"service-{index}",
					"customer",
					"Active",
					"Billable",
					"2026-01-01",
					None,
					f"2026-01-0{index + 1}",
				),
			)
			db.execute(
				'insert into "tabMSP Service Suspension" values (?, ?, ?, ?)',
				(f"service-{index}", "MSP Service Assignment", "2026-12-01", "2027-01-04"),
			)
		import re

		def sql(query, params, as_dict=False):
			query = re.sub(r"%\(([^)]+)\)s", r":\1", query)
			rows = db.execute(query, params).fetchall()
			return [dict(row) for row in rows] if as_dict else [tuple(row) for row in rows]

		self.frappe.db = types.SimpleNamespace(sql=sql)
		self.frappe.utils.cint = lambda value: int(value or 0)
		self.frappe.get_all.side_effect = lambda *args, **kwargs: [
			dict(row)
			for row in db.execute('select parent, suspended_on, resumed_on from "tabMSP Service Suspension"')
		]
		service = self.production_methods(
			"nexgen_msp/api/portal/services/portal_service.py",
			"PortalService",
			{"list_service_assignments"},
			MAX_PAGE_LENGTH=200,
			ASSIGNMENT_FIELDS=[
				"name",
				"customer",
				"operational_status",
				"billing_status",
				"effective_start_date",
				"effective_end_date",
			],
		)
		service._resolve_customer = lambda customer: customer
		result = service.list_service_assignments(customer="customer", status="Suspended", page_length=2)
		self.assertEqual((result["total"], len(result["rows"]), result["has_more"]), (3, 2, True))
		self.assertTrue(
			all(
				row["operational_status"] == "Suspended" and row["billing_status"] == "On Hold"
				for row in result["rows"]
			)
		)
		self.assertEqual(service.list_service_assignments(customer="customer", status="Active")["total"], 0)
		self.frappe.get_all.assert_called_once()

	def test_sql_matches_python_for_status_filters_and_aggregates(self):
		db = sqlite3.connect(":memory:")
		self.addCleanup(db.close)
		db.execute(
			'create table "tabMSP Service Assignment" (name text, operational_status text, effective_start_date text, effective_end_date text)'
		)
		db.execute(
			'create table "tabMSP Service Suspension" (parent text, parenttype text, suspended_on text, resumed_on text)'
		)
		cases = [
			("resume", "Active", "2026-01-01", None, [("2026-12-01", "2027-01-04")]),
			("pause", "Suspended", "2026-01-01", None, [("2027-01-02", None)]),
			("ended", "Ended", "2026-01-01", "2027-01-08", [("2027-01-02", "2027-01-05")]),
			("start", "Active", "2027-01-04", None, []),
			("cancelled", "Cancelled", None, None, []),
			("pending", "Pending Setup", None, None, []),
			("draft", "Draft", None, None, []),
		]
		for name, status, started, ended, pauses in cases:
			db.execute(
				'insert into "tabMSP Service Assignment" values (?,?,?,?)', (name, status, started, ended)
			)
			db.executemany(
				'insert into "tabMSP Service Suspension" values (?,?,?,?)',
				[(name, "MSP Service Assignment", *pause) for pause in pauses],
			)
		for day in ("2026-12-30", "2027-01-02", "2027-01-04", "2027-01-05", "2027-01-08", "2027-01-09"):
			sql = self.assignments.status_sql("sa", date_sql=":on_date")
			values = dict(
				db.execute(f'select sa.name, {sql} from "tabMSP Service Assignment" sa', {"on_date": day})
			)
			for name, status, started, ended, pauses in cases:
				with self.subTest(day=day, name=name):
					state = self.assignments.current_state(
						dict(
							operational_status=status, effective_start_date=started, effective_end_date=ended
						),
						[dict(suspended_on=pause[0], resumed_on=pause[1]) for pause in pauses],
						on_date=day,
					)
					self.assertEqual(values[name], state["operational_status"])
			active = db.execute(
				f"select count(*) from \"tabMSP Service Assignment\" sa where {sql} = 'Active'",
				{"on_date": day},
			).fetchone()[0]
			self.assertEqual(active, sum(status == "Active" for status in values.values()))

	def test_contract_counts_use_the_site_day_when_the_database_day_differs(self):
		db = sqlite3.connect(":memory:")
		self.addCleanup(db.close)
		db.row_factory = sqlite3.Row
		db.create_function("curdate", 0, lambda: "2026-12-29")
		db.executescript(
			"""
            create table "tabCustomer" (name text, msp_free_of_charge integer, msp_last_billed_on text);
            create table "tabMSP Contract" (name text, customer text, title text, status text,
                start_date text, end_date text, billing_frequency text, currency text);
            create table "tabMSP Service Assignment" (name text, customer text, service_item text,
                operational_status text, effective_start_date text, effective_end_date text);
            create table "tabMSP Service Suspension" (parent text, parenttype text,
                suspended_on text, resumed_on text);
            create table "tabItem Price" (item_code text, customer text, selling integer,
                price_list_rate real, valid_from text, valid_upto text);
            insert into "tabCustomer" values ('customer', 0, null), ('free-customer', 1, null);
            insert into "tabMSP Service Assignment" values
                ('new', 'customer', 'service-1', 'Active', '2026-12-30', null),
                ('closing', 'customer', 'service-2', 'Ended', '2026-12-30', '2027-01-04'),
                ('paused', 'customer', 'service-3', 'Active', '2026-12-01', null),
                ('future', 'customer', 'service-4', 'Active', '2027-01-04', null),
                ('free', 'free-customer', 'service-1', 'Active', '2026-12-30', null);
            insert into "tabMSP Service Suspension" values
                ('paused', 'MSP Service Assignment', '2026-12-30', '2027-01-04');
            """
		)

		class Row(dict):
			__getattr__ = dict.get

		def sql(query, params, as_dict=False):
			bound = {}
			for key, values in params.items():
				markers = []
				for index, value in enumerate(values):
					marker = f"{key}_{index}"
					bound[marker] = value
					markers.append(f":{marker}")
				query = query.replace(f"%({key})s", "(" + ",".join(markers) + ")")
			rows = db.execute(query, bound).fetchall()
			return [Row(row) for row in rows] if as_dict else [tuple(row) for row in rows]

		self.frappe.db = types.SimpleNamespace(sql=sql)
		service = self.production_methods(
			"nexgen_msp/api/internal/services/contract_service.py",
			"ContractService",
			{"list_contracts"},
			OPEN_ASSIGNMENT_STATUSES=self.assignments.OPEN_ASSIGNMENT_STATUSES,
			LIVE_CONTRACT_STATUSES=("Active", "Suspended"),
		)
		service._guard_admin = Mock()
		billing = types.ModuleType("nexgen_msp.api.internal.services.billing_service")
		billing.BillingService = types.SimpleNamespace(net_covered=Mock(return_value={}))
		with patch.dict(sys.modules, {billing.__name__: billing}):
			rows = {row.customer: row for row in service.list_contracts()}
		self.assertEqual(rows["customer"]["active_services"], 2)
		self.assertEqual(rows["customer"]["billable_assignments"], 2)
		self.assertEqual(rows["free-customer"]["active_services"], 1)
		self.assertEqual(rows["free-customer"]["billable_assignments"], 0)


if __name__ == "__main__":
	unittest.main()
