#!/usr/bin/env python3
"""Fail-closed adjudication of individually reviewed Semgrep findings.

This does not run Semgrep, rewrite its report, change its rules, or move its base.
An accepted result retains raw findings/counts and names each reviewed exception.
Exact local source and a conservative tracked-source digest bind every review to
its production context, including callers outside the matched function.
"""

import argparse
import ast
import hashlib
import json
import re
import subprocess
from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from functools import lru_cache
from operator import attrgetter
from pathlib import Path, PurePosixPath
from zoneinfo import ZoneInfo

EXPECTED_POLICY = {
	"baseline_commit": "3dd2e89af419184168f556bb2673b8253c1602ac",
	"engine_version": "1.190.0",
	"engine_image": "semgrep/semgrep:1.190.0@sha256:7addb2e70ff1a67e571b3b5ace219c6148b3cb0ba533008a6e1cf5d6ef164402",
	"frappe_rules_commit": "81a6e3d47a328249e8ddf04c586e493dd5553002",
	"python_rules_sha256": "e2bc7707be622c085685d174ef425567b50da8093b47d310316608de88ccdae1",
}

RULE_SUBJECTS = {
	"rules.frappe.security.missing-argument-type-hint": ("parameter", None),
	"rules.frappe.security.frappe-sql-format-injection": ("call", "frappe.db.sql"),
	"rules.frappe.security.guest-whitelisted-method": ("endpoint", None),
	"rules.frappe.frappe-manual-commit": ("call", "frappe.db.commit"),
}
PRODUCTION_PREFIXES = ("nexgen_msp/", "frontend/src/")
PRODUCTION_FILES = frozenset(
	{
		"pyproject.toml",
		"package.json",
		"frontend/package.json",
		"frontend/package-lock.json",
		"frontend/yarn.lock",
	}
)
DISPOSITIONS = frozenset({"accepted_legacy_debt", "reviewed_intentional"})
HEX_40 = re.compile(r"[0-9a-f]{40}\Z")
HEX_64 = re.compile(r"[0-9a-f]{64}\Z")
QUALIFIED_NAME = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\Z")
REVIEW_TIMEZONE = "America/Toronto"


class GateError(ValueError):
	"""Evidence is incomplete, changed, ambiguous, or outside the approved scope."""


def _require(condition, message):
	if not condition:
		raise GateError(message)


def _canonical(value):
	return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _git(repo, *args):
	result = subprocess.run(["git", *args], cwd=repo, capture_output=True, check=False)
	_require(result.returncode == 0, f"Git evidence could not be read: {' '.join(args[:2])}")
	return result.stdout


def _path(value):
	_require(isinstance(value, str) and value, "A finding needs an explicit repository-relative path")
	p = PurePosixPath(value)
	_require(not p.is_absolute() and ".." not in p.parts and "\\" not in value, "Unsafe finding path")
	_require(str(p) not in (".", ""), "Empty finding path")
	return str(p)


def _current_bytes(repo, path):
	root = Path(repo).resolve()
	target = root / _path(path)
	_require(target.resolve().is_relative_to(root), f"Source escapes the repository: {path}")
	_require(not target.is_symlink() and target.is_file(), f"Missing or symlinked source: {path}")
	return target.read_bytes()


@lru_cache(maxsize=256)
def _committed_bytes(repo, ref, path):
	_require(bool(HEX_40.fullmatch(ref)), "Source evidence requires a full commit SHA")
	return _git(repo, "show", f"{ref}:{_path(path)}")


def _source_bytes(repo, path, ref=None):
	if ref is None:
		return _current_bytes(repo, path)
	return _committed_bytes(str(Path(repo).resolve()), ref, _path(path))


def _callee(node):
	if isinstance(node, ast.Name):
		return node.id
	if isinstance(node, ast.Attribute):
		parent = _callee(node.value)
		return f"{parent}.{node.attr}" if parent else None
	return None


def _bounds(node):
	decorators = getattr(node, "decorator_list", [])
	start = min([(node.lineno, node.col_offset), *((d.lineno, d.col_offset - 1) for d in decorators)])
	return start, (node.end_lineno, node.end_col_offset)


