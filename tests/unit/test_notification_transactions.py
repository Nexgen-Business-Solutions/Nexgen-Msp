"""Production notification functions with explicit transaction/callback boundaries.

These are fast fault-injection regressions. Native queue/savepoint behavior is also
covered in nexgen_msp.tests.test_notification_transactions under the real bench.
"""

import ast
import datetime
import importlib.util
import itertools
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]


class Callbacks:
	def __init__(self):
		self.functions = []

	def add(self, function):
		self.functions.append(function)

	def run(self):
		while self.functions:
			self.functions.pop(0)()

	def reset(self):
		self.functions.clear()

	def __len__(self):
		return len(self.functions)

	def cut(self, count):
		out = self.functions[count:]
		del self.functions[count:]
		return out

	def truncate(self, count):
		self.cut(count)


class Transaction:
	def __init__(self):
		self.pending = []
		self.durable = []
		self.points = {}
		self.commits = 0
		self.rollbacks = []
		self.reject_rollback = False
		for name in ("before_commit", "after_commit", "before_rollback", "after_rollback"):
			setattr(self, name, Callbacks())

	def exists(self, doctype, name):
		return (doctype, name) in self.pending + self.durable

	def commit(self):
		self.before_rollback.reset()
		self.after_rollback.reset()
		self.before_commit.run()
		self.durable.extend(self.pending)
		self.pending = []
		self.points.clear()
		self.commits += 1
		self.after_commit.run()

	def savepoint(self, name):
		self.points[name] = len(self.pending)

	def release_savepoint(self, name):
		del self.points[name]

	def rollback(self, *, save_point=None):
		self.rollbacks.append(save_point)
		if self.reject_rollback:
			raise RuntimeError("connection lost while rolling back")
		if save_point:
			self.pending = self.pending[: self.points[save_point]]
		else:
			self.before_commit.reset()
			self.after_commit.reset()
			self.before_rollback.run()
			self.pending = []
			self.points.clear()
			self.after_rollback.run()


