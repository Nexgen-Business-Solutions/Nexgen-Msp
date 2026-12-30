"""Who, at a customer, may decide — read and written from the account's own page."""

import frappe

from nexgen_msp.api.internal.services.contract_service import ContractService
from nexgen_msp.utils import access, approval, permissions
from nexgen_msp.utils.errors import NotFoundError, ValidationError

RIGHTS = approval.RIGHTS


def _accounts_of(customer):
    """Every account that answers for this customer, which is who could decide for it."""
    users = frappe.db.sql_list(
        """
        select distinct up.user
        from `tabUser Permission` up
        join `tabUser` u on u.name = up.user
        where up.allow = 'Customer' and up.for_value = %(customer)s and u.enabled = 1
        """,
        {"customer": customer},
    )

    rows = []

    for user in users:
        if not set(frappe.get_roles(user)).intersection(permissions.CUSTOMER_ROLES):
            continue
        if customer not in access.customer_memberships(user):
            continue

        card = frappe.db.get_value(
            "User", user, ["full_name", "enabled", "last_login"], as_dict=True
        )
        held = set(frappe.get_roles(user)).intersection(permissions.CUSTOMER_ROLES)

        rows.append(
            {
                "user": user,
                # the account name is the address: one fact, never two that can disagree
                "email": user,
                "full_name": card.full_name or user,
                "enabled": bool(card.enabled),
                "last_login": card.last_login,
                "role": permissions.ROLE_LABELS.get(next(iter(sorted(held)), None)),
            }
        )

    return sorted(rows, key=lambda row: (row["full_name"] or "").lower())


