# Semgrep security review — 117 assigned findings

## Result and scope

The six assigned rule classes are fully dispositioned: **117 finding segments across 40 files**. Source tracing did not establish an uncontrolled SQL fragment, path, template source, or arbitrary-user input flow at these flagged calls. The review nevertheless found eight concrete correctness/privacy boundary defects in or adjacent to these paths. They have bounded source corrections and regressions, listed below. This is a semantic review of the supplied scan, not a claim that the repository is finding-free or that the new native test suite has passed.

Reviewed full-checkout scan: candidate `8c97f3004820e69e2ca2f67aa1cf8a426b8c9cca`, workflow run `52830059226`, job `163537202749`. Input files are `linter-52830059226-finding-sections.json` and `linter-52830059226-163537202749.log`. Semgrep was `1.190.0`, image digest `sha256:7addb2e70ff1a67e571b3b5ace219c6148b3cb0ba533008a6e1cf5d6ef164402`; the official Frappe rules revision was `81a6e3d47a328249e8ddf04c586e493dd5553002`.

This review does not cover the other **897** full-checkout findings. It did not invoke a networked scanner, upload repository metadata, alter the rule set, or add blanket `nosemgrep` exclusions. The scan predates the corrective commits. A future differential check remains a separate CI result and cannot erase the recorded full-scan debt.

| Rule class | Assigned segments | Semantic disposition |
| --- | ---: | --- |
| SQL formatting/interpolation | 86 | Controlled identifiers/clauses, bound values, or integer-normalized paging; separate join/privacy defects corrected |
| Guest endpoints | 7 | Intentional login/enrollment/session bootstrap, with reviewed credential/session/rate boundaries |
| Session user changes | 19 | Four guarded render/restore calls and fifteen non-whitelisted test-site fixture calls |
| File access | 2 | Fixed application data path; no caller-selected path |
| Template rendering | 2 | Controlled Email Template source, privileged editing, context separated from source |
| User class override | 1 | Intentional branded reset-mail override inheriting framework authentication |

Each segment has its exact scan file, line, enclosing function, baseline attribution, rationale, and linked corrective finding in [the full disposition JSON](evidence/security-scan-dispositions-2026-12-30.json). Line numbers identify the scanned candidate, not the current edited line positions.

## Baseline attribution is not a security waiver

The supplied AST comparison uses baseline `3dd2e89af419184168f556bb2673b8253c1602ac` and source head `b2d7e3fe100deffa6cec291d08987521cf5edf04`. Within this review's 117 segments, **95** have an exact flagged construct at baseline, **20** have a changed counterpart in the same function, and **2** have no same-function counterpart. All 31 non-SQL segments are exact construct matches; the SQL split is 64 exact, 20 changed, 2 without a counterpart.

This is source-construct attribution, **not an actual baseline Semgrep run**. It does not establish that every enclosing permission decision was unchanged. Surrounding callers, scope guards, and framework behavior were reviewed even when the flagged expression was old. The two new SQL constructs are `DashboardService._portfolio`'s second query and `PortalService.list_service_assignments`' replacement of an ORM read. Their identifiers and current-state expressions are internal, and their record/filter values remain bound.

## Concrete source corrections

The corrections are local commits on the isolated `msp-ai-semgrep-review` branch, based on `b2d7e3fe100deffa6cec291d08987521cf5edf04`. Parent integration may give them different SHAs. The final reviewed source head is `20a309ff9c4ae950f5e4caabe551ada0dd2ca5b9`.

### SG-01 — Device search counters referenced an unjoined holder

Commit: `b2ce6a4`.

Added the same holder LEFT JOIN used by the list query; search/count now agree.

Three actual-function/SQLite tests reproduced missing holder columns before correction and pass afterward; two native predicate tests added.

### SG-02 — Device/person related history bypassed private-request visibility

Commit: `952df20`.

Shared history scope mirrors staff list visibility and portal company/own-Draft visibility, including device context and person activity.

Six production-function/SQL regressions red then green; three native history cases added. A corrupt legacy foreign link was also tested defensively, without claiming normal cross-company writes were reproduced.

