# Independent review record for the MSP AI branch

Separate agents reviewed code outside their authored packages. This is an independent AI-assisted source review, not a formal human PR approval or a certification of the deployed application. Review findings were reproduced where feasible, corrected in separate commits, and rechecked. The final candidate still needs the native ERPNext, role and browser gates in the release checklist.

## Findings corrected during review

| Review finding | Evidence before correction | Correction and recheck |
| --- | --- | --- |
| Mixed-rate billing differed by execution shape | The same September coverage produced 1.166 months / 199.90 in one run and 1 month / 166.70 over successive runs | Reserve each in-run piece's actual dates before the next calculation. Independent actual-builder cases match across 28-, 29-, 30- and 31-day months. |
| Selected credit pieces exceeded source money | Six pieces totaling one month of a 100 source previewed 100.02 of credit | Allocate money cumulatively per original source line and use the same allocation for preview/persistence. Independent partition cases conserve exactly the source remainder. |
| Final fractional native return was rejected as changed pricing | Remaining quantity 0.333334 and money 33.34 required an effective rate above the original 100 | Preserve the original rate and source item. Use a bounded, clearly described zero-quantity currency adjustment before the quantity row. Selected actual ERPNext v16 validators accept that order and reject excess quantity, reversed exhaustion order and a FIFO rate increase. Native posting/GL remains a separate gate. |
| Request closure could read a stale fulfillment snapshot | A waiting closer's ordinary reads missed work committed before it acquired the parent lock | Load the parent, child work and closure evidence using current locking reads. Keep parent-request-before-child order. Current/stale boundary regressions pass; real two-connection timing remains required. |
| Direct request actions bypassed record-specific restrictions | A Technician could reject a Billing Dispute or another requester's private draft through a direct call | Apply the same request-specific visibility/commercial rule to reads, state transitions and line decisions. Denial regressions pass. |
| Generic Frappe calls bypassed the MSP session factor gate | Direct MSP resource routes were protected while `frappe.client` calls targeting the same DocType were not | Classify actual target arguments, JSON documents, generic aliases, v1/v2 routes and legacy `cmd` dispatch. Preserve unrelated ERP API behavior. Scope includes shipped MSP APIs; site-specific custom reports require inventory. |
| Multi-company customer accounts lacked a usable company context | Backend correctly rejected an omitted company, but the ordinary customer portal offered no selector | Add an explicit membership-limited workspace selector, company-specific rights/departments caches and safe request ownership during navigation. Initial company selection preserves the requested deep link; named request details align with the authorized record company. |
| Inputs typed during a pending profile/customer save were lost | An earlier response closed the form after newer unsent values were entered | Disable all mutable controls while saving, retain values on failure, and preserve shared-record restrictions. Deferred-response component regressions pass. |
| Matching release metadata could pass without usable browser files | A matching clean release.json alone was reported ready | Record every emitted browser file; verify hashes, entry references and exact served HTML. Independent probes reject manifest-only builds, missing lazy chunks, stale HTML and outside-directory symlinks. |
| Fresh installs omitted the billing-contact field | Field creation existed in a historical patch, but installation fixtures omitted it | Add the Contact link field to fixtures. Fresh schema and migration replay pass in CI; the immediate post-install assertion is retained. |
| New service creation could query stale state after waiting for a target lock | An ordinary read missed an assignment another transaction had just opened | Use a current locking overlap query after the existing target lock. Duplicate-open and inclusive-date regressions pass. |
| Bench rewrote an obsolete dependency lock | Clean-source readiness correctly failed even though source SHA, schema and browser hashes agreed | Keep the npm lock as the canonical graph and make the root build restore it before compiling. The alternative Yarn lock is no longer tracked. |

## Evidence boundaries

- The isolated suite executes production functions with controlled Frappe/database boundaries. It demonstrates the specified calculations, guards and error handling; it does not reproduce MariaDB isolation or ERP document hooks.
- Independent billing probes add 12 mixed-rate period cases and 30 cumulative credit partitions to the supplied 37 billing regressions. Selected upstream validator functions were executed with attributed source, separately from the real native integration suite.
- The release/closure follow-up review executed 13 release and 10 closure regressions and checked current Frappe version-16 fixture timing and Document locking semantics.
- Component tests validate interaction/state behavior in JSDOM. They do not establish browser layout, real authentication, screen-reader announcements, browser translation or production latency.
- Native billing tests include temporary precision configuration only within the disposable test fixture. No global ERP quantity-precision property setter is installed by this branch.
- The original live service-action failure remains unreproduced. An accurate partial-closure summary and explicit follow-up ownership do not establish its root cause.

The final local release regression suite also verifies that an untracked application source file prevents a clean release identity.

Use the exact final candidate's CI results and the [acceptance ledger](msp-ai-acceptance.json) for release decisions. Do not replace missing evidence with an issue's historical Done status.
