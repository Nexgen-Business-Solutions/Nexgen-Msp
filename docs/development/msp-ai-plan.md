# MSP AI development and acceptance ledger

Owner instruction: implement the application audit and UX development plan on `msp-ai`. The branch starts from audited `new-features` commit `3dd2e89af419184168f556bb2673b8253c1602ac`. No production deployment or merge is part of this branch operation.

## Acceptance states

- **Implemented**: the code change exists on this branch. It is not a statement about production.
- **Locally verified**: named unit or component regressions executed successfully, with their framework boundaries stated.
- **Staging verified**: the exact candidate SHA passed the applicable real Frappe/ERPNext, role, mail-sink and browser cases.
- **Accepted**: an independent review and business acceptance confirm the result. A closed issue or a Done board card does not establish this state.

## Rules preserved

- MSP System Admin and MSP Technician retain staff scope even when they also hold a customer role.
- Customer access requires the intersection of customer Contact membership and explicit Customer User Permission; revoked or absent membership denies access.
- Existing independently authorized ERP Desk roles remain valid.
- Automatic invoice mail follows the accountant policy. A separate manual composer permits explicitly reviewed To/CC recipients.
- The previously declined create-person action within issue #18 and the deferred posting-date feature in issue #20 are not reintroduced. Existing decision-maker management remains in scope.
- Financial posting, real browser accessibility, multi-role permissions and migration acceptance require the real test environment.

## Delivery packages

| Package | Scope | Acceptance gate |
| --- | --- | --- |
| D0 | Release baseline, test environment and observability | G0: reproducible candidate and safe acceptance environment. |
| D1 | Consistent access, account lifecycle and customer boundaries | G1: role and tenant boundary matrix passes on the candidate. |
| D2 | Billing correctness and truthful accounting outcomes | G2: agreed financial scenarios reconcile end to end in ERPNext staging. |
| D3 | Complete request journeys and lifecycle explanations | G3: requester → approver → technician → requester circuit completes with reliable recovery. |
| D4 | Customer and asset workspace completion | G4: normal customer and asset maintenance passes by role. |
| D5 | Communication audiences, invoice composer and delivery recovery | G5: recipients, content, accounting independence and recovery verified end to end. |
| D6 | Shared interaction, accessibility and responsive behavior | G6: shared interaction contract passes on actual rendered UI. |
| D7 | Independent acceptance, backlog reconciliation and controlled release | G7: accepted candidate with transparent remaining limitations and rollback readiness. |

## Finding register

The register retains findings, risks, policy questions and operational observations as distinct audit entries. It does not label every entry a confirmed defect.