class NotificationTransactions(unittest.TestCase):
	def setUp(self):
		self.db = Transaction()
		self.frappe = types.ModuleType("frappe")
		self.frappe.db = self.db
		self.frappe.local = types.SimpleNamespace()
		self.frappe.get_all = Mock(return_value=[])
		self.frappe.utils = types.SimpleNamespace(
			now_datetime=datetime.datetime.now, escape_html=lambda value: value
		)
		counter = itertools.count()
		self.frappe.generate_hash = lambda **kwargs: f"unique{next(counter)}"
		self.frappe.get_traceback = lambda: "injected queue failure"
		self.frappe.log_error = Mock()
		self.frappe.render_template = lambda text, context: text
		self.frappe.get_doc = lambda *args: types.SimpleNamespace(
			subject="subject", response_html="html", response=None
		)

		def new_doc(doctype):
			doc = types.SimpleNamespace()
			doc.insert = lambda **kwargs: self.db.pending.append((doctype, doc.name))
			return doc

		self.frappe.new_doc = new_doc
		spec = importlib.util.spec_from_file_location(
			"notification_transactions_under_test", ROOT / "nexgen_msp/utils/notifications.py"
		)
		self.module = importlib.util.module_from_spec(spec)
		modules = patch.dict(sys.modules, {"frappe": self.frappe, spec.name: self.module})
		modules.start()
		self.addCleanup(modules.stop)
		spec.loader.exec_module(self.module)
		self.module.TEMPLATES = {"Fixture": {"subject": "subject", "body": "html"}}
		self.module._settings_for = lambda name: {"enabled": True, "rule_key": "fixture"}
		self.module._company_of = lambda *args: "Customer-1"
		self.module._channels = lambda settings, name, recipients, cc, *args: {
			"to": recipients,
			"cc": cc,
			"bcc": [],
			"skipped": [],
		}
		self.module._record_skips = Mock()
		self.module._record_event_send = Mock()
		self.group = {
			"recipients": ["accountant@example.test"],
			"cc": [],
			"bcc": [],
			"subject": "subject",
			"html": "body",
			"language": {},
		}
		self.module._by_language = lambda *args: [self.group]

	def send(self):
		return self.module.send("Fixture", ["accountant@example.test"], {})

	def staged_queue(self, *args):
		self.db.pending.append(("Email Queue", "QUEUE-1"))
		return types.SimpleNamespace(name="QUEUE-1")

	def test_missing_template_render_preserves_callers_write_and_savepoint(self):
		self.db.savepoint("caller")
		self.db.pending.append(("Caller record", "WORK-1"))
		self.frappe.render_template = Mock(side_effect=RuntimeError("render failed"))
		with self.assertRaisesRegex(RuntimeError, "render failed"):
			self.module.render("Fixture", {})
		self.assertEqual(self.db.commits, 0)
		self.db.rollback(save_point="caller")
		self.assertEqual(self.db.pending + self.db.durable, [])

	def test_template_overview_does_not_commit_the_callers_work(self):
		path = ROOT / "nexgen_msp/api/internal/services/notification_template_service.py"
		tree = ast.parse(path.read_text())
		service = next(n for n in tree.body if isinstance(n, ast.ClassDef))
		service.body = [n for n in service.body if isinstance(n, ast.FunctionDef) and n.name == "overview"]
		namespace = {
			"frappe": self.frappe,
			"notifications": self.module,
			"registry": types.SimpleNamespace(BY_TEMPLATE={}, LOCALES=[], FALLBACK_LOCALE="en"),
			"LOCALE": "Locale",
		}
		exec(compile(ast.Module(body=[service], type_ignores=[]), str(path), "exec"), namespace)
		service = namespace["NotificationTemplateService"]
		service._guard = Mock()
		self.db.savepoint("caller")
		self.db.pending.append(("Caller record", "WORK-1"))
		service.overview()
		self.assertEqual(self.db.commits, 0)
		self.db.rollback(save_point="caller")
		self.assertEqual(self.db.pending + self.db.durable, [])

	def test_explicit_migration_template_seed_still_commits(self):
		self.assertEqual(self.module.ensure_templates(), ["Fixture"])
		self.assertEqual(self.db.commits, 1)
		self.assertIn(("Email Template", "Fixture"), self.db.durable)

	def test_exception_after_queue_insert_rolls_back_only_the_attempt(self):
		self.db.pending.append(("Caller record", "WORK-1"))
		self.db.savepoint("caller")

		def fail(*args):
			self.staged_queue()
			raise RuntimeError("after queue insert")

		self.module._hand_over = fail
		self.assertIs(self.send(), False)
		self.assertEqual(self.db.pending, [("Caller record", "WORK-1")])
		self.assertIn("caller", self.db.points)
		self.assertEqual(self.db.commits, 0)

	def test_empty_queue_result_is_not_success(self):
		self.module._hand_over = lambda *args: []
		self.assertIs(self.send(), False)
		self.module._record_event_send.assert_not_called()

	def test_failed_attempt_drops_only_its_new_callbacks(self):
		outer = Mock()
		unaccepted = Mock()
		self.db.after_commit.add(outer)

		def queue_without_receipt(*args):
			self.db.after_commit.add(unaccepted)
			return None

		self.module._hand_over = queue_without_receipt
		self.assertIs(self.send(), False)
		self.db.commit()
		outer.assert_called_once_with()
		unaccepted.assert_not_called()

	def test_later_language_failure_undoes_uncommitted_earlier_groups(self):
		self.module._by_language = lambda *args: [self.group, self.group]
		calls = itertools.count()

		def group_send(*args):
			if next(calls):
				raise RuntimeError("second group")
			return self.staged_queue()

		self.module._hand_over = group_send
		self.assertIs(self.send(), False)
		self.assertEqual(self.db.pending + self.db.durable, [])

	def test_success_keeps_the_queue_and_caller_callbacks_uncommitted(self):
		outer, mail = Mock(), Mock()
		self.db.after_commit.add(outer)

		def queue(*args):
			self.db.after_commit.add(mail)
			return self.staged_queue()

		self.module._hand_over = queue
		result = self.send()
		self.assertEqual(result.name, "QUEUE-1")
		self.assertEqual(self.db.commits, 0)
		self.db.commit()
		outer.assert_called_once_with()
		mail.assert_called_once_with()
		self.assertEqual(self.db.durable, [("Email Queue", "QUEUE-1")])

	def test_intervening_commit_returns_falsey_unknown_without_claiming_rollback(self):
		def committed_then_failed(*args):
			self.staged_queue()
			self.db.commit()
			raise RuntimeError("response lost after commit")

		self.module._hand_over = committed_then_failed
		result = self.send()
		self.assertEqual(self.module.delivery_state(result), "Unknown")
		self.assertFalse(result, "Unknown is not delivery success")
		self.assertEqual(self.db.rollbacks, [])
		self.assertEqual(self.db.durable, [("Email Queue", "QUEUE-1")])
		self.module._record_event_send.assert_called()
		self.assertIsNone(self.module._record_event_send.call_args.args[4])

	def test_failed_savepoint_rollback_is_unknown_and_not_safe_to_retry(self):
		self.db.reject_rollback = True
		self.module._hand_over = Mock(side_effect=RuntimeError("queue failed"))
		result = self.send()
		self.assertEqual(self.module.delivery_state(result), "Unknown")
		self.assertFalse(result)

	def test_plaintext_now_uses_after_commit_and_a_traceable_notification_queue(self):
		queue = types.SimpleNamespace(name="QUEUE-1", send=Mock())
		builder = Mock()
		builder.process.return_value = queue
		constructor = Mock(return_value=builder)
		queue_module = types.ModuleType("frappe.email.doctype.email_queue.email_queue")
		queue_module.QueueBuilder = constructor
		with patch.dict(sys.modules, {queue_module.__name__: queue_module}):
			self.module.hand_to_queue(
				["accountant@example.test"], "subject", "<p>body</p>", text="body", now=True
			)
		self.assertTrue(constructor.call_args.kwargs["is_notification"])
		builder.process.assert_called_once_with(send_now=False)
		queue.send.assert_not_called()
		self.db.commit()
		queue.send.assert_called_once_with()

	def test_html_queue_uses_the_native_notification_flag(self):
		self.frappe.sendmail = Mock(return_value=types.SimpleNamespace(name="QUEUE-1"))
		self.module.hand_to_queue(["accountant@example.test"], "subject", "html")
		self.assertTrue(self.frappe.sendmail.call_args.kwargs["is_notification"])

	def comments(self, methods):
		path = ROOT / "nexgen_msp/api/internal/services/request_comment_service.py"
		tree = ast.parse(path.read_text())
		service = next(n for n in tree.body if isinstance(n, ast.ClassDef))
		service.body = [n for n in service.body if isinstance(n, ast.FunctionDef) and n.name in methods]
		namespace = {
			"frappe": self.frappe,
			"notifications": self.module,
			"COMMENT": "MSP Request Comment",
			"REQUEST": "MSP Request",
			"FOR_OUR_TEAM": "team",
			"MENTION": "mention",
		}
		exec(compile(ast.Module(body=[service], type_ignores=[]), str(path), "exec"), namespace)
		return namespace["RequestCommentService"]

	def test_comment_delivery_preserves_an_unknown_marker_for_review(self):
		service = self.comments({"_deliver"})
		self.db.sql = Mock(return_value=[types.SimpleNamespace(notified=0)])
		self.db.set_value = Mock()
		receipt = self.module.UncertainDelivery("Review the queue.")
		service._tell = Mock(return_value=receipt)
		result = service._deliver(object(), types.SimpleNamespace(name="COMMENT-1"))
		self.assertIs(result, receipt)
		self.db.set_value.assert_not_called()

	def test_owed_counter_does_not_count_false_or_unknown_as_sent(self):
		service = self.comments({"deliver_owed"})
		self.frappe.get_all = Mock(
			return_value=[{"name": f"COMMENT-{n}", "request": "REQUEST-1"} for n in range(3)]
		)
		self.db.get_value = Mock(return_value=types.SimpleNamespace(name="REQUEST-1"))
		service._deliver = Mock(side_effect=[False, self.module.UncertainDelivery("Review."), True])
		self.assertEqual(service.deliver_owed(), {"owed": 3, "sent": 1})

	def test_previous_unknown_comment_is_neither_requeued_nor_marked_complete(self):
		service = self.comments({"_tell"})
		service._company_side = lambda doc: ["accountant@example.test"]
		service._already_told = lambda comment, occurrence: ["accountant@example.test"]
		service._named_to_tell = lambda doc, comment: []
		service._unconfirmed = lambda comment: True
		service._context = lambda *args: {}
		registry = types.ModuleType("nexgen_msp.api.internal.services.notification_registry")
		registry.rule = lambda key: {"template_name": "Fixture"}
		package = types.ModuleType("nexgen_msp.api.internal.services")
		package.notification_registry = registry
		settings = types.ModuleType("nexgen_msp.api.internal.services.notification_settings_service")
		settings.NotificationSettingsService = types.SimpleNamespace(effective=lambda key: {"enabled": True})
		self.module.send = Mock()
		with patch.dict(
			sys.modules, {package.__name__: package, registry.__name__: registry, settings.__name__: settings}
		):
			receipt = service._tell(
				types.SimpleNamespace(name="REQUEST-1"),
				types.SimpleNamespace(
					name="COMMENT-1", notification_rule="customer", author_user="author@example.test"
				),
			)
		self.assertEqual(self.module.delivery_state(receipt), "Unknown")
		self.module.send.assert_not_called()


if __name__ == "__main__":
	unittest.main()