class _SourceIndex:
	def __init__(self, content):
		self.content = content
		self.lines = content.splitlines(keepends=True)
		self.tree = ast.parse(content)
		self.functions = {}
		self.function_nodes = []
		self.ambiguous = set()
		self.calls = defaultdict(list)
		self._walk(self.tree, (), "<module>")
		for calls in self.calls.values():
			calls.sort(key=attrgetter("lineno", "col_offset"))

	def _walk(self, node, names, owner):
		if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
			names = (*names, node.name)
			owner = ".".join(names)
			if owner in self.functions:
				self.ambiguous.add(owner)
			self.functions[owner] = node
			self.function_nodes.append((owner, node))
		elif isinstance(node, ast.ClassDef):
			names = (*names, node.name)
		if isinstance(node, ast.Call):
			self.calls[owner].append(node)
		for child in ast.iter_child_nodes(node):
			self._walk(child, names, owner)

	def function_for_span(self, start, end):
		candidates = [
			(name, node)
			for name, node in self.function_nodes
			if _bounds(node)[0] <= start and end <= _bounds(node)[1]
		]
		_require(candidates, "Finding span has no enclosing function")
		return min(candidates, key=lambda item: item[1].end_lineno - _bounds(item[1])[0][0])

	def context(self, subject):
		_validate_subject(subject)
		name = subject["function"]
		_require(name not in self.ambiguous, f"Ambiguous reviewed function definition: {name}")
		if name == "<module>":
			_require(subject["kind"] == "call", "Only call findings may use module context")
			node = None
		else:
			_require(name in self.functions, f"Reviewed function no longer exists: {name}")
			node = self.functions[name]
		if subject["kind"] == "parameter":
			args = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
			args.extend(arg for arg in (node.args.vararg, node.args.kwarg) if arg)
			matches = [arg for arg in args if arg.arg == subject["name"]]
			_require(
				len(matches) == 1 and matches[0].annotation is None, "Reviewed untyped parameter changed"
			)
		elif subject["kind"] == "endpoint":
			_require(node.name == subject["name"], "Endpoint subject does not match its function")
		else:
			matches = [call for call in self.calls[name] if _callee(call.func) == subject["name"]]
			_require(len(matches) >= subject["ordinal"], "Reviewed call occurrence no longer exists")
		if node is None:
			return self.content
		return "".join(self.lines[_bounds(node)[0][0] - 1 : node.end_lineno])


@lru_cache(maxsize=128)
def _parse_source(content):
	return _SourceIndex(content)


def _index(repo, path, ref=None):
	try:
		return _parse_source(_source_bytes(repo, path, ref).decode("utf-8"))
	except (SyntaxError, UnicodeError) as exc:
		raise GateError(f"Source cannot be parsed for context: {path}") from exc


def _validate_subject(subject):
	_require(isinstance(subject, dict), "Missing structured finding subject")
	kind = subject.get("kind")
	_require(kind in ("parameter", "call", "endpoint"), "Unknown finding subject kind")
	keys = {"kind", "function", "name"} | ({"ordinal"} if kind == "call" else set())
	_require(set(subject) == keys, "Finding subject has missing or unexpected identity fields")
	function = subject["function"]
	_require(
		isinstance(function, str) and (function == "<module>" or QUALIFIED_NAME.fullmatch(function)),
		"Invalid qualified function identity",
	)
	_require(
		isinstance(subject["name"], str) and QUALIFIED_NAME.fullmatch(subject["name"]), "Invalid subject name"
	)
	if kind == "call":
		_require(type(subject["ordinal"]) is int and subject["ordinal"] > 0, "Invalid call occurrence")


def source_context(repo, path, subject, ref=None):
	"""SHA256 of exact decorated-function lines (or module), including line endings."""
	return hashlib.sha256(_index(repo, path, ref).context(subject).encode("utf-8")).hexdigest()


def _is_production(path):
	return path.startswith(PRODUCTION_PREFIXES) or path in PRODUCTION_FILES


def production_context_sha256(repo):
	"""Hash tracked source CONTENT, not commit identity/mtime; roots are fixed above.

	Embedded application tests/assets are included conservatively. Separate docs,
	gate scripts, and root tests can evolve without silently accepting source edits.
	"""
	tracked = _git(repo, "ls-files", "--cached", "-z").decode("utf-8").split("\0")
	untracked = _git(repo, "ls-files", "--others", "--exclude-standard", "-z").decode("utf-8").split("\0")
	_require(
		not any(_is_production(path) for path in untracked if path), "Untracked production source exists"
	)
	manifest = [
		[path, hashlib.sha256(_current_bytes(repo, path)).hexdigest()]
		for path in sorted(set(tracked))
		if path and _is_production(path)
	]
	_require(manifest, "No tracked production context was found")
	return hashlib.sha256(_canonical(manifest)).hexdigest()


