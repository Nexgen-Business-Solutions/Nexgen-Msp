"""A delivery claims its comment from a fresh transaction before sending anything."""

import ast
import types
import unittest
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[2]
COMMENT = "MSP Request Comment"


class SnapshotConflict(Exception):
	"""MariaDB CHECKREAD/1020 is exposed as a deadlock by Frappe."""


class SnapshotConnection:
	def __init__(self, *, notified=0, stale_snapshot=False):
		self.notified = notified
		self.stale_snapshot = stale_snapshot
		self.locked = False

	def commit(self):
		self.stale_snapshot = False
		self.locked = False

	def sql(self, query, name, as_dict=False):
		if name != "comment-1" or "for update" not in query.lower() or not as_dict:
			raise AssertionError("Delivery must claim the current comment with a locking read")
		if self.stale_snapshot:
			raise SnapshotConflict("1020: Record has changed since last read")
		self.locked = True
		return [types.SimpleNamespace(notified=self.notified)]

	def set_value(self, doctype, name, field, value, update_modified=False):
		if not self.locked:
			raise AssertionError("The delivery claim must cover the notification marker")
		if (doctype, name, field) != (COMMENT, "comment-1", "notified") or update_modified:
			raise AssertionError("Delivery changes only its own notification marker")
		self.notified = value


class RequestCommentDeliveryTests(unittest.TestCase):
	def service(self, db):
		source = ROOT / "nexgen_msp/api/internal/services/request_comment_service.py"
		tree = ast.parse(source.read_text())
		service = next(node for node in tree.body if isinstance(node, ast.ClassDef))
		service.body = [
			node for node in service.body if isinstance(node, ast.FunctionDef) and node.name == "_deliver"
		]
		namespace = {"frappe": types.SimpleNamespace(db=db), "COMMENT": COMMENT}
		exec(compile(ast.Module(body=[service], type_ignores=[]), str(source), "exec"), namespace)
		return namespace["RequestCommentService"]

	def test_losing_worker_reads_the_committed_marker_without_repeating_delivery(self):
		# The caller loaded a comment before another worker committed notified=1.
		# A locking read against that old view raises CHECKREAD on MariaDB 11.8.
		db = SnapshotConnection(notified=1, stale_snapshot=True)
		service = self.service(db)
		service._tell = Mock()
		self.assertTrue(service._deliver(object(), types.SimpleNamespace(name="comment-1")))
		service._tell.assert_not_called()
		self.assertFalse(db.locked, "An already-settled comment must release its claim immediately")

	def test_first_worker_holds_the_claim_through_send_and_marker(self):
		db = SnapshotConnection()
		service = self.service(db)

		def send(*args):
			self.assertTrue(db.locked, "Sending must stay inside the claimed delivery transaction")
			return True

		service._tell = Mock(side_effect=send)
		self.assertTrue(service._deliver(object(), types.SimpleNamespace(name="comment-1")))
		service._tell.assert_called_once()
		self.assertEqual(db.notified, 1)
		self.assertFalse(db.locked)

	def test_failed_send_remains_owed_and_releases_the_claim(self):
		db = SnapshotConnection()
		service = self.service(db)
		service._tell = Mock(return_value=False)
		self.assertFalse(service._deliver(object(), types.SimpleNamespace(name="comment-1")))
		self.assertEqual(db.notified, 0)
		self.assertFalse(db.locked)


if __name__ == "__main__":
	unittest.main()
