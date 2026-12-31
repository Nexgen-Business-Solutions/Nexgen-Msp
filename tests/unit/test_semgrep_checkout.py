"""Exercise offline scan preparation with real Git and a local scanner boundary.

The fixed container mount paths are remapped into a temporary directory. The
scanner double performs real baseline checkout/writes, but does not analyze code.
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


class OfflineScanCheckoutTests(unittest.TestCase):
	def setUp(self):
		folder = tempfile.TemporaryDirectory()
		self.addCleanup(folder.cleanup)
		self.root = Path(folder.name)
		self.source = self.root / "source"
		self.source.mkdir()
		self.worktree = self.root / "scanner-source"
		self.results = self.root / "results"
		self.results.mkdir()
		self.bin = self.root / "bin"
		self.bin.mkdir()
		self.env = {
			**os.environ,
			"GIT_CONFIG_GLOBAL": str(self.root / "gitconfig"),
			"GIT_CONFIG_NOSYSTEM": "1",
			"GIT_AUTHOR_NAME": "Scanner Fixture",
			"GIT_AUTHOR_EMAIL": "scanner@example.invalid",
			"GIT_COMMITTER_NAME": "Scanner Fixture",
			"GIT_COMMITTER_EMAIL": "scanner@example.invalid",
			"PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
			"MSP_SCAN_ARGS": str(self.root / "scan-args"),
			"MSP_SCAN_DIRECTORY": str(self.root / "scan-directory"),
			"MSP_SCANNED_HEAD": str(self.root / "scanned-head"),
			"MSP_BASELINE_CONTENT": str(self.root / "baseline-content"),
		}
		self.git("init", "--quiet")
		(self.source / ".gitignore").write_text(".ruff_cache/\n")
		(self.source / "fixture.py").write_text("VALUE = 1\n")
		self.git("add", ".")
		self.git("commit", "--quiet", "-m", "Base fixture")
		self.base = self.git("rev-parse", "HEAD").strip()
		(self.source / "fixture.py").write_text("VALUE = 2\n")
		self.git("commit", "--quiet", "-am", "Head fixture")
		self.head = self.git("rev-parse", "HEAD").strip()
		self.env.update(MSP_BASE_SHA=self.base, MSP_HEAD_SHA=self.head)
		script = Path(__file__).resolve().parents[2] / "scripts" / "run_semgrep_offline.sh"
		self.runner = self.root / "run-scan.sh"
		self.runner.write_text(
			script.read_text()
			.replace("/tmp/msp-semgrep-source", str(self.worktree))
			.replace("/src", str(self.source))
			.replace("/results", str(self.results))
		)
		scanner = self.bin / "semgrep"
		scanner.write_text(
			"#!/bin/sh\nset -eu\n"
			'if [ "$1" = "--version" ]; then printf "1.190.0\\n"; exit 0; fi\n'
			'printf "%s\\n" "$@" > "$MSP_SCAN_ARGS"\n'
			'pwd > "$MSP_SCAN_DIRECTORY"\n'
			'git rev-parse HEAD > "$MSP_SCANNED_HEAD"\n'
			'git checkout --quiet --detach "$MSP_BASE_SHA"\n'
			'cat fixture.py > "$MSP_BASELINE_CONTENT"\n'
			'printf "scanner write\\n" >> fixture.py\n'
			'exit "${MSP_SCANNER_RESULT:-0}"\n'
		)
		scanner.chmod(0o755)

	def git(self, *args):
		return subprocess.run(
			["git", *args], cwd=self.source, env=self.env, check=True, capture_output=True, text=True
		).stdout

	def scan(self, **env):
		return subprocess.run(
			["sh", str(self.runner)], env={**self.env, **env}, capture_output=True, text=True
		)

	def test_unreadable_ignored_cache_does_not_block_exact_revision_scan(self):
		cache = self.source / ".ruff_cache" / "0.14.10" / "cache-entry"
		cache.parent.mkdir(parents=True)
		cache.write_text("ignored host cache\n")
		cache.chmod(0)
		self.addCleanup(cache.chmod, 0o600)
		result = self.scan()
		self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
		self.assertEqual((self.root / "scanned-head").read_text().strip(), self.head)
		self.assertEqual((self.root / "baseline-content").read_text(), "VALUE = 1\n")
		self.assertEqual((self.source / "fixture.py").read_text(), "VALUE = 2\n")
		self.assertEqual(self.git("rev-parse", "HEAD").strip(), self.head)
		self.assertEqual(self.git("status", "--porcelain"), "")
		self.assertFalse((self.worktree / ".ruff_cache").exists())
		self.assertEqual(
			(self.root / "scan-args").read_text().splitlines(),
			[
				"scan",
				"--oss-only",
				"--metrics=off",
				"--disable-version-check",
				"--error",
				"--strict",
				"--json",
				"--output",
				str(self.results / "semgrep.json"),
				"--baseline-commit",
				self.base,
				"--config",
				"/rules/frappe",
				"--config",
				"/rules/python-correctness.yml",
				".",
			],
		)
		self.assertEqual((self.results / "engine-version.txt").read_text().strip(), "1.190.0")
		self.assertEqual(
			json.loads((self.results / "source-revisions.json").read_text()),
			{"head_commit": self.head, "baseline_commit": self.base},
		)

	def test_foreign_owned_source_is_cloned_without_trusting_unrelated_repositories(self):
		result = self.scan(GIT_TEST_ASSUME_DIFFERENT_OWNER="1")
		self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
		self.assertEqual((self.root / "scanned-head").read_text().strip(), self.head)
		self.assertEqual((self.root / "baseline-content").read_text(), "VALUE = 1\n")
		self.assertEqual((self.source / "fixture.py").read_text(), "VALUE = 2\n")

		unrelated = self.root / "unrelated"
		self.git("init", "--quiet", str(unrelated))
		untrusted_status = subprocess.run(
			["git", "-C", str(unrelated), "status", "--porcelain"],
			env={**self.env, "GIT_TEST_ASSUME_DIFFERENT_OWNER": "1"},
			capture_output=True,
			text=True,
		)
		self.assertNotEqual(untrusted_status.returncode, 0)
		self.assertIn("dubious ownership", untrusted_status.stderr)

	def test_tracked_changes_cannot_be_hidden_by_the_disposable_clone(self):
		(self.source / "fixture.py").write_text("VALUE = 3\n")
		result = self.scan()
		self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
		self.assertFalse((self.root / "scan-args").exists())

	def test_untracked_source_cannot_be_hidden_by_the_disposable_clone(self):
		(self.source / "untracked.py").write_text("VALUE = 3\n")
		result = self.scan()
		self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
		self.assertFalse((self.root / "scan-args").exists())

	def test_wrong_head_revision_cannot_be_scanned(self):
		result = self.scan(MSP_HEAD_SHA=self.base)
		self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
		self.assertFalse((self.root / "scan-args").exists())

	def test_head_cannot_be_used_as_its_own_baseline(self):
		result = self.scan(MSP_BASE_SHA=self.head)
		self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
		self.assertFalse((self.root / "scan-args").exists())

	def test_scanner_failure_is_not_reported_as_a_pass(self):
		result = self.scan(MSP_SCANNER_RESULT="1")
		self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
		self.assertTrue((self.root / "scan-args").exists())

	def test_scanner_tool_error_preserves_its_raw_exit_code(self):
		result = self.scan(MSP_SCANNER_RESULT="2")
		self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
		self.assertTrue((self.root / "scan-args").exists())