def _position(value):
	_require(isinstance(value, dict), "Missing finding span")
	line, col = value.get("line"), value.get("col")
	_require(type(line) is int and type(col) is int and line > 0 and col > 0, "Invalid finding span")
	return line, col - 1


def describe_finding(repo, finding):
	"""Map real Semgrep JSON to one source-verified rule/path/function/subject."""
	_require(isinstance(finding, dict), "Malformed scan finding")
	rule = finding.get("check_id")
	_require(rule in RULE_SUBJECTS, f"Unreviewed rule: {rule}")
	path = _path(finding.get("path"))
	start, end = _position(finding.get("start")), _position(finding.get("end"))
	_require(start < end, "Empty or reversed finding span")
	index = _index(repo, path)
	kind, callee = RULE_SUBJECTS[rule]
	if kind == "call":
		candidates = [
			(owner, call)
			for owner, calls in index.calls.items()
			for call in calls
			if _callee(call.func) == callee and _bounds(call)[0] <= start and end <= _bounds(call)[1]
		]
		_require(candidates, "SQL/transaction finding does not identify a reviewed call")
		owner, call = min(
			candidates,
			key=lambda item: (
				item[1].end_lineno - item[1].lineno,
				item[1].end_col_offset - item[1].col_offset,
			),
		)
		peers = [node for node in index.calls[owner] if _callee(node.func) == callee]
		subject = {"kind": kind, "function": owner, "name": callee, "ordinal": peers.index(call) + 1}
	else:
		owner, function = index.function_for_span(start, end)
		if kind == "parameter":
			extra = finding.get("extra")
			_require(
				isinstance(extra, dict) and isinstance(extra.get("message"), str),
				"Missing parameter identity",
			)
			match = re.search(
				r"The argument '([^']+)' in function '([^']+)' is missing a type hint", extra["message"]
			)
			_require(
				match is not None and match[2] == function.name, "Parameter message does not match source"
			)
			name = match[1]
		else:
			name = function.name
		subject = {"kind": kind, "function": owner, "name": name}
	return {
		"rule_id": rule,
		"path": path,
		"subject": subject,
		"context_sha256": source_context(repo, path, subject),
	}


def finding_identity(rule_id, path, subject):
	_validate_subject(subject)
	return _canonical({"rule_id": rule_id, "path": _path(path), "subject": subject}).decode("utf-8")


def _substantive(value):
	return (
		isinstance(value, str)
		and bool(value.strip())
		and value.strip().lower() not in {"todo", "tbd", "pending", "unreviewed"}
	)


def review_date(at=None):
	"""Reviews are valid through expires_on in the owner's Toronto calendar date."""
	return (at or datetime.now(UTC)).astimezone(ZoneInfo(REVIEW_TIMEZONE)).date()