| ID | Priority | Finding | Branch disposition |
| --- | --- | --- | --- |
| B01 | P1 | Invoice posting commits, then its notification crashes on a changed grouping key | Implemented; automated/candidate evidence below; business acceptance pending |
| B02 | P1 | Separate billing passes round the same month independently and can overcharge | Implemented; automated/candidate evidence below; business acceptance pending |
| BL-01 | P1 | The merged refactor had no recorded independent PR review and was merged before failing checks finished | Independent reviews completed and actionable findings corrected; formal PR approval remains a release gate |
| BL-02 | P1 | Latest available CI failed during app installation; automated tests never ran | Supported isolated CI installs ERPNext before MSP and supplies fixtures; final full CI acceptance pending |
| REL-01 | P1 | Active development and deployment branches are outside the retrieved branch rules and push-test trigger | CI triggers/checks implemented; proposed branch-protection payload prepared; GitHub administration setting remains unapplied |
| SEC-01 | P1 | Legacy state-changing API methods still accept GET, outside Frappe CSRF enforcement | Implemented; automated/candidate evidence below; business acceptance pending |
| SEC-02 | P1 | Customer Site and Department bypass the application’s generic-document scope guard | Implemented; automated/candidate evidence below; business acceptance pending |
| SEC-03 | P1 | Every migration can remove legitimate ERPNext Desk access from mixed-role users | Implemented; automated/candidate evidence below; business acceptance pending |
| SEC-04 | P1 | Reconciliation silently restores revoked customer permissions | Implemented; automated/candidate evidence below; business acceptance pending |
| B03 | P2 | Discounting a split-rate row changes the first row, and revalidation changes the scope again | Implemented; automated/candidate evidence below; business acceptance pending |
| B04 | P2 | Remaining credit entitlement is rounded more coarsely than the original charge | Implemented; automated/candidate evidence below; business acceptance pending |
| B06 | P2 | A future resume marks a currently suspended service as Active immediately | Implemented; automated/candidate evidence below; business acceptance pending |
| B07 | P2 | Post-run notification can bypass the designated-accountant rule by selecting only another portal user | Implemented; automated/candidate evidence below; business acceptance pending |
| B08 | P2 | Manual invoice email is marked complete but lacks requested editable To/CC and message review | Implemented; automated/candidate evidence below; business acceptance pending |
| B09 | P2 | Credit construction drops original income accounts and fixed-tax amounts | Implemented; automated/candidate evidence below; business acceptance pending |
| B12 | P2 | Service-action exclusion explanations no longer satisfy the closed bulk-request issue | Implemented; automated/candidate evidence below; business acceptance pending |
| BL-03 | P2 | Customer Manager profile editing and Technician customer read-only view have no accessible screen | Implemented; automated/candidate evidence below; business acceptance pending |
| BL-04 | P2 | Creating a customer invalidates a different cache from the visible customer register | Implemented; automated/candidate evidence below; business acceptance pending |
| BL-05 | P2 | Closed issue metadata does not reliably demonstrate accepted delivery | Issue and journey evidence ledger implemented; no historical Done item is automatically accepted |
| REL-02 | P2 | The running portal cannot be tied to a verified repository commit from the available evidence | Build/schema/artifact identity implemented and verified in CI; running production revision remains unidentified until authorized deployment inspection |
| SEC-05 | P2 | Account editing still rejects mixed staff/customer roles that runtime access explicitly supports | Implemented; automated/candidate evidence below; business acceptance pending |
| SEC-06 | P2 | Generated local test password, MFA secrets and browser states are tracked in Git | Implemented; automated/candidate evidence below; business acceptance pending |
| SEC-07 | P2 | Company-only mention picker explicitly includes unlinked global technicians | Implemented; automated/candidate evidence below; business acceptance pending |
| SEC-08 | P2 | Unchanged package version hides schema drift and returns raw database errors | Implemented; automated/candidate evidence below; business acceptance pending |
| SEC-09 | P2 | Multi-customer decision rights are reduced to the first customer on the account screen | Implemented; automated/candidate evidence below; business acceptance pending |
| UI-01 | P2 | Escape closes both the open picker and its editing modal, discarding unsaved input | Implemented; automated/candidate evidence below; business acceptance pending |
| UI-02 | P2 | Shared modal opens without an accessible name or focus management | Implemented; automated/candidate evidence below; business acceptance pending |
| UI-03 | P2 | Custom Select does not provide keyboard option navigation or expose expanded popup state | Implemented; automated/candidate evidence below; business acceptance pending |
| UI-04 | P2 | Closed translation issue #37 has unprotected business names and identifiers remaining | Implemented; automated/candidate evidence below; business acceptance pending |
| UI-05 | P2 | Six-column limit silently removes Submitted On and Age from the default request listing | Implemented; automated/candidate evidence below; business acceptance pending |
| UI-06 | P2 | Service-specific Request change action opens a blank request and drops the selected service | Implemented; automated/candidate evidence below; business acceptance pending |
| B11 | P3 | One current request device picker still uses an ambiguous dash for a missing serial number | Implemented; automated/candidate evidence below; business acceptance pending |
| BL-06 | P3 | Eight-phase roadmap is described but only two phase epics are attached in the repository hierarchy | All 44 issues mapped to the eight roadmap phases; missing native phase epics/project updates remain unapplied |
| B05 | P2 | Posting replaces existing invoice payment terms and installment schedules | Implemented; automated/candidate evidence below; business acceptance pending |
| B10 | P1 | Concurrent create-invoice requests lack a lock on the shared billing run | Implemented; automated/candidate evidence below; business acceptance pending |
| RISK-SEC-01 | P2 | Global session-MFA hook may interfere with non-MSP ERP document API integrations | Implemented; automated/candidate evidence below; business acceptance pending |
| RISK-SEC-02 | P2 | Excel imports resolve a private File URL without an explicit File read-permission check | Implemented; automated/candidate evidence below; business acceptance pending |
| OPS-01 | P2 | A rejected request contains accepted work and a note that a service action could not be completed | Partial-closure evidence, ownership and record-specific authorization implemented; original live service failure remains unreproduced |
| UI-07 | P2 | Leaving an unsaved request silently loses the work | Implemented; automated/candidate evidence below; business acceptance pending |
| UI-08 | P2 | Back to users/devices discards the originating list filters and search | Implemented; automated/candidate evidence below; business acceptance pending |
| UI-09 | P2 | Free-of-charge customer shows contradictory billing readiness, rate blockers and contract messaging | Implemented; automated/candidate evidence below; business acceptance pending |
| UI-10 | P2 | Filters and Refresh lose their text labels at narrow breakpoints without an alternative accessible name | Implemented; automated/candidate evidence below; business acceptance pending |
| UI-11 | P2 | Activity date-range inputs have no individual accessible labels | Implemented; automated/candidate evidence below; business acceptance pending |
| UI-12 | P3 | Shared list status changes lack announcement markup | Implemented; automated/candidate evidence below; business acceptance pending |

