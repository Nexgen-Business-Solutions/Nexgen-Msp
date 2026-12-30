"""Sending an invoice that already exists, by hand.

Issue #23. A posted invoice sometimes has to reach somebody again: the accounting contact
changed, the first mail was lost, a customer asks for last quarter's document. That is an
email and nothing else — the invoice, its amounts, its dates and the ledger behind it are
read, never touched, and no billing run is started to produce a document that already
exists.

The manual composer starts with the designated billing contact and the published invoice
wording. Authorized staff may explicitly enter per-send To/CC addresses and review the
subject and message. These edits affect this delivery only. Automatic posting notices
retain their separate accountant-only policy.

Who may do it is the commercial authority of this application, the same one that draws the
invoices: an administrator or an authorized MSP System Admin, including staff who also hold customer roles. A
technician is staff and still may not send invoices. The screen hides the action, and every
call checks again, because a hidden button is not a permission.
"""

import hashlib
import html
import json
import re

import frappe
from frappe.utils import now_datetime

from nexgen_msp.api.internal.services.billing_service import BillingService
from nexgen_msp.utils import access, invoice_pdf, notifications
from nexgen_msp.utils.errors import NotFoundError, ValidationError

AUDIT_TAG = "invoice-email"

QUEUE_STATES = {
    "Not Sent": "Queued",
    "Sending": "Queued",
    "Partially Sent": "Partially Sent",
    "Sent": "Sent",
    "Error": "Failed",
    "Expired": "Failed",
}


