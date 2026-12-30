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
- Previously declined issue #18 and deferred issue #20 are not silently reintroduced.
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
| B01 | P1 | Invoice posting commits, then its notification crashes on a changed grouping key | In implementation; acceptance pending |
| B02 | P1 | Separate billing passes round the same month independently and can overcharge | In implementation; acceptance pending |
| BL-01 | P1 | The merged refactor had no recorded independent PR review and was merged before failing checks finished | In implementation; acceptance pending |
| BL-02 | P1 | Latest available CI failed during app installation; automated tests never ran | In implementation; acceptance pending |
| REL-01 | P1 | Active development and deployment branches are outside the retrieved branch rules and push-test trigger | In implementation; acceptance pending |
| SEC-01 | P1 | Legacy state-changing API methods still accept GET, outside Frappe CSRF enforcement | In implementation; acceptance pending |
| SEC-02 | P1 | Customer Site and Department bypass the application’s generic-document scope guard | In implementation; acceptance pending |
| SEC-03 | P1 | Every migration can remove legitimate ERPNext Desk access from mixed-role users | In implementation; acceptance pending |
| SEC-04 | P1 | Reconciliation silently restores revoked customer permissions | In implementation; acceptance pending |
| B03 | P2 | Discounting a split-rate row changes the first row, and revalidation changes the scope again | In implementation; acceptance pending |
| B04 | P2 | Remaining credit entitlement is rounded more coarsely than the original charge | In implementation; acceptance pending |
| B06 | P2 | A future resume marks a currently suspended service as Active immediately | In implementation; acceptance pending |
| B07 | P2 | Post-run notification can bypass the designated-accountant rule by selecting only another portal user | In implementation; acceptance pending |
| B08 | P2 | Manual invoice email is marked complete but lacks requested editable To/CC and message review | In implementation; acceptance pending |
| B09 | P2 | Credit construction drops original income accounts and fixed-tax amounts | In implementation; acceptance pending |
| B12 | P2 | Service-action exclusion explanations no longer satisfy the closed bulk-request issue | In implementation; acceptance pending |
| BL-03 | P2 | Customer Manager profile editing and Technician customer read-only view have no accessible screen | In implementation; acceptance pending |
| BL-04 | P2 | Creating a customer invalidates a different cache from the visible customer register | In implementation; acceptance pending |
| BL-05 | P2 | Closed issue metadata does not reliably demonstrate accepted delivery | In implementation; acceptance pending |
| REL-02 | P2 | The running portal cannot be tied to a verified repository commit from the available evidence | In implementation; acceptance pending |
| SEC-05 | P2 | Account editing still rejects mixed staff/customer roles that runtime access explicitly supports | In implementation; acceptance pending |
| SEC-06 | P2 | Generated local test password, MFA secrets and browser states are tracked in Git | In implementation; acceptance pending |
| SEC-07 | P2 | Company-only mention picker explicitly includes unlinked global technicians | In implementation; acceptance pending |
| SEC-08 | P2 | Unchanged package version hides schema drift and returns raw database errors | In implementation; acceptance pending |
| SEC-09 | P2 | Multi-customer decision rights are reduced to the first customer on the account screen | In implementation; acceptance pending |
| UI-01 | P2 | Escape closes both the open picker and its editing modal, discarding unsaved input | In implementation; acceptance pending |
| UI-02 | P2 | Shared modal opens without an accessible name or focus management | In implementation; acceptance pending |
| UI-03 | P2 | Custom Select does not provide keyboard option navigation or expose expanded popup state | In implementation; acceptance pending |
| UI-04 | P2 | Closed translation issue #37 has unprotected business names and identifiers remaining | In implementation; acceptance pending |
| UI-05 | P2 | Six-column limit silently removes Submitted On and Age from the default request listing | In implementation; acceptance pending |
| UI-06 | P2 | Service-specific Request change action opens a blank request and drops the selected service | In implementation; acceptance pending |
| B11 | P3 | One current request device picker still uses an ambiguous dash for a missing serial number | In implementation; acceptance pending |
| BL-06 | P3 | Eight-phase roadmap is described but only two phase epics are attached in the repository hierarchy | In implementation; acceptance pending |
| B05 | P2 | Posting replaces existing invoice payment terms and installment schedules | In implementation; acceptance pending |
| B10 | P1 | Concurrent create-invoice requests lack a lock on the shared billing run | In implementation; acceptance pending |
| RISK-SEC-01 | P2 | Global session-MFA hook may interfere with non-MSP ERP document API integrations | In implementation; acceptance pending |
| RISK-SEC-02 | P2 | Excel imports resolve a private File URL without an explicit File read-permission check | In implementation; acceptance pending |
| OPS-01 | P2 | A rejected request contains accepted work and a note that a service action could not be completed | In implementation; acceptance pending |
| UI-07 | P2 | Leaving an unsaved request silently loses the work | In implementation; acceptance pending |
| UI-08 | P2 | Back to users/devices discards the originating list filters and search | In implementation; acceptance pending |
| UI-09 | P2 | Free-of-charge customer shows contradictory billing readiness, rate blockers and contract messaging | In implementation; acceptance pending |
| UI-10 | P2 | Filters and Refresh lose their text labels at narrow breakpoints without an alternative accessible name | In implementation; acceptance pending |
| UI-11 | P2 | Activity date-range inputs have no individual accessible labels | In implementation; acceptance pending |
| UI-12 | P3 | Shared list status changes lack announcement markup | In implementation; acceptance pending |

## Release procedure

1. Run all CI checks against the exact candidate commit. The Server job installs ERPNext before MSP on the supported version-16 framework branch, disables outgoing mail and the scheduler on its disposable site, migrates twice, builds and checks release identity.
2. Prepare a sanitized staging site with `allow_tests` and `mute_emails` enabled. Existing `nexgen_msp.utils.e2e_fixture` routines build synthetic companies, departments, accounts and services. Run them only on an isolated test site; keep generated state outside the repository.
3. Record a database backup and rollback procedure; test upgrade from the deployed baseline with representative sanitized data. A fresh install and repeated migrate do not prove production upgrade behavior.
4. Run the role and billing acceptance matrix, including separate database connections for concurrent invoice posting, ERPNext ledger/tax/payment terms, real notification queues and customer isolation.
5. Run desktop, narrow-screen, keyboard and screen-reader browser acceptance. Component DOM checks alone do not establish these results.
6. Require independent review before merging. Configure the actual delivery branches to require CI / Frontend, CI / Isolated regressions and CI / Server and at least one approval. This repository change does not itself grant or configure GitHub administration permissions.
7. Build on the clean release commit and run `bench --site SITE execute nexgen_msp.utils.release_info.assert_release_ready`. Administrators can inspect `/api/method/nexgen_msp.api.release.get_release_info`. The diagnostic reports backend SHA, frontend SHA/build date and required schema fingerprint.
8. Mark an audit entry accepted only after its evidence has been attached. Preserve separate delivered, tested and business-accepted states when reconciling the MSP project board.

## Verification record

Implementation is in progress. See commit history and the final verification update; no staging, production, or business acceptance is implied by this initial ledger.
