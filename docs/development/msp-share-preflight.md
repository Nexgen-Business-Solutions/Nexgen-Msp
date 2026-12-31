# MSP document share preflight

MSP uses application roles and explicit customer membership to grant access. Frappe's
`DocShare` permission fallback can grant a record even after document or query hooks deny
it. A share that is valid today can also survive a later role revocation or private request
state. No MSP feature in this checkout creates document shares.

## Scope

New grants to anyone except the framework `Administrator`, including grants to Everyone,
are rejected for these 14 records:

| Protected DocTypes |
| --- |
| MSP Approval Authority |
| MSP Billing Run |
| MSP Client User |
| MSP Contract |
| MSP Customer Profile |
| MSP Customer Site |
| MSP Department |
| MSP Managed Device |
| MSP Request |
| MSP Request Comment |
| MSP Requested Client User |
| MSP Requested Device |
| MSP Service Assignment |
| MSP Work Order |

The scope matches the existing raw MSP permission hooks. Customer-only accounts use the
scoped portal endpoints. Staff retain their role-based access and the request's existing
visibility rules. Unrelated ERP document sharing is unchanged. The built-in Administrator
remains Frappe's superuser; an MSP System Admin role is not that superuser exception.

## Existing permission data

The implementation does not delete, edit, or revoke existing shares. An incompatible
legacy share remains effective under Frappe until an authorized, reviewed remediation
removes it. Release activation must remain blocked while the inventory contains any such
rows.

Read the aggregate preflight in the target site's administrative environment:

```sh
bench --site <site> execute nexgen_msp.utils.share_policy.preflight
```

The result includes `ready`, `incompatible_count`, `by_doctype`, and an error code. It does
not expose account identities or private record names. The release diagnostic includes
this result, and both migration readiness and the final release gate reject a nonempty
inventory.

The framework Administrator can obtain the detailed, read-only evidence:

```sh
bench --site <site> execute nexgen_msp.utils.share_policy.inventory
```

Each row identifies the existing DocShare, its document, target account or Everyone flag,
permission flags, creator, and creation time. Review these rows and the intended roles and
customer memberships before approving a specific remediation plan. There is no automatic
cleanup command. Normal explicit revocation remains possible; the validation hook permits
Frappe's existing save-to-zero-then-delete sequence.

After the approved permission-data remediation, rerun the preflight, migration readiness,
and the clean-build release gate before activation. A failed readiness check is not a claim
that earlier migration steps were rolled back.

## Verification boundary

The native tests construct legacy shares only in disposable test fixtures. They demonstrate
both upstream fallback paths: a hidden request shared to staff and a raw MSP person record
shared to a customer. They then prove that the preflight blocks readiness without altering
those rows. Separate tests cover new-grant refusal, unrelated ERP shares, the Administrator
exception, and private inventory access. Framework-free tests exercise the same configured
hook and readiness functions; they do not substitute for the native Frappe gate.