class InvoiceEmailService:
    @staticmethod
    def _guard():
        """The authority that draws invoices is the one that may send them again."""
        access.require("manage_contracts")

    @staticmethod
    def _invoice(name, for_update=False):
        """The posted invoice this caller is allowed to read, or nothing at all.

        An invoice of a customer this account may not reach answers exactly as one that
        does not exist: the existence of another company's document is not information
        this endpoint gives away.
        """
        InvoiceEmailService._guard()

        if not name:
            raise ValidationError("name is required.", "VALIDATION_ERROR")

        doc = frappe.db.get_value(
            "Sales Invoice",
            name,
            [
                "name",
                "customer",
                "customer_name",
                "docstatus",
                "status",
                "posting_date",
                "currency",
                "grand_total",
                "is_return",
            ],
            as_dict=True, for_update=for_update,
        )

        if not doc or not access.may_reach(doc.customer):
            raise NotFoundError(f"Sales Invoice {name} not found.", "NOT_FOUND")

        if doc.docstatus != 1:
            raise ValidationError(
                f"{name} is {'cancelled' if doc.docstatus == 2 else 'a draft'}. Only a "
                "posted invoice can be sent.",
                "INVALID_TRANSITION",
            )

        return doc

    @staticmethod
    def preview_pdf(name=None):
        doc = InvoiceEmailService._invoice(name)
        return invoice_pdf.respond(doc.name, elevated=True)

    @staticmethod
    def _print_format():
        """The format this application already prints its invoices with.

        Nothing new is invented here: the mail carries the same document the portal and
        the billing run hand over, and if that format has gone the site's own default for
        a Sales Invoice is used instead.
        """
        if frappe.db.exists("Print Format", {"name": invoice_pdf.PRINT_FORMAT, "disabled": 0}):
            return invoice_pdf.PRINT_FORMAT

        return (
            frappe.db.get_value(
                "Property Setter",
                {"doc_type": "Sales Invoice", "property": "default_print_format"},
                "value",
            )
            or None
        )

    @staticmethod
    def recipients(name=None):
        """The invoice, suggested contact, editable wording and previous delivery attempts."""
        doc = InvoiceEmailService._invoice(name)
        offered = BillingService.recipients_of(doc.customer)

        subject, body = notifications.render("MSP Invoice Issued", InvoiceEmailService._context(doc))
        message = frappe.utils.strip_html(body).strip()
        return {
            "subject": subject,
            "message": message,
            "invoice": doc.name,
            "customer": doc.customer,
            "customer_name": doc.customer_name,
            "posting_date": doc.posting_date,
            "period": frappe.utils.formatdate(doc.posting_date, "MMMM yyyy"),
            "currency": doc.currency,
            "grand_total": doc.grand_total,
            "is_return": bool(doc.is_return),
            "status": doc.status,
            "billing_contact": offered["billing_contact"],
            "portal_users": offered["portal_users"],
            "pdf": {
                "filename": f"Invoice-{doc.name}.pdf",
                "print_format": InvoiceEmailService._print_format(),
            },
            "attempts": InvoiceEmailService.history(doc.name)["attempts"],
        }

    @staticmethod
    def _summary(invoice):
        """What this very document says, line by line, for the body of the mail."""
        doc = frappe.get_doc("Sales Invoice", invoice)
        # the currency decides how many decimals the figure has: a 23.48 that reads 23 in the
        # mail is not the amount the document says
        money = lambda amount: frappe.utils.fmt_money(amount, currency=doc.currency)
        rows = [(item.item_name or item.item_code, money(item.amount)) for item in doc.items]
        total = doc.grand_total if doc.grand_total is not None else doc.net_total
        rows.append(("Total", money(total)))

        return notifications.summary_table(rows)

    @staticmethod
    def _once(chosen):
        """The addresses as chosen, each of them once: nobody is sent two copies."""
        wanted = []
        seen = set()

        for entry in chosen or []:
            address = str(entry or "").strip()

            if not address or address.lower() in seen:
                continue

            seen.add(address.lower())
            wanted.append(address)

        return wanted

    @staticmethod
    def _context(doc):
        return {
            "full_name": "there", "customer": doc.customer_name or doc.customer,
            "invoice": doc.name,
            "period": frappe.utils.formatdate(doc.posting_date, "MMMM yyyy"),
            "summary": InvoiceEmailService._summary(doc.name),
            "link": notifications.portal_url("/records"),
        }

    @staticmethod
    def _addresses(value, label):
        if isinstance(value, str):
            try:
                value = frappe.parse_json(value)
            except (ValueError, TypeError):
                value = re.split(r"[,;\n]+", value)
        if not isinstance(value or [], (list, tuple)):
            raise ValidationError(f"{label} must be a list of email addresses.", "VALIDATION_ERROR")
        result = InvoiceEmailService._once(value)
        if len(result) > 50:
            raise ValidationError(f"{label} can contain at most 50 addresses.", "VALIDATION_ERROR")
        for address in result:
            if (len(address) > 254 or not re.fullmatch(r"[^\s@<>,;]+@[^\s@<>,;]+", address)
                    or not frappe.utils.validate_email_address(address, throw=False)):
                raise ValidationError(f"{address} is not a valid email address.", "VALIDATION_ERROR")
        return result

    @staticmethod
    def send(name=None, recipients=None, request_id=None, to=None, cc=None, subject=None, message=None):
        """Queue an existing invoice to exactly the reviewed channels, once per request.

        No recipient policy is applied to a manual decision: it could silently add an
        address the operator never reviewed. The automatic notification has its own policy.
        """
        doc = InvoiceEmailService._invoice(name)
        explicit = to is not None or cc is not None or subject is not None or message is not None
        if explicit:
            wanted = InvoiceEmailService._addresses(to, "To")
            copies = InvoiceEmailService._addresses(cc, "CC")
            subject = str(subject or "").strip()
            message = str(message or "").strip()
            if not subject or len(subject) > 200 or "\r" in subject or "\n" in subject:
                raise ValidationError("Review a subject of 1–200 characters on one line.", "VALIDATION_ERROR")
            if not message or len(message) > 20000:
                raise ValidationError("Review a message of 1–20000 characters.", "VALIDATION_ERROR")
            body = '<div style="white-space:pre-wrap">' + html.escape(message) + '</div>'
        else:
            # Compatibility for older clients: their saved-address selection still has
            # its allowlist. The current composer uses the explicit reviewed channels.
            chosen = InvoiceEmailService._addresses(recipients, "Recipients")
            wanted, copies = BillingService._chosen_recipients(doc.customer, chosen, allow_cc=True)
            subject, body = notifications.render("MSP Invoice Issued", InvoiceEmailService._context(doc))
            message = None
        to_keys = {address.lower() for address in wanted}
        copies = [address for address in copies if address.lower() not in to_keys]
        if not wanted:
            raise ValidationError(f"Choose who {doc.name} goes to. At least one To address is required.", "VALIDATION_ERROR")
        if not request_id or not re.fullmatch(r"[A-Za-z0-9._:/-]{1,160}", str(request_id)):
            raise ValidationError("A valid request_id is required for this send.", "VALIDATION_ERROR")
        fingerprint = hashlib.sha256(json.dumps(
            {"to": wanted, "cc": copies, "subject": subject, "message": message or body},
            sort_keys=True,
        ).encode()).hexdigest()

        frappe.db.sql("select name from `tabSales Invoice` where name = %(invoice)s for update",
                      {"invoice": doc.name})
        # Recheck status and access with a current locking read, including cancellation.
        doc = InvoiceEmailService._invoice(name, for_update=True)
        already = InvoiceEmailService._attempt_of(doc.name, request_id)
        if already:
            if already.get("fingerprint") and already["fingerprint"] != fingerprint:
                raise ValidationError("This send request was already used with different content. Reopen the composer.", "VALIDATION_ERROR")
            return {**already, "repeated": True}

        attempt = {"invoice": doc.name, "attempt": None, "request_id": request_id,
                   "fingerprint": fingerprint, "state": "Queued", "to": wanted, "cc": copies,
                   "subject": subject, "message": message, "by": frappe.session.user,
                   "on": now_datetime(), "error": None}
        frappe.db.savepoint("invoice_email_queue")
        try:
            pdf = invoice_pdf.render(doc.name, elevated=True)
            queued = notifications.hand_to_queue(
                recipients=wanted, subject=subject, html=body, text=message,
                reference_doctype="Sales Invoice", reference_name=doc.name, cc=copies,
                attachments=[{"fname": f"Invoice-{doc.name}.pdf", "fcontent": pdf}],
            )
            if not queued:
                raise RuntimeError("The email queue did not accept this message.")
            attempt["attempt"] = getattr(queued, "name", None)
        except Exception:
            # A partially inserted queue entry must not survive a reported failure.
            frappe.db.rollback(save_point="invoice_email_queue")
            frappe.log_error(title="Manual invoice email failed", message=frappe.get_traceback())
            attempt["state"] = "Failed"
            attempt["error"] = "The invoice email could not be queued. The invoice is unchanged; review and retry this send."
        InvoiceEmailService._record(doc.name, attempt)
        frappe.db.commit()
        return attempt

    @staticmethod
    def _record(invoice, attempt):
        """A structured audit keeps channels and failures even before an Email Queue exists."""
        frappe.get_doc({
            "doctype": "Comment", "comment_type": "Comment",
            "reference_doctype": "Sales Invoice", "reference_name": invoice,
            "content": f"[{AUDIT_TAG}] " + html.escape(frappe.as_json(attempt)),
        }).insert(ignore_permissions=True)

    @staticmethod
    def _attempt_of(invoice, request_id):
        if not request_id:
            return None
        return next((attempt for attempt in InvoiceEmailService.history(invoice, for_update=True)["attempts"]
                     if attempt.get("request_id") == request_id), None)

    @staticmethod
    def history(name=None, for_update=False):
        """Keep original history, and read delivery status without confusing partial with sent."""
        doc = InvoiceEmailService._invoice(name, for_update=for_update)
        attempts, known, legacy = [], set(), {}
        # Sending acquires the invoice lock after its first read. Its retry audit must
        # use a current read too, rather than an older repeatable-read snapshot.
        comments = frappe.db.sql(
            "select content, creation, owner from `tabComment` "
            "where reference_doctype = 'Sales Invoice' and reference_name = %(invoice)s "
            "and content like %(tag)s order by creation desc for update",
            {"invoice": doc.name, "tag": f"%[{AUDIT_TAG}]%"}, as_dict=True,
        ) if for_update else frappe.get_all("Comment", filters={
            "reference_doctype": "Sales Invoice", "reference_name": doc.name,
            "content": ["like", f"%[{AUDIT_TAG}]%"],
        }, fields=["content", "creation", "owner"], order_by="creation desc")
        for said in comments:
            content = html.unescape(said.content)
            payload = content.split(f"[{AUDIT_TAG}] ", 1)[-1]
            try:
                attempt = frappe.parse_json(payload)
            except (ValueError, TypeError):
                mark = content.split("attempt ")[-1].split(" ")[0]
                legacy[mark] = said
                continue
            if not isinstance(attempt, dict):
                continue
            if attempt.get("attempt"):
                known.add(attempt["attempt"])
                queued = frappe.db.get_value("Email Queue", attempt["attempt"], ["status", "error"], as_dict=True, for_update=for_update)
                if queued:
                    attempt["state"] = QUEUE_STATES.get(queued.status, queued.status)
                    attempt["error"] = queued.error or None
            attempts.append(attempt)
        for row in frappe.get_all("Email Queue", filters={
            "reference_doctype": "Sales Invoice", "reference_name": doc.name,
        }, fields=["name", "status", "error", "creation", "owner"], order_by="creation desc"):
            if row.name in known:
                continue
            said = legacy.get(row.name)
            attempts.append({
                "invoice": doc.name, "attempt": row.name,
                "request_id": said.content.split("request ")[-1].strip() if said else None,
                "state": QUEUE_STATES.get(row.status, row.status),
                "to": frappe.get_all("Email Queue Recipient", filters={"parent": row.name},
                                     pluck="recipient", order_by="idx asc"),
                "cc": [], "by": said.owner if said else row.owner,
                "on": row.creation, "error": row.error or None,
            })
        return {"invoice": doc.name, "attempts": sorted(attempts, key=lambda a: str(a.get("on") or ""), reverse=True)}