## Release procedure

1. Run all CI checks against the exact candidate commit. The Server job installs ERPNext before MSP on the supported version-16 framework branch, disables outgoing mail and the scheduler on its disposable site, migrates twice, builds and checks release identity.
2. Prepare a sanitized staging site with `allow_tests` and `mute_emails` enabled. Existing `nexgen_msp.utils.e2e_fixture` routines build synthetic companies, departments, accounts and services. Run them only on an isolated test site; keep generated state outside the repository.
3. Record a database backup and rollback procedure; test upgrade from the deployed baseline with representative sanitized data. A fresh install and repeated migrate do not prove production upgrade behavior.
4. Run the role and billing acceptance matrix, including separate database connections for concurrent invoice posting, ERPNext ledger/tax/payment terms, real notification queues and customer isolation.
5. Run desktop, narrow-screen, keyboard and screen-reader browser acceptance. Component DOM checks alone do not establish these results.
6. Require independent review before merging. Configure the actual delivery branches to require the exact check-run names `Frontend`, `Isolated regressions`, `Server`, `Frappe Linter` and `Vulnerable Dependency Check` from GitHub Actions, and at least one approval. These names were verified against the repository check-runs API. This repository change does not itself grant or configure GitHub administration permissions.
7. Build on the clean release commit and run `bench --site SITE execute nexgen_msp.utils.release_info.assert_release_ready`. Administrators can inspect `/api/method/nexgen_msp.api.release.get_release_info`. The diagnostic reports backend SHA, frontend SHA/build date, required schema fingerprint, and verification of the served HTML and every recorded browser artifact. A matching SHA label with missing or changed files fails the gate.
8. Mark an audit entry accepted only after its evidence has been attached. Preserve separate delivered, tested and business-accepted states when reconciling the MSP project board.

## Verification record

