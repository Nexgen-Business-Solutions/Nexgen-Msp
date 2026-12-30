"""Evidence identifying the code, browser bundle and required schema on a site."""

import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import subprocess
from urllib.parse import urlsplit, unquote

import frappe

from nexgen_msp import __version__
from nexgen_msp.utils.schema_health import check_schema

ROOT = Path(__file__).resolve().parents[2]
GENERATED = (":(exclude)nexgen_msp/public/frontend", ":(exclude)nexgen_msp/www/msp.html")
ASSET_PREFIX = "/assets/nexgen_msp/frontend/"


class _EntryAssets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.references = []
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        value = attrs.get("src") if tag == "script" else attrs.get("href") if tag == "link" else None
        if not value:
            return
        parsed = urlsplit(value)
        path = unquote(parsed.path)
        if not parsed.netloc and path.startswith(ASSET_PREFIX):
            name = path[len(ASSET_PREFIX):]
            self.references.append(name)
            if tag == "script":
                self.scripts.append(name)


def _frontend_artifacts(frontend):
    """A matching commit label cannot stand in for files the browser can load."""
    if not isinstance(frontend, dict) or frontend.get("manifest_version") != 1:
        return {"ready": False, "errors": ["Missing versioned artifact manifest."]}
    artifacts = frontend.get("artifacts")
    if not isinstance(artifacts, dict) or not artifacts:
        return {"ready": False, "errors": ["Empty artifact manifest."]}
    output = ROOT / "nexgen_msp" / "public" / "frontend"
    errors = []
    for name, digest in artifacts.items():
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or not path.parts or "\\" in name:
            errors.append("Invalid artifact path.")
            continue
        file = output / name
        if not file.resolve().is_relative_to(output.resolve()):
            errors.append(f"Artifact outside build directory: {name}")
            continue
        try:
            actual = hashlib.sha256(file.read_bytes()).hexdigest()
        except OSError:
            errors.append(f"Missing artifact: {name}")
            continue
        if actual != digest:
            errors.append(f"Artifact differs from the build: {name}")
    if "index.html" not in artifacts:
        errors.append("Built HTML is absent from the manifest.")
    try:
        html = (output / "index.html").read_bytes()
        served = (ROOT / "nexgen_msp" / "www" / "msp.html").read_bytes()
        if served != html:
            errors.append("Served HTML differs from the built entry.")
        entry = _EntryAssets()
        entry.feed(html.decode("utf-8"))
        if not entry.scripts:
            errors.append("Built HTML has no application script.")
        for name in entry.references:
            if name not in artifacts:
                errors.append(f"HTML refers to an unrecorded artifact: {name}")
    except (OSError, UnicodeError, ValueError):
        errors.append("Built or served HTML is unavailable.")
    return {"ready": not errors, "errors": errors, "checked_files": len(artifacts)}


def _git(*args):
    try:
        return subprocess.check_output(
            ["git", *args], cwd=ROOT, text=True, stderr=subprocess.DEVNULL, timeout=3
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def release_info():
    revision = _git("rev-parse", "HEAD")
    changes = _git("status", "--porcelain", "--untracked-files=normal", "--", ".", *GENERATED)
    manifest = ROOT / "nexgen_msp" / "public" / "frontend" / "release.json"
    try:
        frontend = json.loads(manifest.read_text())
        if not isinstance(frontend, dict):
            frontend = None
    except (OSError, ValueError):
        frontend = None
    schema = check_schema()
    matching = bool(revision and frontend and revision == frontend.get("git_sha"))
    clean = changes == "" and bool(frontend) and frontend.get("dirty") is False
    artifacts = _frontend_artifacts(frontend)
    return {
        "backend": {"git_sha": revision, "version": __version__, "dirty": changes != ""},
        "frontend": frontend,
        "schema": schema,
        "matching_build": matching,
        "artifacts": artifacts,
        "ready": matching and clean and schema["ready"] and artifacts["ready"],
    }


def assert_release_ready():
    """CLI release gate, after migration and a build from the named clean commit."""
    result = release_info()
    if not result["ready"]:
        frappe.log_error(title="MSP release not ready", message=json.dumps(result, sort_keys=True))
        raise frappe.ValidationError(
            "MSP release verification failed: check build identity, working tree and schema before deployment."
        )
    return result
