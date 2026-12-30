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
6. Require independent review before merging. Configure the actual delivery branches to require the exact check-run names `Frontend`, `Isolated regressions` and `Server` from GitHub Actions, and at least one approval. These names were verified against the repository check-runs API. This repository change does not itself grant or configure GitHub administration permissions.
7. Build on the clean release commit and run `bench --site SITE execute nexgen_msp.utils.release_info.assert_release_ready`. Administrators can inspect `/api/method/nexgen_msp.api.release.get_release_info`. The diagnostic reports backend SHA, frontend SHA/build date, required schema fingerprint, and verification of the served HTML and every recorded browser artifact. A matching SHA label with missing or changed files fails the gate.
8. Mark an audit entry accepted only after its evidence has been attached. Preserve separate delivered, tested and business-accepted states when reconciling the MSP project board.

## Verification record

The integrated branch has **105 passing isolated backend regressions**. The full integrated frontend run passed **86 files / 886 tests**, repository-wide ESLint, TypeScript compilation and a production build before the final deep-link follow-up. That follow-up then passed 23 targeted cases, the full 13-case request-detail suite, TypeScript and scoped ESLint. The exact final candidate is checked again in GitHub CI. The source was reviewed by separate agents across billing/closure and access/UX/release concerns; review found additional financial, concurrency, MFA, company-context and pending-save defects, which were corrected and regressed before integration.

GitHub run [52812337287](https://github.com/Nexgen-Business-Solutions/Nexgen-Msp/actions/runs/52812337287) demonstrated complete fresh-install schema, two successful migration passes, a matching backend/frontend revision and intact served browser files. Its strict release gate correctly refused source drift caused by Bench rewriting the obsolete frontend Yarn lock. The branch now retains one canonical npm lock and reinstalls it during Bench's build. That older run's frontend assertion failures are corrected in subsequent commits; its result is not presented as a green candidate.

The final candidate must pass the complete `Frontend`, `Isolated regressions`, and `Server` checks. Native ERPNext accounting and whole-browser journeys have separate acceptance boundaries. All 44 journey records remain unaccepted until exact-role, exact-candidate evidence is attached. No production deployment, live financial transaction, account change, merge, issue closure, or project-board update was performed as part of this source implementation.

## Acceptance and roadmap references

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
