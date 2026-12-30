# MSP candidate acceptance and release checklist

Use this with [the 44-journey ledger](msp-ai-acceptance.json). This is a reviewable release procedure, not evidence that the steps have already been executed. Source changes are on `msp-ai`; production deployment and business acceptance are separate actions.

## Candidate identity and installation

- Record the exact Git commit for MSP, Frappe and ERPNext, the database backup reference, and the build artifact identity. Do not substitute the package version for a source revision.
- On a disposable site, install ERPNext before MSP, with `allow_tests` and `mute_emails` enabled and the scheduler disabled. Use no production credentials or copied browser sessions.
- Require `schema_health.assert_ready` immediately after installation. Then migrate twice and require the schema to remain ready. The billing-contact fixture and partial-closure field must be present.
- Build from the clean candidate. Run `bench --site STAGING_SITE execute nexgen_msp.utils.release_info.assert_release_ready`. It must report matching source revisions, clean source state, complete schema, matching served HTML, and intact browser files.
- Separately test an upgrade from the identified deployed baseline with sanitized representative history. Repeated migration of a fresh site does not prove a production upgrade or rollback.
- Restore the backup on an isolated site and check that the original application remains usable. Keep the rollback boundary before financial posting; accounting documents created after a release cannot safely be undone by merely checking out older code.

## Access and company boundaries

Use separate sessions for Administrator, Technician, Customer Manager, Customer Operator, denied customer, and mixed staff/customer accounts. Give a multi-company customer different decision rights in companies A and B.

- Staff retain all-customer MSP scope, including mixed-role accounts. Independently authorized ERP Desk access survives migration and explicit MSP role changes.
- Customer-only access requires both the Contact relationship and Customer User Permission. Remove each independently and confirm that subsequent reads and writes deny access. Migration must not grant the removed relationship again.
- Exercise native MSP resource APIs, generic `frappe.client` methods, legacy `cmd`, v1/v2 routes, and normal application endpoints. Repeat before and after completion of the session's second factor. Unrelated ERP calls retain their own authorization policy.
- Run the read-only [MSP share preflight](msp-share-preflight.md). New incompatible grants are refused, but existing DocShare rows remain effective until an authorized review approves their removal. A nonempty inventory must block release activation; neither a passing document hook nor an issue status establishes that legacy shares are safe.
- Verify generic child saves and parent saves containing existing child names cannot move a row from a hidden or different parent. Check both stored and submitted parent relationships; the native Frappe save path is required evidence.
- Inventory any site-specific custom reports/integrations that are absent from the repository. The shipped app contains no native Report definitions; this does not establish what a particular site's custom reports expose.
- Confirm every mutation rejects GET and a missing/invalid CSRF token for cookie sessions. Confirm a customer cannot use generic DocType access to read another company's sites, departments or other MSP records.
- Confirm company switching is explicit when multiple memberships exist. A dirty request offers Stay, Discard, or Save and leave; saving retains the original company until it succeeds. A reopened request uses its saved company.
- Check related device/person histories, execution-plan reads, requested-record snapshots and conflict messages against the same parent-request visibility rules. Hidden pending work must still prevent a duplicate operation without disclosing its request ID, status or holder details.
- Verify private File permissions before Excel import, including an inaccessible private file, an authorized file and an invalid workbook. Do not use a URL's existence as permission.

## Financial reconciliation

Record source assignments, periods, rates, discounts, original invoice rows, precision settings and ledger totals. Run on real ERPNext/MariaDB; boundary doubles do not establish accounting behavior.

