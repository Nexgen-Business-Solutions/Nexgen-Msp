"""Adversarial checks for individually reviewed, source-bound scan exceptions."""

import copy
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_semgrep_baseline.py"
SPEC = importlib.util.spec_from_file_location("semgrep_baseline", SCRIPT)
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


class ReviewedSemgrepBaselineTests(unittest.TestCase):
	def setUp(self):
		folder = tempfile.TemporaryDirectory()
		self.addCleanup(folder.cleanup)
		self.repo = Path(folder.name)
		self.env = {
			**os.environ,
			"GIT_CONFIG_GLOBAL": str(self.repo / "gitconfig"),
			"GIT_CONFIG_NOSYSTEM": "1",
			"GIT_AUTHOR_NAME": "Gate Fixture",
			"GIT_AUTHOR_EMAIL": "gate@example.invalid",
			"GIT_COMMITTER_NAME": "Gate Fixture",
			"GIT_COMMITTER_EMAIL": "gate@example.invalid",
		}
		self.git("init", "--quiet")
		self.path = "nexgen_msp/api.py"
		(self.repo / "nexgen_msp").mkdir()
		(self.repo / self.path).write_text(
			'@frappe.whitelist(methods=["POST"])\n'
			"def endpoint(value=None):\n"
			"    return value\n\n"
			"def query(name):\n"
			'    return frappe.db.sql(f"select name from `tab{name}`")\n'
			"\ndef other(value=None):\n"
			"    return value\n"
		)
		(self.repo / "nexgen_msp" / "caller.py").write_text("def invoke():\n    return endpoint()\n")
		self.git("add", ".")
		self.git("commit", "--quiet", "-m", "Audited fixture")
		self.base = self.git("rev-parse", "HEAD").strip()
		(self.repo / "review.md").write_text("Review fixture\n")
		self.git("add", "review.md")
		self.git("commit", "--quiet", "-m", "Candidate fixture")
		self.head = self.git("rev-parse", "HEAD").strip()
		self.enterContext(patch.dict(gate.EXPECTED_POLICY, {"baseline_commit": self.base}))
		self.policy = dict(gate.EXPECTED_POLICY)
		self.finding = {
			"check_id": "rules.frappe.security.missing-argument-type-hint",
			"path": self.path,
			"start": {"line": 1, "col": 1},
			"end": {"line": 3, "col": 17},
			"extra": {"message": "The argument 'value' in function 'endpoint' is missing a type hint."},
		}
		self.subject = {"kind": "parameter", "function": "endpoint", "name": "value"}
		self.entry = {
			"id": "TYP-0001",
			"rule_id": self.finding["check_id"],
			"path": self.path,
			"subject": self.subject,
			"context_sha256": gate.source_context(self.repo, self.path, self.subject),
			"disposition": "accepted_legacy_debt",
			"reason": "The same untyped argument existed at the audited source; its interface migration is tracked.",
			"evidence": ["docs/review.md#endpoint"],
			"owner": "MSP maintainer",
			"tracking": "docs/backlog.md#api-typing",
			"reviewed_at": "2026-12-31",
			"expires_on": "2027-03-31",
			"baseline": {
				"status": "inherited",
				"subject": dict(self.subject),
				"context_sha256": gate.source_context(self.repo, self.path, self.subject, ref=self.base),
			},
		}
		self.registry = {
			"schema_version": 1,
			"policy": self.policy,
			"production_context_sha256": gate.production_context_sha256(self.repo),
			"findings": [self.entry],
		}
		self.metadata = {
			**self.policy,
			"head_commit": self.head,
			"scan_exit_code": 1,
			"frappe_rules_clean": True,
		}
		self.report = {"version": self.policy["engine_version"], "errors": [], "results": [self.finding]}

	def git(self, *args):
		return subprocess.run(
			["git", *args], cwd=self.repo, env=self.env, text=True, capture_output=True, check=True
		).stdout

	def evaluate(self, **kwargs):
		return gate.evaluate(
			kwargs.get("report", self.report),
			kwargs.get("registry", self.registry),
			kwargs.get("metadata", self.metadata),
			self.repo,
			today=kwargs.get("today", date(2026, 12, 31)),
		)

	def assert_rejected(self, **kwargs):
		result = self.evaluate(**kwargs)
		self.assertEqual(result["status"], "fail", result)
		self.assertTrue(result["errors"], result)
		return result

	def test_exact_review_accepts_debt_without_erasing_raw_findings(self):
		before = copy.deepcopy(self.report)
		result = self.evaluate()
		self.assertEqual(result["status"], "pass", result)
		self.assertEqual(result["decision"], "accepted_with_reviewed_findings")
		self.assertEqual(result["raw_findings"], 1)
		self.assertEqual(result["accepted_legacy_debt"], 1)
		self.assertEqual(result["reviewed_intentional"], 0)
		self.assertEqual(self.report, before)

	def test_new_parameter_is_not_covered_by_another_parameters_exception(self):
		report = copy.deepcopy(self.report)
		report["results"][0]["extra"]["message"] = (
			"The argument 'new_value' in function 'endpoint' is missing a type hint."
		)
		self.assert_rejected(report=report)

	def test_duplicate_match_cannot_consume_the_same_exception_twice(self):
		report = copy.deepcopy(self.report)
		report["results"].append(copy.deepcopy(self.finding))
		result = self.assert_rejected(report=report)
		self.assertEqual(result["raw_findings"], 2)

	def test_unreviewed_rule_is_blocking(self):
		report = copy.deepcopy(self.report)
		report["results"][0]["check_id"] = "rules.frappe.security.new-rule"
		self.assert_rejected(report=report)

	def test_parser_errors_fail_even_when_all_findings_are_reviewed(self):
		report = copy.deepcopy(self.report)
		report["errors"] = [{"type": "PartialParsing", "message": "Cannot parse source"}]
		self.assert_rejected(report=report)

	def test_tool_failure_is_not_converted_to_reviewed_acceptance(self):
		for exit_code in (2, 7, -1, True):
			with self.subTest(exit_code=exit_code):
				self.assert_rejected(metadata={**self.metadata, "scan_exit_code": exit_code})

	def test_pinned_error_mode_requires_consistent_exit_and_findings(self):
		self.assert_rejected(metadata={**self.metadata, "scan_exit_code": 0})
		self.assert_rejected(report={**self.report, "results": []})

	def test_every_runtime_policy_pin_is_checked(self):
		for key in self.policy:
			with self.subTest(pin=key):
				self.assert_rejected(metadata={**self.metadata, key: "changed"})

	def test_registry_cannot_redefine_the_approved_policy(self):
		registry = copy.deepcopy(self.registry)
		registry["policy"]["baseline_commit"] = self.head
		self.assert_rejected(registry=registry)

	def test_report_engine_version_and_rules_clean_state_are_checked(self):
		self.assert_rejected(report={**self.report, "version": "99.0.0"})
		self.assert_rejected(metadata={**self.metadata, "frappe_rules_clean": False})

	def test_report_must_belong_to_the_actual_candidate(self):
		self.assert_rejected(metadata={**self.metadata, "head_commit": self.base})

	def test_audited_base_must_be_the_candidates_actual_merge_base(self):
		self.git("checkout", "--orphan", "disconnected")
		self.git("commit", "--quiet", "-m", "Unrelated source history")
		head = self.git("rev-parse", "HEAD").strip()
		self.assert_rejected(metadata={**self.metadata, "head_commit": head})

	def test_changed_caller_invalidates_the_global_review_context(self):
		(self.repo / "nexgen_msp" / "caller.py").write_text("def invoke():\n    return endpoint(secret)\n")
		self.assert_rejected()

	def test_changed_local_context_fails_even_if_global_hash_is_refreshed(self):
		path = self.repo / self.path
		path.write_text(path.read_text().replace('methods=["POST"]', "allow_guest=True"))
		self.registry["production_context_sha256"] = gate.production_context_sha256(self.repo)
		self.assert_rejected()

	def test_untracked_production_source_and_missing_source_are_rejected(self):
		new_file = self.repo / "nexgen_msp" / "new_api.py"
		new_file.write_text("secret = 1\n")
		self.assert_rejected()
		new_file.unlink()
		(self.repo / self.path).unlink()
		self.assert_rejected()

	def test_baseline_evidence_must_match_the_original_commit(self):
		self.entry["baseline"]["context_sha256"] = "0" * 64
		self.assert_rejected()

	def test_parameter_cannot_claim_provenance_from_a_different_function(self):
		prior = {"kind": "parameter", "function": "other", "name": "value"}
		self.entry["baseline"]["subject"] = prior
		self.entry["baseline"]["context_sha256"] = gate.source_context(
			self.repo, self.path, prior, ref=self.base
		)
		self.assert_rejected()

	def test_new_parameter_gaps_cannot_be_relabelled_as_intentional_exceptions(self):
		self.entry["baseline"] = {"status": "introduced", "subject": None, "context_sha256": None}
		self.assert_rejected()
		self.entry["disposition"] = "reviewed_intentional"
		self.assert_rejected()

	def test_expired_or_incomplete_reviews_are_rejected(self):
		self.assert_rejected(today=date(2027, 4, 1))
		for field in ("reason", "evidence", "owner", "tracking"):
			with self.subTest(field=field):
				registry = copy.deepcopy(self.registry)
				registry["findings"][0][field] = [] if field == "evidence" else ""
				self.assert_rejected(registry=registry)

	def test_review_remains_valid_through_its_toronto_expiry_date(self):
		before_midnight = datetime(2027, 4, 1, 3, 59, tzinfo=UTC)
		after_midnight = datetime(2027, 4, 1, 4, 0, tzinfo=UTC)
		self.assertEqual(gate.review_date(before_midnight), date(2027, 3, 31))
		self.assertEqual(self.evaluate(today=gate.review_date(before_midnight))["status"], "pass")
		self.assert_rejected(today=gate.review_date(after_midnight))

	def test_duplicate_unrelated_helpers_do_not_make_a_unique_target_ambiguous(self):
		path = self.repo / self.path
		path.write_text(path.read_text() + "\ndef helper():\n    return 1\n\ndef helper():\n    return 2\n")
		self.assertEqual(
			gate.source_context(self.repo, self.path, self.subject), self.entry["context_sha256"]
		)

	def test_duplicate_target_definitions_cannot_share_an_exception(self):
		path = self.repo / self.path
		path.write_text(path.read_text() + "\ndef endpoint(value=None):\n    return value\n")
		with self.assertRaises(gate.GateError):
			gate.source_context(self.repo, self.path, self.subject)

	def test_removed_findings_do_not_leave_silent_unused_exceptions(self):
		self.assert_rejected(
			report={**self.report, "results": []}, metadata={**self.metadata, "scan_exit_code": 0}
		)

	def test_repeated_calls_have_distinct_subjects_and_nested_calls_are_excluded(self):
		path = self.repo / self.path
		path.write_text(
			"def outer():\n"
			"    frappe.db.commit()\n"
			"    def inner():\n"
			"        frappe.db.commit()\n"
			"    frappe.db.commit()\n"
		)
		finding = {
			"check_id": "rules.frappe.frappe-manual-commit",
			"path": self.path,
			"start": {"line": 5, "col": 5},
			"end": {"line": 5, "col": 23},
			"extra": {"message": "Review this transaction boundary."},
		}
		self.assertEqual(
			gate.describe_finding(self.repo, finding)["subject"],
			{"kind": "call", "function": "outer", "name": "frappe.db.commit", "ordinal": 2},
		)

	def test_path_traversal_and_duplicate_registry_identity_are_rejected(self):
		report = copy.deepcopy(self.report)
		report["results"][0]["path"] = "../outside.py"
		self.assert_rejected(report=report)
		registry = copy.deepcopy(self.registry)
		duplicate = copy.deepcopy(self.entry)
		duplicate["id"] = "TYP-0002"
		registry["findings"].append(duplicate)
		self.assert_rejected(registry=registry)