def _validate_entry(repo, entry, today):
	_require(isinstance(entry, dict), "Malformed registry entry")
	identifier = entry.get("id")
	_require(
		isinstance(identifier, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}", identifier),
		"Invalid registry ID",
	)
	rule, path, subject = entry.get("rule_id"), _path(entry.get("path")), entry.get("subject")
	_require(rule in RULE_SUBJECTS, f"Unsupported exception rule: {rule}")
	_validate_subject(subject)
	kind, callee = RULE_SUBJECTS[rule]
	_require(
		subject["kind"] == kind and (callee is None or subject["name"] == callee),
		f"Exception subject does not match rule: {identifier}",
	)
	_require(entry.get("disposition") in DISPOSITIONS, f"Unreviewed disposition: {identifier}")
	_require(
		entry["disposition"] == ("accepted_legacy_debt" if kind == "parameter" else "reviewed_intentional"),
		f"Disposition is outside the approved category: {identifier}",
	)
	for field in ("reason", "owner", "tracking"):
		_require(_substantive(entry.get(field)), f"Missing review {field}: {identifier}")
	evidence = entry.get("evidence")
	_require(
		isinstance(evidence, list) and evidence and all(_substantive(ref) for ref in evidence),
		f"Missing review evidence: {identifier}",
	)
	try:
		reviewed = date.fromisoformat(entry["reviewed_at"])
		expires = date.fromisoformat(entry["expires_on"])
	except (KeyError, TypeError, ValueError) as exc:
		raise GateError(f"Invalid review dates: {identifier}") from exc
	_require(
		reviewed <= today <= expires and reviewed < expires,
		f"Review is future-dated or expired: {identifier}",
	)
	current_hash = entry.get("context_sha256")
	_require(
		isinstance(current_hash, str) and HEX_64.fullmatch(current_hash),
		f"Missing exact source fingerprint: {identifier}",
	)
	_require(
		source_context(repo, path, subject) == current_hash, f"Reviewed local context changed: {identifier}"
	)
	baseline = entry.get("baseline")
	_require(
		isinstance(baseline, dict) and baseline.get("status") in {"inherited", "introduced"},
		f"Missing baseline attribution: {identifier}",
	)
	prior_subject, prior_hash = baseline.get("subject"), baseline.get("context_sha256")
	if baseline["status"] == "inherited":
		_require(
			prior_subject is not None and prior_hash is not None,
			f"Inherited finding lacks original-base evidence: {identifier}",
		)
		_require(
			prior_subject.get("kind") == subject["kind"] and prior_subject.get("name") == subject["name"],
			f"Inherited subject is inconsistent: {identifier}",
		)
		if kind == "parameter":
			_require(
				prior_subject == subject,
				f"Inherited parameter must belong to the same original function: {identifier}",
			)
	else:
		_require(
			entry["disposition"] == "reviewed_intentional",
			f"Introduced finding cannot be accepted as legacy debt: {identifier}",
		)
	if prior_subject is not None or prior_hash is not None:
		_require(
			isinstance(prior_hash, str) and HEX_64.fullmatch(prior_hash),
			f"Missing baseline fingerprint: {identifier}",
		)
		_require(
			source_context(repo, path, prior_subject, ref=EXPECTED_POLICY["baseline_commit"]) == prior_hash,
			f"Original-base context evidence changed: {identifier}",
		)
	return finding_identity(rule, path, subject)


def _evaluate(report, registry, metadata, repo, today):
	_require(
		isinstance(report, dict) and isinstance(registry, dict) and isinstance(metadata, dict),
		"Missing report, register, or run metadata",
	)
	_require(
		type(registry.get("schema_version")) is int and registry["schema_version"] == 1,
		"Unsupported registry schema",
	)
	_require(
		registry.get("policy") == EXPECTED_POLICY,
		"Registry policy does not match the approved baseline/rules/engine",
	)
	for key, expected in EXPECTED_POLICY.items():
		_require(metadata.get(key) == expected, f"Runtime policy mismatch: {key}")
	_require(metadata.get("frappe_rules_clean") is True, "Rule checkout was not verified clean")
	_require(report.get("version") == EXPECTED_POLICY["engine_version"], "Report engine version mismatch")
	_require(
		type(metadata.get("scan_exit_code")) is int and metadata["scan_exit_code"] in (0, 1),
		"Scanner/tool execution failed",
	)
	_require(
		isinstance(report.get("errors"), list) and not report["errors"], "Scanner reported parser/tool errors"
	)
	_require(not report.get("skipped_rules"), "Scanner skipped rules")
	results = report.get("results")
	_require(isinstance(results, list), "Scan results are missing or malformed")
	_require(
		metadata["scan_exit_code"] == (1 if results else 0),
		"Scanner exit contradicts the pinned --error mode",
	)
	head = metadata.get("head_commit")
	_require(isinstance(head, str) and HEX_40.fullmatch(head), "Missing full candidate commit SHA")
	_require(
		_git(repo, "rev-parse", "--verify", "HEAD^{commit}").decode().strip() == head,
		"Report candidate differs from the checked-out source",
	)
	_require(
		_git(repo, "rev-parse", "--verify", f"{EXPECTED_POLICY['baseline_commit']}^{{commit}}")
		.decode()
		.strip()
		== EXPECTED_POLICY["baseline_commit"],
		"Audited base is unavailable",
	)
	_require(
		_git(repo, "merge-base", EXPECTED_POLICY["baseline_commit"], head).decode().strip()
		== EXPECTED_POLICY["baseline_commit"],
		"Audited base is not the candidate's actual merge base",
	)
	production_hash = production_context_sha256(repo)
	_require(
		registry.get("production_context_sha256") == production_hash,
		"Production/caller context changed since review",
	)
	entries = registry.get("findings")
	_require(isinstance(entries, list), "Registry findings are missing")
	by_identity = {}
	ids = set()
	for entry in entries:
		identity = _validate_entry(repo, entry, today)
		_require(
			entry["id"] not in ids and identity not in by_identity,
			"Duplicate registry ID or subject identity",
		)
		ids.add(entry["id"])
		by_identity[identity] = entry
	consumed, accepted, errors, rows = set(), Counter(), [], []
	for finding in results:
		try:
			described = describe_finding(repo, finding)
			identity = finding_identity(described["rule_id"], described["path"], described["subject"])
			_require(identity in by_identity, f"Unreviewed finding: {identity}")
			_require(identity not in consumed, f"Added/duplicate finding occurrence: {identity}")
			entry = by_identity[identity]
			_require(
				described["context_sha256"] == entry["context_sha256"],
				f"Finding context differs from review: {entry['id']}",
			)
			consumed.add(identity)
			accepted[entry["disposition"]] += 1
			rows.append({**described, "exception_id": entry["id"], "disposition": entry["disposition"]})
		except GateError as exc:
			errors.append(str(exc))
	unused = [entry["id"] for identity, entry in by_identity.items() if identity not in consumed]
	if unused:
		errors.append("Registry entries were not observed in this report: " + ", ".join(unused))
	return {
		"status": "fail" if errors else "pass",
		"decision": "rejected" if errors else ("accepted_with_reviewed_findings" if results else "clean"),
		"errors": errors,
		"accepted_legacy_debt": accepted["accepted_legacy_debt"],
		"reviewed_intentional": accepted["reviewed_intentional"],
		"reviewed_findings": sum(accepted.values()),
		"unreviewed_findings": len(results) - sum(accepted.values()),
		"production_context_sha256": production_hash,
		"accepted": rows,
	}