- The same dated coverage produces the same cumulative entitlement when processed in one run, in successive runs, after retry, and after revalidation. Include alternating rates within the month and each supported proration method.
- An explicitly selected split segment retains its discount after revalidation. Other segments remain unchanged.
- Race two separate database sessions creating an invoice from the same approved run. Exactly one linked order/invoice pair survives. Roll back an interrupted transaction and retry.
- Preserve fixed-date and installment payment schedules. Issue #20's configurable posting-date feature remains deferred.
- Exercise partial and final credits, six pieces that collectively consume one source line, previously reserved drafts, already submitted returns, and ambiguous legacy source mappings. Credits must not exceed either the original remaining quantity or money.
- Reconcile original revenue account, accounting dimensions, percentage/fixed taxes, original invoice item links, exchange rates where used, and final GL balances. Check that the return's sign is preserved in history and prints.
- Verify the last fractional return at the site's native quantity precision. The implementation must refuse an unrepresentable quantity clearly and roll back. A six-decimal test fixture is not a global production precision change. Any zero-quantity currency adjustment must retain the original item/account provenance, be clearly described, and stay within the remaining entitlement.
- A notification outcome after posting reports the independently posted invoice separately from confirmed queueing, confirmed non-queueing or an unknown outcome. An unknown outcome must ask for investigation before retry, never claim delivery or invite a duplicate posting. Retrying notification must leave accounting unchanged.
- Verify a missing runtime email template does not commit caller writes or release its savepoints/locks. A definitively uncommitted queue failure must roll back only that attempt, including its newly registered callbacks; an intervening commit or failed rollback must remain unknown. Empty queue results must not be accepted as delivery success.
- Automatic invoices go to the designated accounting contact, with no unrelated configured CC/BCC expansion. A manual send requires reviewed To/CC, subject, message and attachment preview, and is unavailable to customer-only users.

## Request completion and recovery

- Exercise requester → approver → technician → requester with real role sessions, including rejection, blocked work, resumption and final verification.
- Confirm dated activation, suspension, resume and end states agree across lists, detail pages, service selectors and dashboards. Read-only views must not rewrite lifecycle or invoice history. Prevent duplicate or out-of-order competing operations.
- Race service creation for one target and request closure against in-flight fulfillment using separate database connections. Current locked records must control the outcome.
- Close a partially completed request. Preserve completed work; require the unfinished-work disposition and eligible staff owner; show the same accurate summary to the requester. A Technician cannot mutate a Billing Dispute or another requester's private draft through a direct call.
- Reproduce the original live service-action failure using its error history and a synthetic equivalent. The new closure summary is not evidence that this underlying failure has been fixed.
- Confirm company-only mentions and notification audiences, including disabled or revoked accounts and recipients outside the request company. Use a captured-mail sink to inspect content and links.
- Retry failed comment notifications with a second worker. Confirm unknown delivery attempts are investigated before any resend and are not counted as confirmed sends. Invitation feedback must distinguish account creation from the invitation's queue outcome.

## Browser and usability acceptance

Run the candidate at desktop and narrow viewports in a real browser. Component tests are useful evidence but do not prove layout, screen-reader output or browser auto-translation.

- Complete the request journey with keyboard only. Verify topmost Escape behavior, focus trapping/restoration, Select navigation and accessible labels.
- Open nested selectors in a dirty form and return without losing values. During a pending save, mutable fields must not accept changes that an earlier response could discard. A failed save retains the entered values.
- Confirm selected people, linked devices and operation-specific exclusions are understandable before a bulk action is added. Missing serials explain whether the device exists without a serial or has not yet been created.
- Keep business names and identifiers intact under browser translation. Verify submission dates/age, narrow-screen filter labels, activity-date labels, loading/empty/error announcements, and return-to-list context.
- Check free-of-charge companies: billing exemption is explicit, no rate/readiness blocker is presented as payable work, and pricing controls enforce the same exemption as the backend.
- Recheck dirty-navigation blockers, initial deep links, company switching, role redirects, nested overlays and rich-text selection against the upgraded React Router and DOM-test dependencies. Keep component-test evidence separate from browser acceptance.
- Measure initial load and core interaction performance on representative hardware. The current production build still emits a large-bundle warning; no performance target is claimed from a successful compilation.

## Repository and owner acceptance

- Require the exact GitHub Actions check names `Frontend`, `Isolated regressions`, `Server`, `Frappe Linter`, and `Vulnerable Dependency Check`. Require at least one independent approval, dismiss stale approvals, and disallow force pushes/deletion on delivery branches. Repository source files do not configure these administration settings.
- Use [the roadmap map](msp-ai-roadmap.md) to reconcile the existing project and missing phase epics. Preserve the declined sub-scope of #18 and deferred #20. Do not close or reopen issues solely from this document.
- Attach evidence to each journey with candidate SHA, environment, role, synthetic records, result and remaining limitation. Distinguish implemented, automatically verified, staging-verified and business-accepted.
- Review the [frontend dependency evidence](frontend-dependency-review.md) alongside Python dependencies. The public-data comparator must have no indeterminate comparisons or high/critical findings; its successful exit can still include documented moderate findings. Disable automatic dependency-metadata audit uploads in build/install commands.
- Keep the PR in draft until blocking financial, access, migration and browser cases are resolved. Merge and deployment require the authorized release process.