class AuthorityService:
    @staticmethod
    def get_authority(customer=None):
        """The accounts that decide at this customer, and everyone who could be named."""
        ContractService._guard_admin()

        if not customer or not frappe.db.exists("Customer", customer):
            raise NotFoundError(f"Customer {customer} not found.", "NOT_FOUND")

        name = frappe.db.get_value(approval.AUTHORITY, {"customer": customer}, "name")
        doc = frappe.get_doc(approval.AUTHORITY, name) if name else None

        return {
            "customer": customer,
            "enabled": bool(doc.enabled) if doc else True,
            "approvers": [
                {
                    "user": row.user,
                    "email": row.user,
                    "full_name": row.full_name,
                    "department": row.department,
                    # a line stands for an account, so its state is the account's own
                    "enabled": bool(frappe.db.get_value("User", row.user, "enabled")),
                    "role": permissions.ROLE_LABELS.get(
                        next(
                            iter(
                                sorted(
                                    set(frappe.get_roles(row.user)).intersection(
                                        permissions.CUSTOMER_ROLES
                                    )
                                )
                            ),
                            None,
                        )
                    ),
                    # the relationship has a life of its own: it can be put aside, or
                    # dated, without the account behind it changing at all
                    # whether the account still answers for this company: a line left over
                    # from a move grants nothing, but it must stay visible, because it is
                    # also what refuses every later save until somebody takes it off
                    "answers_here": customer in access.customer_memberships(row.user),
                    "status": row.status or "Active",
                    "effective_from": row.effective_from,
                    "effective_to": row.effective_to,
                    "deciding": approval.is_live(row),
                    **{right: bool(row.get(right)) for right in RIGHTS},
                }
                for row in (doc.approvers if doc else [])
            ],
            "candidates": _accounts_of(customer),
            # said on the page as well as by mail: a company nobody can raise for, or
            # nobody can agree for, is stuck
            "gaps": approval.gaps(customer),
        }

    @staticmethod
    def _authority_for(customer):
        name = frappe.db.get_value(approval.AUTHORITY, {"customer": customer}, "name")

        if name:
            return frappe.get_doc(approval.AUTHORITY, name)

        return frappe.get_doc({"doctype": approval.AUTHORITY, "customer": customer, "enabled": 1})

    @staticmethod
    def get_account_rights(user=None, customer=None):
        """Read a chosen relationship, listing every eligible company for the selector."""
        ContractService._guard_admin()

        if not user or not frappe.db.exists("User", user):
            raise NotFoundError(f"User {user} not found.", "NOT_FOUND")

        is_customer = bool(set(frappe.get_roles(user)).intersection(permissions.CUSTOMER_ROLES))
        customers = access.customer_memberships(user) if is_customer else []
        if customer and customer not in customers:
            raise ValidationError("This account does not represent that customer.", "PERMISSION_DENIED", 403)
        customer = customer or (customers[0] if len(customers) == 1 else None)

        doc = row = None

        if customer:
            name = frappe.db.get_value(approval.AUTHORITY, {"customer": customer}, "name")
            doc = frappe.get_doc(approval.AUTHORITY, name) if name else None
            row = next((line for line in doc.approvers if line.user == user), None) if doc else None

        return {
            "user": user,
            "customer": customer,
            "customers": customers,
            "is_customer_account": is_customer,
            "named": bool(row),
            "department": row.department if row else None,
            "status": (row.status or "Active") if row else None,
            "effective_from": row.effective_from if row else None,
            "effective_to": row.effective_to if row else None,
            # named is not the same as deciding: a line put aside still shows its rights
            "deciding": bool(doc.enabled and approval.is_live(row)) if row else False,
            "authority_enabled": bool(doc.enabled) if doc else True,
            **{right: bool(row.get(right)) if row else False for right in RIGHTS},
        }

    @staticmethod
    def set_account_rights(user=None, rights=None, customer=None):
        """Give or take rights for the explicitly selected customer relationship."""
        ContractService._guard_admin()

        if not user or not frappe.db.exists("User", user):
            raise NotFoundError(f"User {user} not found.", "NOT_FOUND")

        if not set(frappe.get_roles(user)).intersection(permissions.CUSTOMER_ROLES):
            raise ValidationError(
                f"{user} is not a customer account, so it has nothing to decide.",
                "VALIDATION_ERROR",
            )

        customers = access.customer_memberships(user)

        if not customers:
            raise ValidationError(
                f"{user} is not linked to a customer.", "VALIDATION_ERROR"
            )

        if not customer and len(customers) != 1:
            raise ValidationError("Choose the customer whose decision rights you want to change.", "VALIDATION_ERROR")
        customer = customer or customers[0]
        if customer not in customers:
            raise ValidationError("This account does not represent that customer.", "PERMISSION_DENIED", 403)
        rights = frappe.parse_json(rights) if isinstance(rights, str) else (rights or {})
        wanted = {right: 1 if rights.get(right) else 0 for right in RIGHTS}
        department = (rights.get("department") or "").strip() or None

        doc = AuthorityService._authority_for(customer)
        row = next((line for line in doc.approvers if line.user == user), None)

        # a line that grants nothing is a line that says nothing: it is removed rather than
        # left behind as an approver who cannot approve
        if not any(wanted.values()):
            if row:
                doc.remove(row)
                doc.save(ignore_permissions=True)
                frappe.db.commit()

            approval.warn_admins_of_gaps(customer)

            return AuthorityService.get_account_rights(user, customer=customer)

        if row:
            row.update(wanted)
            row.department = department
        else:
            doc.append("approvers", {"user": user, "department": department, **wanted})

        doc.save(ignore_permissions=True)
        frappe.db.commit()

        approval.warn_admins_of_gaps(customer)

        return AuthorityService.get_account_rights(user, customer=customer)

    @staticmethod
    def save_authority(customer=None, enabled=1, approvers=None):
        """Write the whole matrix of a customer at once."""
        ContractService._guard_admin()

        if not customer or not frappe.db.exists("Customer", customer):
            raise NotFoundError(f"Customer {customer} not found.", "NOT_FOUND")

        approvers = frappe.parse_json(approvers) if isinstance(approvers, str) else (approvers or [])

        doc = AuthorityService._authority_for(customer)
        doc.enabled = 1 if frappe.utils.cint(enabled) else 0
        doc.set("approvers", [])

        for row in approvers:
            account = (row.get("user") or "").strip()

            if not account:
                continue

            doc.append(
                "approvers",
                {
                    "user": account,
                    "department": (row.get("department") or "").strip() or None,
                    "status": "Inactive" if row.get("status") == "Inactive" else "Active",
                    "effective_from": row.get("effective_from") or None,
                    "effective_to": row.get("effective_to") or None,
                    **{right: 1 if row.get(right) else 0 for right in RIGHTS},
                },
            )

        doc.save(ignore_permissions=True)
        frappe.db.commit()

        return AuthorityService.get_authority(customer)