### SG-03 — Pending operation DTO exposed private request metadata

Commit: `7f2d3dc`.

Unreadable pending work retains a truthy generic marker while private identifiers/operation/holders are null. DeviceDetail suppresses the null link; duplicate operations remain blocked.

Three isolated regressions red then green; one native case; fifteen DeviceDetail tests passed including two new cases, targeted ESLint and TypeScript build passed.

### SG-04 — Conflict validation exposed a private blocking request identifier

Commit: `ca3b4bc`.

Holder/service-change/service-addition conflicts preserve the blocking guard while including a request ID only when existing parent policy allows it.

Four isolated tests with seven red assertions then green. One native case added; c859418 corrects that fixture to submit the second operation because Draft validation deliberately skips conflict checks.

### SG-05 — Execution/requested-record read boundaries skipped parent visibility

Commit: `355910c`.

Public staff execution plans, requested snapshots, claimed work orders and requested-entity operations apply the current parent request guard before returning or changing work. Separate legitimate portal composition remains intact.

Eight isolated tests with twenty-three red assertions then green; six native tests added. UX independent source review found no blocker.

### SG-06 — Generic framework APIs bypassed request-family privacy

Commit: `a2c5711`.

Five standalone request-family DocTypes apply stored parent/state and candidate visibility; list conditions use the same policy and explicit permission user without session impersonation.

Eight isolated tests with 173 red assertions then green; five initial native generic API tests. Independent review then found the distinct child-save gap SG-08, which the original set_value test did not cover.

### SG-07 — DocShare fallback could override mandatory raw-access boundaries

Commit: `dfe4a28`.

New non-Administrator/Everyone grants are rejected for the exact fourteen existing protected DocTypes. A read-only aggregate/detail preflight blocks migration/release readiness for incompatible existing shares; no existing permission data is deleted.

Eight share-policy tests plus one release gate regression; initial red run had 43 assertion failures, then all passed. Six native cases include actual framework fallback and explicit save-to-zero revocation. Billing independent review found no blocker.

### SG-08 — Candidate child parents and parent-save child names could move private rows

Commit: `c859418` plus `20a309f`.

The four confirmed request/work-order child types check current stored owner tuples on direct saves, and both parent types batch-check all named supplied children before direct updates. Native get_values keeps ordered FOR UPDATE reads. The built-in Administrator maintenance convention remains explicit.

Independent probe executed pinned Frappe child permission code and actual MSP guards, reproducing False-to-True permission changes for all four types. Six mutation-model regressions produced eleven red assertions, then passed; four native methods cover the denied paths plus allowed owned edits and portal composition. Native DB save/concurrency acceptance remains pending.

## Permission policy and framework compatibility

Staff continue to reach all authorized customers under the established application role policy. The work does not globally deny ordinary ERP roles or independent Desk permissions. Customer-only accounts continue to use scoped portal APIs with the Contact/customer-permission intersection and explicit customer rights. The built-in `Administrator` remains Frappe's superuser/maintenance exception; holding the application `MSP System Admin` role alone does not grant that exception.

Request-family raw checks use the explicit `user` argument passed by Frappe rather than `set_user`. Standalone records check stored canonical request state/parent as well as submitted candidate values. This prevents a payload from turning an unreadable Draft or private request into a seemingly visible record merely by rewriting its requester, status, or parent. The same parent visibility protects execution and requested-entity reads before snapshots or private context are assembled.

The independent child-row probe showed why ordinary parent hooks were not sufficient. Pinned Frappe child permissions use the candidate parent from a submitted document. Direct child saves can therefore pass that permission check before the previous record is loaded. A visible parent save has a second path: Frappe updates each supplied named child directly, without invoking child validate hooks. The new checks run before validation at both relevant boundaries, use current stored `(parent, parenttype, parentfield)` values, and reject foreign ownership with a generic message. They cover exactly Request Line, Subject, Action Group, and Work Order Checklist Item. Parent checks are batched by table: at most three reads for an MSP Request and one for a Work Order, rather than one read per child. They do not trust a caller's `__islocal` flag.