These are historical results tied to the candidate or local correction state named below. Current exact-head checks are on [draft PR #54](https://github.com/Nexgen-Business-Solutions/Nexgen-Msp/pull/54/checks); an earlier pass is not a pass for a later commit.

GitHub run [52815641528](https://github.com/Nexgen-Business-Solutions/Nexgen-Msp/actions/runs/52815641528), candidate `1da591c62585dbc36fd9b52b2bdedbd082a0e55a`, passed the complete **86-file / 890-test frontend suite**, repository-wide frontend ESLint, TypeScript compilation and a production build. Its isolated regression job passed **105 backend regressions**, **12 Desk-access tests**, and the tracked-authentication-artifact check. The source was reviewed by separate agents across billing/closure and access/UX/release concerns; review found additional financial, concurrency, MFA, company-context and pending-save defects, which were corrected and regressed before integration.

The same candidate passed fresh-install schema readiness, two migration passes, a matching backend/frontend revision and verification of all served browser artifacts. The strict clean-source gate also passed after the canonical npm-lock correction. These completed installation/build steps are separate from the native integration test result.

The native run completed **2,830 tests in 2,971.652 seconds**, with **103 failures, 366 errors and 1 skipped test** on Frappe 16.69.1 and ERPNext 16.64.2. This is a failed integration result, not acceptance. Review traced 290 errors to missing test-site company/cost-center configuration, and found additional real child-Document, session-storage, date-boundary and concurrent-delivery defects. Their corrections are recorded below and must pass again on the next exact candidate.

The separate [Linters run 52815879517](https://github.com/Nexgen-Business-Solutions/Nexgen-Msp/actions/runs/52815879517) passed the dependency vulnerability check but failed the repository-wide Frappe pre-commit check. Separate mechanical normalization and reviewed corrections subsequently passed all 12 local hooks. The [pre-commit review](precommit-remediation.md) records scope and behavior-preservation evidence. Frontend ESLint success does not establish that the separate Frappe Linter check passed.

### Native-run follow-up

- Read suspension child Documents through their supported `get` interface. Count active services using the shared site-date resolver; do not mix it with the database server's calendar date.
- Preserve current Frappe's flat session-cache shape and persisted session identifier when refreshing customer expiry. Seed fresh-install login destinations after role fixtures, using the existing non-overwriting migration routine.
- Begin comment-delivery locking outside an older read snapshot. Keep the row lock and sent marker so the second worker observes the completed delivery.
- Configure only the muted disposable `test_site` with ERPNext's synthetic USD company, verified accounts/cost centers, and ordinary three-decimal quantity/two-decimal currency settings. Finer fractional scenarios use scoped precision fixtures; insufficient precision still fails explicitly. Production precision is not changed.
- Use reserved `example.test` recipients because current Frappe intentionally removes `.invalid` addresses before queue creation. Sending stays muted. Keep the recipient, duplicate prevention, reminder and notification-content assertions.
- Make raw request fixtures name quantity one and the intended replacement service; assert refusal while an earlier scheduled action is pending. Keep exact original invoice quantities, rates and accounts in credit assertions, and distinguish the current native ERP date contract from explicit legacy-contract coverage.
- Normalize test comparisons of allowed HTTP-method containers while still requiring exactly POST for every listed mutation.

After the integrated compatibility fixes, **112 isolated backend regressions** pass locally; native ORM, accounting, queue and concurrency behavior still needs the next GitHub run. The workflow retains failing native logs and preserves their exit status.

A local `semgrep ci` attempt was rejected by automatic approval review because it might disclose repository-derived metadata or findings. The replacement gate keeps the same Frappe and Python correctness rule sets and runs the pinned engine with network access disabled, read-only source/rule mounts and local configuration. Public rules are fetched and verified before the isolated scan. This is not recorded as a Semgrep pass until the candidate's Frappe Linter check succeeds.

The final candidate must pass the complete `Frontend`, `Isolated regressions`, `Server`, `Frappe Linter`, and `Vulnerable Dependency Check` checks. Native ERPNext accounting and whole-browser journeys have separate acceptance boundaries. All 44 journey records remain unaccepted until exact-role, exact-candidate evidence is attached. No production deployment, live financial transaction, account change, merge, issue closure, or project-board update was performed as part of this source implementation.


### Corrective candidate and subsequent source review

Candidate `8c97f3004820e69e2ca2f67aa1cf8a426b8c9cca` again passed the
86-file / 890-test frontend suite, frontend lint, TypeScript and production build,
and 112 isolated backend plus 12 Desk regressions in
[run 52830051967](https://github.com/Nexgen-Business-Solutions/Nexgen-Msp/actions/runs/52830051967).
Fresh install, migration replay and release identity also passed. The native suite
stopped after 227 tests with one quiet-hours fixture failure. The fixture has now
been corrected to interpret Frappe's naive clock in the site's timezone before
conversion, retaining the original assertions. The next native run collects the
complete suite rather than stopping at its first failure.

The offline full static scan executed successfully but failed its finding gate:
1,014 matches. The full inventory is retained, concrete new defects were reviewed
and corrected, and the original pull-request differential scope was restored
using the exact event base/head inside the isolated scanner. Differential success
will not mean the inherited full-scan debt has disappeared.

Follow-up corrections cover notification savepoints and Unknown receipts,
invitation feedback, related/execution/raw request visibility and hidden conflict
references. Frappe's independent DocShare fallback is handled by a
[read-only legacy inventory and release gate](msp-share-preflight.md), with new
incompatible grants refused. Existing permission data remains unchanged.

The [frontend dependency review](frontend-dependency-review.md) records public
advisory evidence, supported upgrades, removed unused packages and two remaining
moderate development-tool matches. The separate JavaScript comparison has no
network calls; normal public package downloads remain necessary. An earlier
Python-only vulnerability check does not establish frontend clearance.

The integrated follow-up passes **185 isolated backend regressions** locally.
This includes separate stored-child ownership checks for direct child saves and
parent-save row grafts; native Frappe validation is still required.

These later source changes require their own exact-candidate CI and native
results. All 44 whole-journey acceptance records remain unaccepted.

## Acceptance and roadmap references

The [static-analysis follow-up](static-analysis-review.md) preserves the completed
1,014-finding full scan, its baseline attribution and the concrete API, query,
visibility and transaction problems investigated afterward. A passing PR
differential scan does not clear this inherited debt. The same record describes
the 227-test native follow-up and the corrected quiet-hours fixture; neither that
short run nor the previous failed full run establishes native acceptance.

The [acceptance ledger](msp-ai-acceptance.json) preserves 44 distinct audit entries, 44 whole-journey acceptance cases, and all 44 previously audited issues. The [roadmap map](msp-ai-roadmap.md) connects those issues to all eight existing product phases and D0–D7 delivery packages. Both distinguish source changes from candidate execution and business acceptance.


## Delivered behavior

| Area | Branch changes | Relevant verification |
| --- | --- | --- |
| Billing | Cumulative month/credit allocation; stable discount segment identity; invoice creation locking; preserved payment schedules; original return-item/account/tax provenance; independent delivery outcome; reviewed manual email composer | 37 isolated billing regressions; 11 native ERPNext scenarios committed; real accounting gate required |
| Access | POST-only mutations; complete shipped MSP document scope guards; explicit multi-company rights; durable revocation; preserved legitimate Desk roles; mixed staff/customer roles; company-only mentions; private File checks; scoped MFA including generic calls and aliases | Security and Desk regression suites; real HTTP, role and token/custom-integration matrix required |
| Requests and service state | Date-current statuses across readers; serialized transitions/open assignments; service-context seeding; explicit exclusions/missing serials; dirty navigation; saved company ownership; immutable partial closure with follow-up ownership | Dated-state and request component/backend regressions; real concurrent fulfillment and original operational-failure reproduction required |
| Customer/UI | Role-aware company profile screens; consistent cache invalidation; in-flight input protection; exemption messaging; topmost modal/picker handling; focus/keyboard controls; protected business text; submission dates; list-return context and announcements | Component suite; desktop/narrow-screen, screen-reader and auto-translation acceptance required |
| Delivery | Supported ERPNext/Frappe CI, fresh-install fixtures, migration replay, sanitized errors with support references, source/schema/browser artifact identity, generated-auth-state rejection | Isolated release regressions and CI evidence; upgrade/rollback and actual branch-protection administration required |

## Reviewable remaining administration

[Proposed branch protection](msp-ai-branch-protection.json) records the exact GitHub Actions checks and one independent approval. It is not applied by committing the JSON. The [independent review record](msp-ai-review.md) preserves reproduced problems and corrections. The [release checklist](msp-ai-release-checklist.md) describes the concrete remaining migration, role, financial, browser and owner-acceptance gates. The six missing native roadmap phase epics and GitHub Project updates remain separate from the complete source-controlled phase map.

## 31 December 2026: remaining native failures and scanner preparation

Published candidate `4e9d16b1f7d8477ff0a29b646189113d494ee53c` completed
[the full native run](https://github.com/Nexgen-Business-Solutions/Nexgen-Msp/actions/runs/52842713094/job/163580155308)
with **2,879 tests, 6 failures, 37 errors and one skip** in 2,707.390 seconds.
Frontend, isolated regressions and the dependency check passed. The separate
[Frappe Linter](https://github.com/Nexgen-Business-Solutions/Nexgen-Msp/actions/runs/52842713167/job/163588475425)
passed all 12 pre-commit hooks, then failed before scanning because copying the
source also attempted to read restrictive ignored Ruff cache files.

The next correction batch maps every reported native failure/error to its cause:

| Group | Previous result | Correction |
| --- | --- | --- |
| Repeated service Item rows | 10 errors | Enable the documented selling configuration only in the guarded, muted disposable test site. |
| Context Action visibility fixtures | 9 errors | Explicitly use the empty action accepted by the production Context Action creation path. |
| Private versus visible request resolution | 4 errors | Require private-state NOT_FOUND/404 and retain the exact business-state rejection for visible records. |
| Related-request conflict disclosure | 2 errors | Use the visibility-aware label in the early portal check; assert its precise application error and keep each disclosure assertion inside its subtest. |
| Invoice PDF rendering | 4 errors | Install Frappe's pinned patched-Qt wkhtmltopdf build in CI and check the renderer actually called by the tests. |
| Fine-fraction customer credits | 3 errors | Apply scoped six-decimal native quantity fixtures while retaining explicit insufficient-precision refusal tests. |
| Catalogue company/currency | 2 errors, 1 failure | Use the configured synthetic company's currency and receivable account. |
| Print tax account | 1 error | Select or create a synthetic tax account belonging to the invoice company. |
| Discounted source invoice | 1 error | Discount the original through normal billing operations before posting; retain source-pricing mismatch refusal. |
| Credit period and provenance metadata | 1 error, 2 failures | Assert exact credited dates plus original billing-line and invoice-row references. |
| Lost invoice payment terms | 3 failures | Transfer the source order's terms with ERPNext's native method when creating an invoice; preserve later draft edits at submission. |

Payment totals are recalculated after conversion-rate assignment. The schedule
totals reader uses the native helper on current ERPNext 16 and a source-verified
equivalent on earlier supported 16 releases. Independent review caught both the
missing early-16 helper and the native company-currency property distinction;
regressions cover both. A new native test requires fixed-date 50/50 installments
to survive invoice creation. No accounting validation is bypassed.

The scanner now validates the mounted checkout's exact revisions and clean state
before making a local Git clone without hardlinks. This excludes ignored caches
while preserving the baseline history, both rule sets, strict parsing, finding
failures and the network-disabled container. Six preparation tests reproduce the
old failure and check revision identity, dirty-source rejection, source isolation
and scanner exit propagation. They do not substitute for a real Semgrep run.

Before publication, **197 isolated regressions**, **12 Desk-access tests**, and
**all 12 repository-wide pre-commit hooks** passed on the correction batch.
The isolated suites ran locally on Python 3.12; GitHub still must establish the
configured Python 3.14 and native Frappe/ERPNext results. An independent billing
review reran all 41 billing regressions and found no remaining blocking concern.

The full native suite and actual offline scan must run on the new published
candidate. PDF byte/status-text tests do not establish logo/layout fidelity.
All 44 whole-journey acceptance records remain unaccepted, and this correction
does not merge or deploy the branch.

The first recovery candidate, `723d45c1af1e2bbe90dc39f454022ddcfa3d41ae`,
passed GitHub's isolated and dependency checks and installed the PDF renderer.
The actual scanner clone exposed a separate ownership check for `/src/.git`.
The follow-up trusts only that exact read-only mounted Git directory alongside
`/src` in disposable container configuration. A real-Git regression reproduces
the mismatch and also proves that an unrelated foreign-owned repository remains
untrusted. **Seven scanner-preparation tests and all 198 isolated regressions**
pass locally after this follow-up, as do all 12 pre-commit hooks. CI now runs the
corrected native accounting and request-visibility modules before the complete
application suite so those failures surface sooner; the full suite remains
mandatory. The subsequent real scan and native results are still required.

## 31 December 2026: native recovery passed; reviewed scanner gate

Recovery candidate `8591129636b64ce64da1b99caa8fb4f98b5e238c` completed
[branch-push CI](https://github.com/Nexgen-Business-Solutions/Nexgen-Msp/actions/runs/52989975883)
successfully. The full native ERP suite ran **2,880 tests in 2,885.345 seconds**,
with zero failures/errors and one skip. The corrected accounting and related
request boundaries also passed their early native checks. Frontend validation
passed **911 tests in 88 files**. These results clear the earlier six failures
and 37 errors; browser/business acceptance remains separate.

The project owner approved an individually reviewed baseline for the scanner's
inherited input-contract debt and intentional constructions. The
[reviewed-baseline policy and evidence](static-analysis-reviewed-baseline.md)
preserve the original audited base, all raw findings, exact source/caller hashes,
review reasons, ownership and follow-up references. There are **750 accepted
legacy typing findings** across 235 endpoints and **84 individually reviewed
SQL/authentication/transaction findings**. They are not declared fixed. The
[family backlog](static-analysis-backlog.md) records the separate contract
migration and review obligations. Exceptions expire after 2027-03-31 in the
America/Toronto calendar date and fail sooner if the reviewed context changes.

The new gate rejects changed pins/base/head, missing/malformed reports, any
parser/tool error, unknown/new/duplicate findings, changed source/callers,
expired reviews and unused records. A real diagnostic run confirmed that the
TypeScript import-type parsing warning was removed, accepted the 834 exact
registered matches, and blocked a new correctness warning in the checker rather
than extending the baseline. The equivalent constructor sort-key correction
receives a fresh scan; no new warning exception is introduced.

Local verification passed **224 isolated tests**, **12 Desk tests**, all 12
pre-commit hooks, TypeScript checking and focused ESLint. The type-only parser
correction emits identical JavaScript. All 44 whole-journey acceptance records
remain unaccepted. This work does not merge or deploy the branch.
