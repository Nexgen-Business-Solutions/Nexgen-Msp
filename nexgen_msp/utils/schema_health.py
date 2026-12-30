"""Compare the physical database with this checkout's required schema.

Package versions alone cannot detect an omitted migration within the same app version.
Inspection runs after migration, for the administrator's release check, or after an
unexpected API error. It is not a database scan on every portal request.
"""

from functools import lru_cache
import hashlib
import json
from pathlib import Path

import frappe

APP_ROOT = Path(__file__).resolve().parents[1]
NON_COLUMN_FIELDS = frozenset({
    "Section Break", "Column Break", "Tab Break", "HTML", "Button", "Table",
    "Table MultiSelect", "Fold", "Heading", "Attachment Gallery", "Image", "Vue Component",
})
# Added by a versioned patch; it has not yet been exported in custom_field.json.
CODE_MANAGED_FIELDS = {"Customer": {"msp_billing_contact"}}


def _column(field):
    return bool(field.get("fieldname")) and not field.get("is_virtual") and (
        field.get("fieldtype") not in NON_COLUMN_FIELDS
    )


@lru_cache(maxsize=1)
def required_schema():
    """Read versioned DocTypes and Custom Fields, never cached database metadata."""
    tables, singles = {}, {}
    for path in sorted((APP_ROOT / "nexgen_msp" / "doctype").glob("*/*.json")):
        doc = json.loads(path.read_text())
        if doc.get("doctype") != "DocType" or doc.get("is_virtual"):
            continue
        fields = {row["fieldname"] for row in doc.get("fields", []) if _column(row)}
        if doc.get("issingle"):
            singles[doc["name"]] = sorted(fields)
        else:
            tables[doc["name"]] = fields | {"name"}
    fixture = APP_ROOT / "fixtures" / "custom_field.json"
    for row in json.loads(fixture.read_text()):
        if _column(row):
            tables.setdefault(row["dt"], {"name"}).add(row["fieldname"])
    for doctype, fields in CODE_MANAGED_FIELDS.items():
        tables.setdefault(doctype, {"name"}).update(fields)
    return {
        "tables": {name: sorted(fields) for name, fields in sorted(tables.items())},
        "single_fields": dict(sorted(singles.items())),
    }


def schema_fingerprint():
    encoded = json.dumps(required_schema(), sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def check_schema():
    """Missing physical columns and unsynchronized Single DocType fields.

    Inspection errors propagate: an unavailable database must never be reported ready.
    Single values may be unset, so inspect their field definitions instead of their values.
    """
    missing_tables, missing_columns, missing_single_fields = [], {}, {}
    manifest = required_schema()
    for doctype, expected in manifest["tables"].items():
        frappe.client_cache.delete_value(f"table_columns::tab{doctype}")
        try:
            actual = set(frappe.db.get_table_columns(doctype) or [])
        except frappe.db.TableMissingError:
            actual = set()
        if not actual:
            missing_tables.append(doctype)
        elif absent := sorted(set(expected) - actual):
            missing_columns[doctype] = absent
    for doctype, expected in manifest["single_fields"].items():
        actual = set(frappe.get_all("DocField", filters={"parent": doctype}, pluck="fieldname"))
        if absent := sorted(set(expected) - actual):
            missing_single_fields[doctype] = absent
    return {
        "ready": not (missing_tables or missing_columns or missing_single_fields),
        "fingerprint": schema_fingerprint(),
        "missing_tables": missing_tables,
        "missing_columns": missing_columns,
        "missing_single_fields": missing_single_fields,
    }


def _recorded():
    return {
        row.app_name: row.app_version
        for row in frappe.get_all("Installed Application", fields=["app_name", "app_version"])
    }


def apps_behind():
    """The apps whose recorded version is not the one on disk."""
    behind = []

    for app, recorded in _recorded().items():
        try:
            on_disk = frappe.get_attr(f"{app}.__version__")
        except Exception:
            continue

        if recorded and on_disk and recorded != on_disk:
            behind.append(f"{app} {recorded} → {on_disk}")

    return behind


def warning():
    """Administrator diagnostic. Never return its database details to a customer."""
    behind = apps_behind()
    state = check_schema()
    if not behind and state["ready"]:
        return None
    reasons = []
    if behind:
        reasons.append("app versions differ: " + ", ".join(behind))
    if not state["ready"]:
        reasons.append("required database schema is missing: " + json.dumps(state, sort_keys=True))
    return (
        "; ".join(reasons)
        + f". Run `bench --site {frappe.local.site} migrate` and verify release readiness."
    )


def assert_ready():
    """Migration must leave all versioned tables and fields available before release."""
    state = check_schema()
    if not state["ready"]:
        frappe.log_error(title="MSP migration incomplete", message=json.dumps(state, sort_keys=True))
        raise frappe.ValidationError("MSP migration is incomplete. Check the server error log before release.")
    return state