The follow-up uses `frappe.db.get_values` with a name-IN filter, explicit owner fields, `order_by="name"`, `as_dict=True`, and `for_update=True`. The exact pinned database implementation forwards these options to its query builder without a default limit or cache in this call. This preserves the ordered current read, including hidden rows needed to reject an ownership forgery. It adds no parent lock and no new session impersonation. The direct-child path already holds the child via Frappe's current previous-document read; the guard rechecks that row. Actual database concurrency and all framework hook execution remain native-CI acceptance work.

Primary framework sources inspected at `2ac00f511a35d08bfe5ae8987736686d166d72f4`:

| Primary source | Contract reviewed |
| --- | --- |
| [permissions.py](https://github.com/frappe/frappe/blob/2ac00f511a35d08bfe5ae8987736686d166d72f4/frappe/permissions.py) | Explicit user checks, controller denial, share fallback, candidate-parent child permissions |
| [database/query.py](https://github.com/frappe/frappe/blob/2ac00f511a35d08bfe5ae8987736686d166d72f4/frappe/database/query.py) | Query-hook doctype/user forwarding, child propagation, shared rows after normal constraints, IN/filter/order/FOR UPDATE support |
| [database/database.py](https://github.com/frappe/frappe/blob/2ac00f511a35d08bfe5ae8987736686d166d72f4/frappe/database/database.py) | Native get_values arguments and forwarding of the current batched read |
| [client.py](https://github.com/frappe/frappe/blob/2ac00f511a35d08bfe5ae8987736686d166d72f4/frappe/client.py) | Generic get/list/set_value versus JSON save candidate construction |
| [model/document.py](https://github.com/frappe/frappe/blob/2ac00f511a35d08bfe5ae8987736686d166d72f4/frappe/model/document.py) | Save ordering, current previous-document lock, before_validate, direct child db_update behavior |
| [share.py](https://github.com/frappe/frappe/blob/2ac00f511a35d08bfe5ae8987736686d166d72f4/frappe/share.py) | Normal share writes and explicit save-to-zero/delete revocation |
| [DocShare controller](https://github.com/frappe/frappe/blob/2ac00f511a35d08bfe5ae8987736686d166d72f4/frappe/core/doctype/docshare/docshare.py) | Native share recipient/permission normalization and validate event |
| [Email Template schema](https://github.com/frappe/frappe/blob/2ac00f511a35d08bfe5ae8987736686d166d72f4/frappe/email/doctype/email_template/email_template.json) | Privileged template creation/editing and read-only Desk User permission |
| [Jinja environment](https://github.com/frappe/frappe/blob/2ac00f511a35d08bfe5ae8987736686d166d72f4/frappe/utils/jinja.py) | Sandboxed rendering and safe_render default |

Exact independent source evidence is also retained in `frappe16_permissions_share_review.py`, `independent-child-permission-probe.py`, and `independent-child-permission-probe.log`. The probe executes the pinned permission body and production application guards; it is not a native database save.

## Existing DocShares: conditional activation gate, no silent cleanup

Frappe's document permission fallback and list-query share union can grant access after application hooks deny it. A grant valid at creation can also survive a future role revocation or a change to a private request state. The application has no supported production feature creating these document shares. New grants to non-Administrator accounts, including Everyone, are therefore rejected for the exact fourteen already raw-protected types:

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

Unrelated ERP sharing and shares to the framework Administrator are unchanged. A fully explicit revocation of an existing share can still use Frappe's zero/save/delete sequence, provided all standard and custom permission flags are zero. No existing DocShare is automatically deleted, modified, or revoked.

**Existing incompatible shares remain effective under Frappe until an authorized, reviewed remediation removes them.** No production or staging inventory was executed in this task, so this report does not establish that any real site has zero such shares. `share_policy.preflight` returns aggregate counts/code without private account or document identities; `share_policy.inventory` restricts detailed rows to the framework Administrator. Both migration readiness and release readiness block activation when incompatible rows exist. The gate does not imply that preceding migration changes were rolled back. Repository documentation and exact read-only commands are in [the share preflight instructions](msp-share-preflight.md).

## Disposition details by rule class

### SQL interpolation

All 86 flagged SQL calls were traced to their identifier/fragment builders and callers. Dynamic-looking table names come from fixed DocType constants or explicit scope maps. Request target expressions use internal helpers with literal aliases. The dated service resolver emits internally selected SQL using parsed dates or a fixed parameter placeholder. Optional predicates are literal application clauses; customer/record/search values are bound parameters. KPI fields, bodies, and ordering come from a closed registry. Public selectors normalize their paging values. Migration identifiers come from fixed mappings, while the developer benchmark is explicitly non-whitelisted rather than claimed to have a test-site decorator it lacks.

This establishes no exploitable SQL input flow for the inspected sites, not correctness of every query or permission decision. The missing device holder JOIN and related request privacy defects are examples of real problems beside controlled interpolation. Those received fixes instead of being dismissed as baseline findings. The child correction initially used a safe fixed-table SQL expression; commit `20a309f` replaces it with the native parameterized locking read, so that new production interpolation is no longer present.

### Guest endpoints and account context

The seven guest methods serve the login, enrollment, or page-bootstrap flow. Password proof precedes a pending login token; completion takes the target account from that server-side token and validates the OTP before opening a session. Enrollment resolves either that authenticated pending context or the current signed-in user, with no arbitrary account selector. Rate limits remain in place. Guest session context contains no tenant/customer/role data, and CSRF refresh returns the calling session's own token.

Password-reset replies intentionally distinguish unknown accounts under the existing documented product choice. This review preserves that choice and the per-address/per-IP limits; it does not claim the endpoint conceals account existence.

### User changes, file access, templates, and User override

Four `set_user` segments are the elevation/restoration pairs for scoped invoice/breakdown rendering. Their public callers authorize the invoice/run and customer before elevation, and `finally` restores the original user even on failure. The other fifteen segments are non-whitelisted e2e fixture entry points guarded by `allow_tests`; those fixture actors are not public impersonation inputs.

Both file accesses use the application-controlled `data/import_mappings.json` path, without a client-supplied filename. Both template-render findings use stored Email Template source rather than composing source from record data. The pinned framework schema limits template editing to System Manager; context values stay context and the HTML body escapes untrusted strings except explicitly application-built markup. The separate MSP template editor is constrained by its own token grammar. Site-specific permission customizations were not inventoried.

The single User override inherits the framework User class and changes branded password-reset-mail delivery/host handling. It does not replace credential validation, password update, session creation, or framework permissions.

## Verification and exact limits

| Evidence | Result |
| --- | --- |
| Entire isolated unittest suite at `c859418` | **159 passed** (`semgrep-request-child-all-unit.log`) |
| Six child-ownership mutation-model tests before fix | **11 failing assertions**, no setup errors (`semgrep-request-child-red.log`) |
| Same six after correction | Passed (`semgrep-request-child-green.log`) |
| Same six after native get_values follow-up | Passed; checks require current read/order/fields (`semgrep-request-child-get-values.log`) |
| Pinned pre-commit on each corrective batch | Passed after normal formatter changes; final logs `semgrep-request-child-precommit.log` and `semgrep-request-child-get-values-precommit.log` |
| Pending-marker frontend focused tests | **15 passed**, including two new tests; targeted ESLint and TypeScript build passed |
| New native tests across this correction series | **28 added; not executed locally** |
| Production/staging calls, credential use, permission-data edits, GitHub writes | None by this review task |

The isolated tests use actual application functions, configured hooks, and SQLite/doubles that restore `sys.modules`. They assert deny/allow policy and observable mutation/read behavior; they do not emulate all Frappe controller or MariaDB transaction semantics. Native tests use the real generic APIs (`frappe.client.get/get_list/set_value/save`) and actual DocShare behavior where relevant, with disposable fixtures. Parent's exact-candidate Frappe/ERPNext CI remains required before native success can be stated.

Earlier red/green evidence is retained under the `semgrep-device-counts-*`, `semgrep-related-*`, `semgrep-pending-*`, `semgrep-execution-visibility-*`, `semgrep-conflict-visibility-*`, `semgrep-raw-request-visibility-*`, and `semgrep-share-policy-*` logs in this report directory. The exact full JSON dispositions preserve all 117 reviewed segment identities, even where the scanner reports two segments in the same function.

Independent reviews found no blocker in the pending-marker/UI and execution-boundary hunks, and no blocker in the raw standalone/share gate. The same independent review identified the child-row gap, which is corrected by the final two commits. Root relayed the final child correction review: no structural blocker found and the six focused tests passed independently. The reviewer's additional combined framework probe did not complete because automatic safety review blocked that turn; it was not rerun and is not counted as completed evidence. Native acceptance remains pending. No broader optional audit is claimed.

## Complete finding index

The table maps every assigned scan segment to the detailed JSON entry. `Exact`, `Changed`, and `New construct` describe AST attribution only. None is an automatic security waiver.

| ID | Rule | Scan location / function | Attribution |
| --- | --- | --- | --- |
| SG-001 | Guest | `nexgen_msp/api/auth/endpoints/v1.py:9` — `pre_login` | Exact |
| SG-002 | Guest | `nexgen_msp/api/auth/endpoints/v1.py:29` — `complete_login` | Exact |
| SG-003 | Guest | `nexgen_msp/api/auth/endpoints/v1.py:44` — `request_password_reset` | Exact |
| SG-004 | Guest | `nexgen_msp/api/core/endpoints/v1.py:10` — `get_session_context` | Exact |
| SG-005 | Guest | `nexgen_msp/api/core/endpoints/v1.py:16` — `get_csrf_token` | Exact |
| SG-006 | SQL | `nexgen_msp/api/internal/services/billing/accounting.py:383` — `_locked` | Exact |
| SG-007 | SQL | `nexgen_msp/api/internal/services/billing_service.py:1684` — `BillingService.build_lines` | Exact |
| SG-008 | SQL | `nexgen_msp/api/internal/services/billing_service.py:3384` — `BillingService.list_runs` | Exact |
| SG-009 | SQL | `nexgen_msp/api/internal/services/billing_service.py:3390` — `BillingService.list_runs` | Exact |
| SG-010 | SQL | `nexgen_msp/api/internal/services/billing_service.py:6157` — `BillingService.net_covered` | Exact |
| SG-011 | SQL | `nexgen_msp/api/internal/services/catalogue_service.py:96` — `CatalogueService.list_services` | Changed |
| SG-012 | SQL | `nexgen_msp/api/internal/services/catalogue_service.py:190` — `CatalogueService.search_catalogue_items` | Exact |
| SG-013 | SQL | `nexgen_msp/api/internal/services/catalogue_service.py:191` — `CatalogueService.search_catalogue_items` | Exact |
| SG-014 | SQL | `nexgen_msp/api/internal/services/catalogue_service.py:660` — `CatalogueService.get_service` | Changed |
| SG-015 | SQL | `nexgen_msp/api/internal/services/contract_service.py:344` — `ContractService.list_contracts` | Changed |
| SG-016 | SQL | `nexgen_msp/api/internal/services/contract_service.py:420` — `ContractService.get_contract` | Changed |
| SG-017 | SQL | `nexgen_msp/api/internal/services/coverage_resolver.py:34` — `_rows_for` | Exact |
| SG-018 | SQL | `nexgen_msp/api/internal/services/customer_service.py:404` — `CustomerService.list_customers` | Exact |
| SG-019 | SQL | `nexgen_msp/api/internal/services/dashboard_service.py:135` — `DashboardService._request_counters` | Exact |
| SG-020 | SQL | `nexgen_msp/api/internal/services/dashboard_service.py:155` — `DashboardService._request_counters` | Exact |
| SG-021 | SQL | `nexgen_msp/api/internal/services/dashboard_service.py:179` — `DashboardService._queue` | Exact |
| SG-022 | SQL | `nexgen_msp/api/internal/services/dashboard_service.py:206` — `DashboardService._pending_lines` | Exact |
| SG-023 | SQL | `nexgen_msp/api/internal/services/dashboard_service.py:246` — `DashboardService._portfolio` | Changed |
| SG-024 | SQL | `nexgen_msp/api/internal/services/dashboard_service.py:258` — `DashboardService._portfolio` | New construct |
| SG-025 | SQL | `nexgen_msp/api/internal/services/dashboard_service.py:311` — `DashboardService.list_kpi_rows` | Exact |
| SG-026 | SQL | `nexgen_msp/api/internal/services/dashboard_service.py:318` — `DashboardService.list_kpi_rows` | Exact |
| SG-027 | SQL | `nexgen_msp/api/internal/services/device_service.py:57` — `DeviceService.get_stats.count` | Exact |
| SG-028 | SQL | `nexgen_msp/api/internal/services/device_service.py:159` — `DeviceService.list_devices` | Exact |
| SG-029 | SQL | `nexgen_msp/api/internal/services/device_service.py:161` — `DeviceService.list_devices` | Changed |
| SG-030 | SQL | `nexgen_msp/api/internal/services/device_service.py:326` — `DeviceService._pending_operation` | Exact |
| SG-031 | SQL | `nexgen_msp/api/internal/services/device_service.py:433` — `DeviceService.read_device` | Changed |
| SG-032 | SQL | `nexgen_msp/api/internal/services/device_service.py:454` — `DeviceService.read_device` | Exact |
| SG-033 | SQL | `nexgen_msp/api/internal/services/device_service.py:973` — `DeviceService.list_customer_devices` | Changed |
| SG-034 | SQL | `nexgen_msp/api/internal/services/msp_contract_service.py:101` — `MSPContractService.list_contracts` | Exact |
| SG-035 | SQL | `nexgen_msp/api/internal/services/notification_dispatch_service.py:939` — `NotificationDispatchService.reconcile` | Exact |
| SG-036 | SQL | `nexgen_msp/api/internal/services/notification_reminder_service.py:186` — `NotificationReminderService._candidates` | Exact |
| SG-037 | SQL | `nexgen_msp/api/internal/services/notification_template_service.py:636` — `NotificationTemplateService._for_update` | Exact |
| SG-038 | SQL | `nexgen_msp/api/internal/services/request_comment_service.py:279` — `RequestCommentService._page` | Exact |
| SG-039 | SQL | `nexgen_msp/api/internal/services/request_execution_service.py:2796` — `RequestExecutionService._claimed` | Exact |
| SG-040 | SQL | `nexgen_msp/api/internal/services/request_service.py:291` — `RequestService.list_requests` | Exact |
| SG-041 | SQL | `nexgen_msp/api/internal/services/request_service.py:294` — `RequestService.list_requests` | Exact |
| SG-042 | SQL | `nexgen_msp/api/internal/services/request_service.py:370` — `RequestService.get_stats` | Exact |
| SG-043 | SQL | `nexgen_msp/api/internal/services/request_service.py:626` — `RequestService._people_facts` | Changed |
| SG-044 | SQL | `nexgen_msp/api/internal/services/request_service.py:658` — `RequestService._people_facts` | Exact |
| SG-045 | SQL | `nexgen_msp/api/internal/services/requested_device_service.py:67` — `guard_request_work` | Exact |
| SG-046 | SQL | `nexgen_msp/api/internal/services/requested_device_service.py:505` — `RequestedDeviceService.selectable_device_page` | Exact |
| SG-047 | SQL | `nexgen_msp/api/internal/services/requested_device_service.py:526` — `RequestedDeviceService.selectable_device_page` | Exact |
| SG-048 | SQL | `nexgen_msp/api/internal/services/requested_entity_presentation.py:233` — `RequestedEntityPresentation._lines` | Exact |
| SG-049 | SQL | `nexgen_msp/api/internal/services/sales_invoice_service.py:122` — `list_invoices` | Exact |
| SG-050 | SQL | `nexgen_msp/api/internal/services/sales_invoice_service.py:128` — `list_invoices` | Exact |
| SG-051 | SQL | `nexgen_msp/api/internal/services/service_lifecycle_service.py:545` — `ServiceLifecycleService._lock_target` | Exact |
| SG-052 | SQL | `nexgen_msp/api/internal/services/user_360_service.py:209` — `User360Service._personal_services` | Changed |
| SG-053 | SQL | `nexgen_msp/api/internal/services/user_360_service.py:302` — `User360Service._service_portfolio` | Exact |
| SG-054 | SQL | `nexgen_msp/api/internal/services/user_360_service.py:324` — `User360Service._service_portfolio` | Exact |
| SG-055 | SQL | `nexgen_msp/api/internal/services/user_360_service.py:417` — `User360Service._closed_personal_services` | Changed |
| SG-056 | SQL | `nexgen_msp/api/internal/services/user_360_service.py:614` — `User360Service._requests_touching` | Exact |
| SG-057 | SQL | `nexgen_msp/api/internal/services/user_360_service.py:652` — `User360Service._request_lines` | Exact |
| SG-058 | SQL | `nexgen_msp/api/internal/services/user_service.py:147` — `UserService.get_stats.count` | Exact |
| SG-059 | SQL | `nexgen_msp/api/internal/services/user_service.py:283` — `UserService.list_users` | Exact |
| SG-060 | SQL | `nexgen_msp/api/internal/services/user_service.py:286` — `UserService.list_users` | Changed |
| SG-061 | SQL | `nexgen_msp/api/portal/services/portal_service.py:259` — `PortalService._count_kpi` | Changed |
| SG-062 | SQL | `nexgen_msp/api/portal/services/portal_service.py:285` — `PortalService.list_kpi_rows` | Exact |
| SG-063 | SQL | `nexgen_msp/api/portal/services/portal_service.py:429` — `PortalService._add_service_counts` | Changed |
| SG-064 | SQL | `nexgen_msp/api/portal/services/portal_service.py:446` — `PortalService._add_service_counts` | Changed |
| SG-065 | SQL | `nexgen_msp/api/portal/services/portal_service.py:685` — `PortalService._add_device_service_counts` | Changed |
| SG-066 | SQL | `nexgen_msp/api/portal/services/portal_service.py:736` — `PortalService.list_service_assignments` | New construct |
| SG-067 | SQL | `nexgen_msp/api/portal/services/portal_service.py:833` — `PortalService.get_request` | Changed |
| SG-068 | SQL | `nexgen_msp/api/portal/services/portal_service.py:2926` — `PortalService.list_users_with_services` | Exact |
| SG-069 | SQL | `nexgen_msp/api/portal/services/portal_service.py:2948` — `PortalService.list_users_with_services` | Exact |
| SG-070 | SQL | `nexgen_msp/api/portal/services/portal_service.py:2965` — `PortalService.list_subscribed_services` | Changed |
| SG-071 | SQL | `nexgen_msp/api/portal/services/portal_service.py:3010` — `PortalService.service_portfolio` | Changed |
| SG-072 | SQL | `nexgen_msp/api/portal/services/portal_service.py:3142` — `PortalService.list_service_rows` | Exact |
| SG-073 | SQL | `nexgen_msp/api/portal/services/portal_service.py:3175` — `PortalService.list_service_rows` | Exact |
| SG-074 | set_user | `nexgen_msp/api/portal/services/portal_service.py:3519` — `PortalService.download_breakdown` | Exact |
| SG-075 | set_user | `nexgen_msp/api/portal/services/portal_service.py:3523` — `PortalService.download_breakdown` | Exact |
| SG-076 | SQL | `nexgen_msp/api/portal/services/portal_service.py:3880` — `PortalService.service_state` | Changed |
| SG-077 | SQL | `nexgen_msp/api/portal/services/request_builder_service.py:54` — `RequestBuilderService.search_users` | Exact |
| SG-078 | SQL | `nexgen_msp/api/portal/services/request_builder_service.py:107` — `RequestBuilderService._selection` | Exact |
| SG-079 | SQL | `nexgen_msp/api/portal/services/request_scope_service.py:468` — `_in_flight` | Exact |
| SG-080 | Guest | `nexgen_msp/api/two_factor/endpoints/v1.py:16` — `start_two_factor_setup` | Exact |
| SG-081 | Guest | `nexgen_msp/api/two_factor/endpoints/v1.py:26` — `verify_two_factor_setup` | Exact |
| SG-082 | User override | `nexgen_msp/hooks.py:67` — `module` | Exact |
| SG-083 | SQL | `nexgen_msp/patches/build_department_catalogue.py:98` — `_collect_raw_values` | Exact |
| SG-084 | SQL | `nexgen_msp/patches/build_department_catalogue.py:176` — `_rewrite` | Exact |
| SG-085 | SQL | `nexgen_msp/patches/remarks_to_log.py:17` — `execute` | Exact |
| SG-086 | SQL | `nexgen_msp/patches/rename_request_doctypes.py:65` — `settle_stored_names` | Exact |
| SG-087 | SQL | `nexgen_msp/patches/rename_request_field.py:33` — `move_column` | Exact |
| SG-088 | SQL | `nexgen_msp/patches/rename_request_field.py:55` — `move_column` | Exact |
| SG-089 | SQL | `nexgen_msp/patches/requested_entities.py:183` — `_rows` | Exact |
| SG-090 | set_user | `nexgen_msp/utils/e2e_fixture.py:245` — `setup` | Exact |
| SG-091 | set_user | `nexgen_msp/utils/e2e_fixture.py:376` — `submitted_request` | Exact |
| SG-092 | set_user | `nexgen_msp/utils/e2e_fixture.py:425` — `submitted_request` | Exact |
| SG-093 | set_user | `nexgen_msp/utils/e2e_fixture.py:465` — `add_request` | Exact |
| SG-094 | set_user | `nexgen_msp/utils/e2e_fixture.py:497` — `add_request` | Exact |
| SG-095 | set_user | `nexgen_msp/utils/e2e_fixture.py:500` — `add_request` | Exact |
| SG-096 | set_user | `nexgen_msp/utils/e2e_fixture.py:512` — `add_request` | Exact |
| SG-097 | set_user | `nexgen_msp/utils/e2e_fixture.py:555` — `new_person_request` | Exact |
| SG-098 | set_user | `nexgen_msp/utils/e2e_fixture.py:621` — `new_person_request` | Exact |
| SG-099 | set_user | `nexgen_msp/utils/e2e_fixture.py:638` — `journey_ground` | Exact |
| SG-100 | set_user | `nexgen_msp/utils/e2e_fixture.py:702` — `journey_teardown` | Exact |
| SG-101 | SQL | `nexgen_msp/utils/e2e_fixture.py:712` — `journey_teardown` | Exact |
| SG-102 | set_user | `nexgen_msp/utils/e2e_fixture.py:784` — `teardown` | Exact |
| SG-103 | SQL | `nexgen_msp/utils/e2e_fixture.py:887` — `_matrix_counts` | Exact |
| SG-104 | set_user | `nexgen_msp/utils/e2e_fixture.py:915` — `matrix_ground` | Exact |
| SG-105 | set_user | `nexgen_msp/utils/e2e_fixture.py:1125` — `matrix_teardown` | Exact |
| SG-106 | set_user | `nexgen_msp/utils/e2e_fixture.py:1193` — `matrix_facts` | Exact |
| SG-107 | SQL | `nexgen_msp/utils/export_columns.py:143` — `fill_people_extras` | Exact |
| SG-108 | SQL | `nexgen_msp/utils/export_columns.py:274` — `of_people` | Exact |
| SG-109 | SQL | `nexgen_msp/utils/export_columns.py:303` — `of_devices` | Exact |
| SG-110 | File | `nexgen_msp/utils/import_mappings.py:31` — `export_mappings` | Exact |
| SG-111 | File | `nexgen_msp/utils/import_mappings.py:49` — `ensure_mappings` | Exact |
| SG-112 | set_user | `nexgen_msp/utils/invoice_pdf.py:57` — `render` | Exact |
| SG-113 | set_user | `nexgen_msp/utils/invoice_pdf.py:64` — `render` | Exact |
| SG-114 | SQL | `nexgen_msp/utils/load_bench.py:255` — `_purge` | Exact |
| SG-115 | Template | `nexgen_msp/utils/notifications.py:409` — `render` | Exact |
| SG-116 | Template | `nexgen_msp/utils/notifications.py:410` — `render` | Exact |
| SG-117 | SQL | `nexgen_msp/utils/pricing.py:33` — `customer_price` | Exact |
