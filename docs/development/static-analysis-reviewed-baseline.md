# Reviewed static-analysis baseline

The `msp-ai` branch keeps the original audited comparison base and both pinned
rule sets. Its reviewed gate may accept only the individual findings recorded
below, for the exact reviewed source and caller context. Raw findings are never
removed from the scanner report. Passing this gate means **accepted with reviewed
findings**, not zero findings, completion of the type-contract migration, a
security certification, or acceptance of the 44 business journeys.

## Scope and authorization

On 2026-12-31, the project owner approved separating reviewed inherited findings
from new or changed findings, keeping the full register visible, and tracking the
larger API contract migration separately. The source review and cross-checks in
this record were performed by the implementation/review agents. `MSP maintainer`
is the responsible maintenance role, not an assertion that a named human security
reviewer has signed off every record. No production deployment or PR merge is
authorized by this baseline.

The exceptions are valid through **2027-03-31**, evaluated using the
`America/Toronto` calendar date. This is a 90-day re-review deadline chosen for
this bounded acceptance, not a promise that all API migrations will finish then.
An earlier relevant source change invalidates acceptance immediately.

## Individually reviewed findings

| Rule category | Findings | Disposition | Remaining obligation |
| --- | ---: | --- | --- |
| Missing API argument annotations | 750 | Accepted inherited debt | Migrate 235 endpoints in 28 families with real wire-compatibility and malformed-input tests. |
| SQL interpolation | 73 | Reviewed intentional constructions | Preserve the recorded fragment producers, caller guards and bound values; re-review changes. |
| Guest-whitelisted methods | 7 | Reviewed intentional public endpoints | Preserve credential/token/account boundaries, rate limits and session scoping. |
| Explicit database commits | 4 | Reviewed intentional operation boundaries | Retain native ledger, rollback, replay and delivery-concurrency acceptance. |
| **Total** | **834** | **750 accepted debt; 84 reviewed intentional** | **None of these findings is represented as fixed.** |

All 750 unannotated parameter declarations existed at original base
`3dd2e89af419184168f556bb2673b8253c1602ac`. The comparison includes whole-function
and decorator context. Of the reported parameters, 694 are in functions whose
decorators changed, 41 are in AST-identical functions, three are in a function
with only a docstring change, and 12 are in five functions with executable wrapper
changes. Those five wrappers received a focused authorization/validation review.
Existing malformed-input and schema limitations remain explicit debt.

The 84 other findings comprise 67 inherited rule occurrences and **17 introduced
SQL-pattern occurrences**. The latter are recorded as introduced even when a
scoped f-string replaces an earlier static query or ORM operation. They are not
silently reclassified as old findings. Each has a separate rationale. Notable
attribution corrections include the device-context visibility query, dashboard
count replacements, and the comment-delivery terminal commits whose current
ordinals 3/4 correspond to original ordinals 1/2.

The known password-reset account-distinguishability behavior remains an explicit
existing product tradeoff. The review does not claim that accepting a public
endpoint removes that behavior. No blanket SQL, authentication or transaction
exception is created.

## Evidence and exact source identity

The raw diagnostic scan used published candidate
`8591129636b64ce64da1b99caa8fb4f98b5e238c`, with local equivalent
`17130cca0129cd208d06c7790f9301a903102aa9` and identical tree
`2e9a39f169149d06ebcf3e1b746b16bd76b06609`. Its original base remained
`3dd2e89af419184168f556bb2673b8253c1602ac`.

- [Raw JSON report](evidence/semgrep-differential-8591129.json) and
  [runtime metadata](evidence/semgrep-differential-8591129-metadata.json).
