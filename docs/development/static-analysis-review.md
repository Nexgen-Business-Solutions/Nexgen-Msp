# Static analysis and transaction follow-up

**2026-12-31 policy update:** the original scan history below remains unchanged.
The [reviewed baseline register](static-analysis-reviewed-baseline.md) now
documents the approved, individually scoped treatment of the 834 findings in the
later differential scan. A reviewed gate pass retains those raw findings and
does not mean they were all fixed. The audited original base remains pinned.

This record preserves the failed **full-repository** scan and the findings it led
us to investigate. A later passing pull-request comparison would establish only
that the pinned rules report no additional findings relative to that PR's merge
base. It would not clear the inherited findings, certify security, or accept the
44 business journeys in the development plan.

## Observed full scan

The [Linters run 52830059226](https://github.com/Nexgen-Business-Solutions/Nexgen-Msp/actions/runs/52830059226)
tested published candidate `8c97f3004820e69e2ca2f67aa1cf8a426b8c9cca`.
Its local equivalent was `b2d7e3fe100deffa6cec291d08987521cf5edf04`, with identical
tree `edbed812e182db5eaf7e652d316f02c6d61a9d3e`. The audited PR base was
`3dd2e89af419184168f556bb2673b8253c1602ac` on `new-features`.

- All 12 pre-commit hooks passed. The separate dependency vulnerability check
  also passed.
- Public rule download, content verification and the pinned engine preparation
  passed. The network-disabled scanner executed successfully and failed the
  check because it reported **1,014 findings**.
- The completed scan reported 74 executed rules, 760 scanned targets and
  approximately 100% parsed lines. One file over 1 MB and 149 files matching
  existing ignore patterns were skipped. These are tool findings, not 1,014
  separately confirmed defects.

The [historical location register](evidence/semgrep-full-scan-2026-12-30.json)
retains all 1,014 locations, rules, enclosing functions and static comparisons
with the audited base. It contains no closure decisions. The original job log
remains the source for the scanner's outcome.

## Attribution and its limits

| Rule category | Findings | Same reported construct at base | Changed counterpart | No counterpart |
| --- | ---: | ---: | ---: | ---: |
| Missing API argument type | 760 | 750 | 0 | 10 |
| Manual database commit | 122 | 118 | 0 | 4 |
| SQL text interpolation | 86 | 64 | 20 | 2 |
| Explicit session user change | 19 | 19 | 0 | 0 |
| Guest-whitelisted endpoint | 7 | 7 | 0 | 0 |
| Implicit string concatenation | 6 | 5 | 1 | 0 |
| Functional-style expression | 4 | 3 | 0 | 1 |
| Untranslated user-facing exception | 2 | 2 | 0 | 0 |
| File-access audit | 2 | 2 | 0 | 0 |
| Template-rendering audit | 2 | 2 | 0 | 0 |
| Single-document value access | 1 | 1 | 0 | 0 |
| Database access at module import | 1 | 1 | 0 | 0 |
| DocType controller override | 1 | 1 | 0 | 0 |
| Repeated identity-condition branch | 1 | 1 | 0 | 0 |
| **Total** | **1,014** | **976** | **21** | **17** |

This table compares Python AST constructs in the same file and function. For API
arguments it compares the named argument and its declaration. It is **not** an
executed baseline scan or an exact Semgrep differential count. An unchanged
`commit()` or SQL call may still run in a changed transaction or authorization
context; inheritance does not establish safety. Corresponding base constructs
were consumed once so a second newly added call was not mistaken for an inherited
one.

## Corrections derived from the review

### API input contracts

Ten introduced parameters in the internal v1 endpoints now have evaluated
runtime annotations. They cover partial-closure disposition/owner, selected
customer context, invoice PDF name, reviewed email To/CC/subject/message, and the
exact billing segment identifier. Optional defaults and existing service-level
authorization and business validation are preserved.

The To and CC contracts continue to accept the existing serialized JSON or
delimited strings, lists, tuples and omitted values. Nested objects are rejected
before service dispatch. The eight added regression tests produced 43 failing
subtests against the unannotated candidate and passed against the corrected
definitions using the unchanged official Frappe validator and Pydantic 2.13.4
with controlled framework/service boundaries. Their committed native equivalents
still require the real-site CI result.

The other 750 missing-argument findings existed at the base. They remain declared
technical debt. A broad annotation migration needs its own wire-compatibility
inventory; adding `Any` or postponed strings simply to suppress these findings
would not provide the intended request validation. Frappe's validator explicitly
skips string/forward-reference annotations.

Primary source: [Frappe typing validation at the tested revision](https://github.com/frappe/frappe/blob/2ac00f511a35d08bfe5ae8987736686d166d72f4/frappe/utils/typing_validations.py).

### Concrete query and visibility defects

Device counters reused search conditions involving the holder table without
joining that table. Searching by a holder could therefore fail even while the
device list itself worked. The counter now uses the same holder join. Three
isolated regressions execute the production query against SQL tables and cover
holder matches and unassigned devices; native equivalents are also committed.

Related request histories also differed from the request list's visibility
rules. Device detail/add-service context could expose another requester's draft
metadata, and internal person histories could expose request references excluded
from that staff member's request queue. These readers now apply the existing
internal request predicates or the authorized customer's own-draft predicate,
according to their caller. Portal refusal/dispute visibility is preserved. Six
production-query regressions failed before the correction and passed afterward.
Real ORM and authenticated role acceptance remain separate gates.

### Bounded correctness and presentation changes

Service-scope SQL escaping now occurs on the current site's connection when the
condition is built, instead of at module import. Accounting defaults use the
Single DocType value API. Equivalent explicit string construction removes the
six concatenation warnings; four generator substitutions preserve ordering and
truthiness. Two user-facing exceptions are translatable, and the repeated
`state is None` branch is simplified after checking its preceding branches.
No rule was deleted or broadly suppressed for these changes.

## Manual transaction boundaries

The 122 displayed commit findings were reconciled with actual calls: 118 were
inherited and four additional occurrences were introduced. Across their 35 files,
the candidate contained 125 source calls versus 120 at the base; one additional
new call was not displayed in the text report. A source-call count and a scanner
finding count are therefore distinct.

The five introduced source boundaries were reviewed individually:

| Boundary | Reason retained |
| --- | --- |
| Existing-invoice replay in `create_invoice` | Release the acquired run lock and return the already-created invoice; no new ledger work is written on that path. |
| Already-submitted replay in `submit_invoice` | Release run/invoice locks without repeating accounting. |
| Notification audit after invoice posting | Keep the posted invoice durable even if its separate notification fails. |
| Start of comment delivery claim | End the older caller snapshot before obtaining a current row lock; production callers already committed their preceding operation. |
| Already-delivered comment replay | Release its lock without sending again. |

No introduced commit splitting native invoice/credit ledger construction was
found in this review. Native posting, ledger consistency and two-connection
concurrency still require runtime acceptance.

The review did reproduce three inherited notification hazards against both base
and candidate functions with transaction-boundary doubles: runtime creation of a
missing template committed the caller's pending work; a swallowed post-insert
queue exception could leave queue writes staged despite a reported failure; and
an empty queue result could be treated as success. These are concrete defects,
separate from the five intentional boundaries above.

The correction keeps runtime template initialization inside its caller's
transaction. Queue attempts have their own savepoint and callback boundary: a
confirmed uncommitted failure rolls back that attempt; an intervening commit or
uncertain rollback returns an explicit, falsey `UncertainDelivery` receipt.
Empty queue results fail. Queue grouping retains a traceable receipt, and
immediate sends run after commit. Comment sweeps preserve unresolved Unknown
state and neither resend those recipients nor count them as confirmed sends.

Invoice and invitation interfaces distinguish Queued, Failed and Unknown.
Account creation remains successful independently of invitation delivery. The
invoice composer retains its attempt identity across close/reopen after an
uncertain response and directs the user to review before resending. Eight new
native queue/savepoint tests and four invitation tests are committed; their
real-site execution remains a CI gate. Isolated regressions and independent
source/UI review support these bounded corrections, not native acceptance.

## Additional request boundary review

The request visibility review was extended to execution-plan reads, requested
record snapshots and locked execution writes. These apply the existing parent
request rule before returning or changing child work. Duplicate-holder,
existing-service and add-service conflict errors continue to block duplicate
work while withholding references to hidden requests.

Raw Frappe request-family document and query hooks now honor the explicit
permission user, plus both stored and candidate parent/state. The document hook checks both stored and submitted record fields. A separate
child-ownership guard checks the current stored parent for direct child saves
and for existing row names carried inside a parent save. It covers Request
Line, Subject, Action Group and Work Order Checklist Item, including payloads
that falsely mark an existing child as new. Six isolated regressions pass; the
four new native methods still need the real Frappe run. These restrictions preserve staff reach across customer companies and
leave the framework Administrator boundary explicit. Native generic API tests
remain required, including Frappe's separate explicit-share fallback.

The [frontend dependency review](frontend-dependency-review.md) records a separate
public-advisory comparison. The Python dependency check alone does not cover
JavaScript dependencies.

## Offline PR gate

The original `semgrep ci` used pull-request differential analysis. The isolated
`scan` invocation initially inspected the complete checkout and exposed the
inherited debt recorded here. The updated workflow restores the original PR
comparison while preserving that evidence:

1. Check out the actual PR head with full history and no persisted credentials.
2. Pass the event's actual base/head SHAs as explicit environment values.
3. Use the pinned public engine and rule files with networking disabled, a
   read-only container filesystem, no capabilities, and read-only host source
   and rule mounts. No host credentials or Docker socket enter the scan.
4. Copy source and Git metadata into disposable container storage. Validate the
   full SHAs, actual HEAD, available base commit and clean source, then log the
   calculated merge base. The head cannot be its own baseline.
5. Run both rule sets with `--baseline-commit`, `--error`, `--strict`, metrics off
   and version checks disabled. Preserve the scanner's exit status.

The disposable Git copy is required because Semgrep temporarily checks out the
baseline. The host checkout stays read-only. No private source, findings or
repository metadata are submitted to a Semgrep account or hosted analysis API.
Public engine/rule downloads happen before the isolated scan and carry no
repository content.

The engine is version 1.190.0 at digest
`sha256:7addb2e70ff1a67e571b3b5ace219c6148b3cb0ba533008a6e1cf5d6ef164402`.
Frappe rules are pinned at `81a6e3d47a328249e8ddf04c586e493dd5553002`; the public
Python correctness pack is verified against SHA-256
`e2bc7707be622c085685d174ef425567b50da8093b47d310316608de88ccdae1`.
No new ignore pattern, rule deletion or severity downgrade was introduced.

## Native follow-up is still distinct

At candidate `8c97f3`, both native runs passed fresh installation, schema checks,
two migrations, canonical builds, release identity and the explicit synthetic
accounting setup. Both stopped at the same quiet-hours fixture assertion after
227 tests. The fixture interpreted Frappe's naive site-local clock as the
runner's operating-system clock. It now attaches the site timezone before
converting to the rule timezone, preserving the original deferral assertions.
The production quiet-hours conversion was already correct.

The next native run retains the complete remaining failure set instead of
stopping at the first assertion. It must establish the correction's runtime
result. The earlier 227-test run is not evidence that the full accounting,
notification, permission or concurrency suites passed. Use the [PR checks](https://github.com/Nexgen-Business-Solutions/Nexgen-Msp/pull/54/checks)
and the [acceptance ledger](msp-ai-acceptance.json) when making release decisions.

## Detailed security-rule dispositions

The [117-segment security review](security-scan-review.md) retains per-call
provenance, the eight bounded corrective findings and individual dispositions
for SQL, guest, session-user, file, template and User-override rules. It does not
clear the other 897 full-scan matches or establish native database acceptance.