def evaluate(report, registry, metadata, repo, *, today=None):
	"""Return a non-mutating decision; any incomplete evidence fails closed."""
	results = report.get("results", []) if isinstance(report, dict) else []
	results = results if isinstance(results, list) else []
	summary = {
		"schema_version": 1,
		"status": "fail",
		"decision": "rejected",
		"raw_findings": len(results),
		"raw_rule_counts": dict(
			Counter(str(item.get("check_id")) for item in results if isinstance(item, dict))
		),
		"reviewed_findings": 0,
		"accepted_legacy_debt": 0,
		"reviewed_intentional": 0,
		"unreviewed_findings": len(results),
		"baseline_commit": EXPECTED_POLICY["baseline_commit"],
		"head_commit": metadata.get("head_commit") if isinstance(metadata, dict) else None,
		"review_timezone": REVIEW_TIMEZONE,
	}
	try:
		summary.update(_evaluate(report, registry, metadata, Path(repo), today or review_date()))
	except (GateError, OSError, UnicodeError, TypeError, KeyError, AttributeError) as exc:
		summary["errors"] = [f"{type(exc).__name__}: {exc}"]
	return summary


def main():
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--report", required=True, type=Path)
	parser.add_argument("--registry", required=True, type=Path)
	parser.add_argument("--metadata", required=True, type=Path)
	parser.add_argument("--repo-root", required=True, type=Path)
	parser.add_argument("--summary", required=True, type=Path)
	args = parser.parse_args()
	try:
		report, registry, metadata = (
			json.loads(path.read_text()) for path in (args.report, args.registry, args.metadata)
		)
		summary = evaluate(report, registry, metadata, args.repo_root)
	except (OSError, UnicodeError, json.JSONDecodeError) as exc:
		summary = {
			"schema_version": 1,
			"status": "fail",
			"decision": "rejected",
			"raw_findings": None,
			"errors": [f"Artifact read failed: {exc}"],
		}
	args.summary.parent.mkdir(parents=True, exist_ok=True)
	args.summary.write_text(json.dumps(summary, indent=2) + "\n")
	print(f"Semgrep review gate: {summary['status']} ({summary['decision']})")
	print(
		f"Raw findings: {summary.get('raw_findings')}; reviewed: {summary.get('reviewed_findings', 0)}; unreviewed: {summary.get('unreviewed_findings', 'unknown')}"
	)
	for error in summary.get("errors", []):
		print(f"ERROR: {error}")
	print(f"Summary: {args.summary}")
	return 0 if summary["status"] == "pass" else 1


if __name__ == "__main__":
	raise SystemExit(main())