- [Exact 834-entry gate register](evidence/semgrep-reviewed-baseline-2026-12-31.json).
- [750-parameter base and current evidence](evidence/api-type-contract-review-2026-12-31.json).
- [84 SQL/auth/transaction dispositions and predecessors](evidence/non-typing-review-2026-12-31.json).
- [Tracked follow-up families and obligations](static-analysis-backlog.md).
- [Diagnostic workflow run](https://github.com/Nexgen-Business-Solutions/Nexgen-Msp/actions/runs/52996258822).

The artifact ZIP SHA256 is
`17ff96a899b40de78a4bac4ccdf4bc4d2906b8526edec8e45b32f002d35fa8b1`;
the raw JSON SHA256 is
`9d06d3dc23590ab76aa7b75b6c46dd9bf6e194e6a55a9d7793935009779cf685`.
Both identities were verified after download. Every one of the 834 real JSON
identities matched its reviewed record exactly once. Every current decorated
function hash and each recorded original predecessor hash matched the checker.

That raw report still **fails**: it retains a `PartialParsing` warning for two
inline TypeScript import-type array references in `frontend/src/lib/api/internal.ts`.
The candidate replaces those two references with equivalent top-level type
imports. TypeScript checking and focused ESLint passed after the change. The
TypeScript 5.9.3 compiler also emitted identical JavaScript before and after the
type-only correction. The warning is not waived or deleted from historical
evidence; a fresh scanner run
must establish that the parsing problem is gone.

The scanner reported 986 findings on its changed-file target set before
subtracting 152 baseline matches, leaving 834. This is distinct from the older
1,014-finding full-repository scan in [the historical review](static-analysis-review.md).
Neither count should be substituted for the other.

## What the gate enforces

`scripts/run_semgrep_offline.sh` scans a clean, exact candidate against the fixed
audited base. The container has no network, no host credentials and no writable
source mount. Its only writable host mount is a dedicated result directory.
The pinned engine, Frappe-rule commit and Python-rule content hash remain fixed.
The raw scanner retains `--strict`, `--error`, both rules and JSON error details.

`scripts/check_semgrep_baseline.py` then requires:

1. Actual scan metadata, report engine, rule checkout cleanliness, original base
   and checked-out candidate to agree with the fixed policy. Scanner errors,
   parser warnings, skipped rules, missing artifacts and inconsistent exit codes
   fail the gate.
2. Each finding to map through Python AST to exactly one rule, path, qualified
   function and parameter/endpoint/call occurrence. Line numbers alone cannot
   transfer an exception to another occurrence.
3. Each exception to have a substantive reason, evidence, responsible role,
   follow-up reference, current review dates and an exact decorated-function hash.
   Inherited parameter debt must belong to the same named parameter and function
   at the original audited base. Introduced type-contract gaps cannot be accepted
   as inherited debt.
4. A conservative global content hash to match all tracked `nexgen_msp/` and
   `frontend/src/` files and the fixed project/package manifests and lockfiles.
   This deliberately includes embedded application tests and assets. A changed
   caller, authorization helper, service, frontend caller or manifest invalidates
   acceptance even if the reported function itself is unchanged. Untracked,
   missing or symlinked production source is rejected.
5. Exactly one matching review per observed finding. New, duplicate, unknown,
   unmatched, expired or context-changed findings fail. Unused registry entries
   also fail, requiring removal of stale exceptions after a genuine fix.

The Semgrep job always attempts to upload the available raw report, runtime
provenance and gate summary, including failed runs. Missing or incomplete
artifacts still fail the job. The summary preserves raw rule counts and distinguishes
accepted debt, reviewed intentional findings and rejected findings. No Semgrep
ignore pattern, rule downgrade, placeholder annotation, broad file exclusion or
post-change baseline is introduced.

The global hash is intentionally conservative. Unrelated production edits can
therefore require review and a new register hash. Updating that hash is an
approval-bearing code change; it is not an automatic maintenance task and must
not be used to carry old dispositions into changed behavior without review.

## Updating a reviewed exception

Fix the underlying behavior or review the precise source and dependency change
first. Re-run the same pinned scanner against the original base. Remove resolved
entries; add or update only individually justified records and their evidence.
Review the aggregate source change before updating the global digest. Run the
adversarial gate tests and the normal required checks. Keep the unmodified raw
report and make any remaining accepted debt explicit in the PR.

The API typing backlog requires concrete evaluated types and native validation
tests for supported omitted/null/empty values, JSON-string and decoded forms,
numeric strings, nested shapes and side-effect boundaries. Mechanical `Any`,
unevaluated string annotations or suppression comments do not close that work.

## Local verification before publication

- All 12 repository pre-commit hooks passed with the complete new register,
  checker and tests tracked.
- The full isolated suite passed **224 tests**, including 25 adversarial
  reviewed-gate tests and eight real-Git offline scanner checkout tests.
- All **12 Desk-access regression tests** passed; the tracked-authentication-state
  check passed.
- TypeScript checking and focused ESLint passed for the parser-compatibility
  change, and compiler output was identical before and after it.
- Independent review reconciled all 834 raw findings and all recorded context
  hashes. Missing/malformed reports and the real parser-warning report were
  independently confirmed to fail the gate.

These local results do not replace the fresh network-disabled scanner job or
native ERP suite. See the PR's current check results for the exact published head.

## Completed native run and first reviewed-gate run

The branch-push [CI run 52989975883](https://github.com/Nexgen-Business-Solutions/Nexgen-Msp/actions/runs/52989975883)
tested recovery candidate `8591129636b64ce64da1b99caa8fb4f98b5e238c` and passed all
three jobs. Its real ERP suite ran **2,880 tests in 2,885.345 seconds**, with zero
failures/errors and one skip. The early accounting and request-visibility modules
also passed (12 and five tests respectively). The companion frontend result was
911 passing tests in 88 files. This is actual native evidence for the functional
corrections, distinct from the later scanner-policy commit and whole-journey
acceptance.

The first exact-candidate [reviewed-gate run 52998294379](https://github.com/Nexgen-Business-Solutions/Nexgen-Msp/actions/runs/52998294379)
scanned `21b1547949874992cabb62b459f7579cf6435688`. The raw report contained **no
parser errors**. It matched all 834 registered findings, then correctly failed
on one additional, unregistered Python correctness finding in the new checker.
The rule interpreted a sorting lambda inside `_SourceIndex.__init__` as a return
from the constructor. Replacing that key with the equivalent standard-library
`attrgetter("lineno", "col_offset")` removes the unnecessary lambda. No exception
was added for the new warning; the policy and production-context hash are
unchanged. A fresh scan must verify the final checker revision.
