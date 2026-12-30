"""Evidence identifying the code, browser bundle and required schema on a site."""

import json
from pathlib import Path
import subprocess

import frappe

from nexgen_msp import __version__
from nexgen_msp.utils.schema_health import check_schema

ROOT = Path(__file__).resolve().parents[2]
GENERATED = (":(exclude)nexgen_msp/public/frontend", ":(exclude)nexgen_msp/www/msp.html")


def _git(*args):
    try:
        return subprocess.check_output(
            ["git", *args], cwd=ROOT, text=True, stderr=subprocess.DEVNULL, timeout=3
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def release_info():
    revision = _git("rev-parse", "HEAD")
    changes = _git("status", "--porcelain", "--untracked-files=no", "--", ".", *GENERATED)
    manifest = ROOT / "nexgen_msp" / "public" / "frontend" / "release.json"
    try:
        frontend = json.loads(manifest.read_text())
    except (OSError, ValueError):
        frontend = None
    schema = check_schema()
    matching = bool(revision and frontend and revision == frontend.get("git_sha"))
    clean = changes == "" and bool(frontend) and frontend.get("dirty") is False
    return {
        "backend": {"git_sha": revision, "version": __version__, "dirty": changes != ""},
        "frontend": frontend,
        "schema": schema,
        "matching_build": matching,
        "ready": matching and clean and schema["ready"],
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
