# Static-analysis follow-up register

This register tracks 750 inherited missing-annotation findings across 235 endpoints. They are accepted legacy debt for the exact reviewed source context, not fixed findings. No record is designated unreviewed; the review scope is the inherited missing input contract, not a claim that every service is free of defects.

Owner: **MSP maintainer**. Reviewed: **2026-12-31**. Acceptance expires: **2027-03-31**. This is a 90-day re-review deadline, not a promised migration-completion date.

Original base: `3dd2e89af419184168f556bb2673b8253c1602ac`. Scanned candidate: `8591129636b64ce64da1b99caa8fb4f98b5e238c`. Local equivalent: `17130cca0129cd208d06c7790f9301a903102aa9`. Shared tree: `2e9a39f169149d06ebcf3e1b746b16bd76b06609`.

Every endpoint below requires a deliberate migration of accepted wire forms and defaults, evaluated runtime annotations, and tests using native Frappe argument validation. Do not use `Any`, string/forward-reference annotations, suppressions or rule changes to close this debt. The original base remains fixed. A changed source/context invalidates acceptance until reviewed.

## Common completion criteria

- Inventory the real frontend and supported external-client wire forms: GET query strings, JSON/form bodies, omitted/null/empty values, and serialized versus decoded collections.
- Preserve documented defaults and deliberate service normalization, authorization, visibility, transaction and business-rule behavior.
- Add concrete evaluated parameter types and nested schemas; test accepted inputs for unchanged values/types, and malformed objects/collections for predictable rejection before unintended side effects.
- Use the actual Frappe validator, including decorators/error wrappers; cover representative HTTP calls and direct service callers where both are supported.
- Re-run the pinned scanner against the original base and remove only findings actually resolved. A new clean scan does not itself prove all business journeys.

## Focused review of changed wrappers

Five executable wrapper changes retain 12 inherited findings. A sixth function accounts for three findings but changed only docstring indentation. The focused source review found no new blocker in those inherited declarations. Malformed-input hardening remains explicit debt.

### `get_account_rights`

No new blocker found in the inherited user declaration. The added customer input is evaluated str-or-None. AuthorityService.get_account_rights still checks commercial-administration permission, user existence and actual customer memberships; an explicit non-member customer is rejected.

The legacy user argument lacks explicit scalar boundary validation. Its future annotation needs a native transport/default test and malformed-object rejection while preserving the multi-customer selector.

Evidence: `nexgen_msp/api/internal/services/authority_service.py`, `nexgen_msp/api/internal/services/contract_service.py`, `nexgen_msp/tests/test_security_regressions.py`, `nexgen_msp/tests/test_endpoint_argument_types.py`.

### `run_request_action`

No new blocker found in the inherited action/name/reason declarations. The new closure disposition/owner inputs have evaluated scalar annotations. RequestService.run_action still requires staff status, action-role authorization, allowed transition, visible request and required reason before saving; closure preparation remains inside the same guarded path.

Legacy non-scalar action/name/reason values are not uniformly rejected at the endpoint; they can produce lookup/type errors. A typed migration must preserve optional reason and reject malformed values before dispatch. This is accepted input-contract debt, not a claim of complete boundary validation.

Evidence: `nexgen_msp/api/internal/services/request_service.py`, `nexgen_msp/utils/request_closure.py`, `nexgen_msp/tests/test_partial_request_closure.py`, `nexgen_msp/tests/test_endpoint_argument_types.py`.

### `save_notification_rule_recipient_policies`

The apparent body change is only docstring indentation; executable statements, existing POST exposure and the three parameter declarations are unchanged. The wrapper still parses a JSON-string policy value and delegates to notification settings/policy services with administration, protected-recipient and revision checks.

A future contract must preserve JSON-string/decoded policies and numeric-string revisions, reject invalid nested policy shapes and keep revision/protected-recipient errors. No executable semantic change is accepted on the basis of this docstring-only difference.

Evidence: `nexgen_msp/api/internal/services/notification_settings_service.py`, `nexgen_msp/api/internal/services/notification_recipient_policy_service.py`, `nexgen_msp/tests/test_request_comments.py`.

### `send_sales_invoice_email`

No new blocker found in inherited name/recipients/request_id declarations. Added reviewed To/CC/subject/message inputs have evaluated annotations. InvoiceEmailService retains commercial permission and invoice/customer scope checks, posted-state validation, address validation, legacy recipient allowlisting, request-id shape/length checks and locked idempotency recheck.

Legacy recipients deliberately accept JSON/delimited strings or lists/tuples. The legacy invoice identifier and request identifier still lack endpoint scalar contracts; retain existing string normalization and duplicate-send behavior when migrating. Explicit reviewed recipient editing is an authorized existing feature, not a finding disposition that permits unauthenticated sends.

Evidence: `nexgen_msp/api/internal/services/invoice_email_service.py`, `nexgen_msp/tests/test_invoice_email.py`, `nexgen_msp/tests/test_endpoint_argument_types.py`.

### `set_account_rights`

No new blocker found in inherited user/rights declarations. The added customer selector is evaluated str-or-None. The service retains the administration guard, user/customer-role checks, explicit membership and ambiguous-customer rejection. Rights still accept JSON strings or decoded maps, and only declared right names are applied.

The existing rights parser does not provide a complete endpoint schema: non-map shapes and non-string department values can fail in service code. Migrate the map and identity together with compatibility and rejection tests; do not substitute a blanket scalar/list type.

Evidence: `nexgen_msp/api/internal/services/authority_service.py`, `nexgen_msp/api/internal/services/contract_service.py`, `nexgen_msp/tests/test_security_regressions.py`, `nexgen_msp/tests/test_endpoint_argument_types.py`.

### `set_billing_line_discount`

No new blocker found in inherited name/service_assignment/discount_percent declarations. The new exact segment identifier has an evaluated scalar annotation. BillingService retains administration and open-run guards, finite 0-to-100 discount validation, unique candidate selection and normal document-save validation.

Legacy numeric-string conversion and the optional assignment selector must be captured before introducing runtime types. Invalid complex shapes may still raise service-level type errors. The migration must retain native rounding, exact-segment selection and rejection of ambiguous segments.

Evidence: `nexgen_msp/api/internal/services/billing_service.py`, `nexgen_msp/tests/test_billing_corrections.py`, `nexgen_msp/tests/test_endpoint_argument_types.py`.

## Migration families

| Family | Endpoints | Findings | Status |
| --- | ---: | ---: | --- |
| [Internal activity and dashboard](#api-typing-activity-dashboard) | 2 | 9 | Accepted debt; migration open |
| [Asset remarks](#api-typing-asset-remarks) | 1 | 3 | Accepted debt; migration open |
| [Authentication](#api-typing-authentication) | 8 | 12 | Accepted debt; migration open |
| [Account authority](#api-typing-authority) | 4 | 7 | Accepted debt; migration open |
| [Billing and accounting operations](#api-typing-billing) | 30 | 85 | Accepted debt; migration open |
| [Service catalogue and item administration](#api-typing-catalogue) | 9 | 31 | Accepted debt; migration open |
| [Contracts and contract rates](#api-typing-contracts) | 11 | 28 | Accepted debt; migration open |
| [Internal customers and contacts](#api-typing-customers) | 10 | 34 | Accepted debt; migration open |
| [Department administration](#api-typing-departments) | 4 | 6 | Accepted debt; migration open |
| [Internal devices and lifecycle](#api-typing-devices) | 19 | 81 | Accepted debt; migration open |
| [Internal and portal exports](#api-typing-exports) | 6 | 39 | Accepted debt; migration open |
| [Invoice email delivery](#api-typing-invoice-email) | 3 | 5 | Accepted debt; migration open |
| [Notification administration](#api-typing-notifications) | 18 | 56 | Accepted debt; migration open |
| [Internal people and services](#api-typing-people) | 13 | 74 | Accepted debt; migration open |
| [Portal billing](#api-typing-portal-billing) | 5 | 6 | Accepted debt; migration open |
| [Portal request builder and scope](#api-typing-portal-builder) | 8 | 17 | Accepted debt; migration open |
| [Portal devices](#api-typing-portal-devices) | 4 | 12 | Accepted debt; migration open |
| [Portal overview and activity](#api-typing-portal-overview) | 5 | 9 | Accepted debt; migration open |
| [Portal people](#api-typing-portal-people) | 6 | 14 | Accepted debt; migration open |
| [Portal request lifecycle](#api-typing-portal-requests) | 10 | 45 | Accepted debt; migration open |
| [Portal service portfolio](#api-typing-portal-services) | 7 | 28 | Accepted debt; migration open |
| [Request comments](#api-typing-request-comments) | 6 | 18 | Accepted debt; migration open |
| [Internal request execution](#api-typing-request-execution) | 19 | 55 | Accepted debt; migration open |
| [Internal request lifecycle](#api-typing-request-lifecycle) | 9 | 34 | Accepted debt; migration open |
| [Request presentation](#api-typing-request-presentation) | 3 | 9 | Accepted debt; migration open |
| [Internal service availability](#api-typing-service-availability) | 2 | 2 | Accepted debt; migration open |
| [Settings and imports](#api-typing-settings-imports) | 6 | 11 | Accepted debt; migration open |
| [Team and account administration](#api-typing-team) | 7 | 20 | Accepted debt; migration open |

<a id="api-typing-activity-dashboard"></a>
## Internal activity and dashboard

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Preserve numeric-string pagination, date/filter collections and KPI names; retain visibility and query-binding behavior.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.list_activity` | `customers`, `date_from`, `date_to`, `kinds`, `page_length`, `start` | TYP-0306, TYP-0307, TYP-0308, TYP-0309, TYP-0310, TYP-0311 |
| `internal.list_dashboard_kpi_rows` | `kpi`, `page_length`, `start` | TYP-0321, TYP-0322, TYP-0323 |

<a id="api-typing-asset-remarks"></a>
## Asset remarks

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Define document type/name/text inputs and retain the existing allowed-document and permission checks.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.add_remark` | `doctype`, `name`, `note` | TYP-0010, TYP-0011, TYP-0012 |

<a id="api-typing-authentication"></a>
## Authentication

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Preserve omitted values and literal credential/token/code strings; reject collection-shaped credentials before rate-limit and authentication dispatch. Exercise guest and session-bound flows with native Frappe validation.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `auth.complete_login` | `otp`, `pending_token`, `username` | TYP-0001, TYP-0002, TYP-0003 |
| `auth.pre_login` | `password`, `username` | TYP-0004, TYP-0005 |
| `auth.request_password_reset` | `user` | TYP-0006 |
| `two_factor.reset_own_two_factor` | `password` | TYP-0745 |
| `two_factor.reset_two_factor` | `user` | TYP-0746 |
| `two_factor.start_two_factor_setup` | `pending_token` | TYP-0747 |
| `two_factor.verify_two_factor` | `code` | TYP-0748 |
| `two_factor.verify_two_factor_setup` | `otp`, `pending_token` | TYP-0749, TYP-0750 |

<a id="api-typing-authority"></a>
## Account authority

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Preserve user/customer selection and serialized JSON or decoded rights maps. Validate the existing allowed-right keys, department value and membership behavior; keep ambiguous/mismatched customer rejection.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.get_account_rights` | `user` | TYP-0249 |
| `internal.get_customer_authority` | `customer` | TYP-0255 |
| `internal.save_customer_authority` | `approvers`, `customer`, `enabled` | TYP-0480, TYP-0481, TYP-0482 |
| `internal.set_account_rights` | `rights`, `user` | TYP-0520, TYP-0521 |

<a id="api-typing-billing"></a>
## Billing and accounting operations

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Inventory identifiers, serialized include/dimension/scope collections, numeric amounts/discounts, dates and booleans. Preserve existing numeric-string behavior and native accounting, locking and state validation.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.approve_billing_run` | `name` | TYP-0024 |
| `internal.billing_credit_preview` | `against`, `contract`, `include`, `period_end`, `period_start`, `scope` | TYP-0060, TYP-0061, TYP-0062, TYP-0063, TYP-0064, TYP-0065 |
| `internal.billing_operation_accounting` | `contract` | TYP-0066 |
| `internal.billing_operation_context` | `against`, `contract`, `kind`, `period_end`, `period_start` | TYP-0067, TYP-0068, TYP-0069, TYP-0070, TYP-0071 |
| `internal.billing_operation_services` | `against`, `contract`, `kind`, `period_end`, `period_start`, `scope` | TYP-0072, TYP-0073, TYP-0074, TYP-0075, TYP-0076, TYP-0077 |
| `internal.billing_period_status` | `contract`, `period_end`, `period_start` | TYP-0078, TYP-0079, TYP-0080 |
| `internal.billing_run_view` | `name` | TYP-0081 |
| `internal.billing_workspace` | `page`, `page_length`, `search`, `status`, `tab` | TYP-0082, TYP-0083, TYP-0084, TYP-0085, TYP-0086 |
| `internal.cancel_billing_run` | `name`, `reason` | TYP-0088, TYP-0089 |
| `internal.create_billing_operation` | `against`, `contract`, `dimensions`, `discount_percent`, `draft_invoice`, `exchange_rate`, `expected_total`, `include`, `kind`, `period_end`, `period_start`, `reason`, `scope` | TYP-0127, TYP-0128, TYP-0129, TYP-0130, TYP-0131, TYP-0132, TYP-0133, TYP-0134, TYP-0135, TYP-0136, TYP-0137, TYP-0138, TYP-0139 |
| `internal.create_cost_center` | `cost_center_name` | TYP-0148 |
| `internal.discard_billing_invoice` | `name` | TYP-0181 |
| `internal.download_billing_breakdown` | `name` | TYP-0182 |
| `internal.download_billing_invoice` | `name` | TYP-0183 |
| `internal.finalise_billing_run` | `dimensions`, `exchange_rate`, `name` | TYP-0242, TYP-0243, TYP-0244 |
| `internal.get_billing_invoice` | `name` | TYP-0250 |
| `internal.get_coverage_evidence` | `customer`, `period_end`, `period_start` | TYP-0252, TYP-0253, TYP-0254 |
| `internal.get_exchange_preview` | `name` | TYP-0264 |
| `internal.get_invoice_recipients` | `name` | TYP-0265 |
| `internal.get_sales_invoice_detail` | `name` | TYP-0285 |
| `internal.invoice_billing_run` | `dimensions`, `exchange_rate`, `name` | TYP-0303, TYP-0304, TYP-0305 |
| `internal.preview_past_coverage` | `contract`, `invoice_date`, `period_end`, `period_start` | TYP-0395, TYP-0396, TYP-0397, TYP-0398 |
| `internal.reconcile_billing_run` | `apply`, `name` | TYP-0404, TYP-0405 |
| `internal.record_past_coverage` | `attested`, `contract`, `invoice_date`, `period_end`, `period_start`, `sales_invoice`, `statement` | TYP-0406, TYP-0407, TYP-0408, TYP-0409, TYP-0410, TYP-0411, TYP-0412 |
| `internal.remove_from_billing_run` | `name`, `service_assignment` | TYP-0421, TYP-0422 |
| `internal.reopen_billing_run` | `name` | TYP-0427 |
| `internal.resolve_billing_dispute` | `name`, `note` | TYP-0435, TYP-0436 |
| `internal.revalidate_billing_run` | `name` | TYP-0459 |
| `internal.set_billing_line_discount` | `discount_percent`, `name`, `service_assignment` | TYP-0522, TYP-0523, TYP-0524 |
| `internal.submit_invoice_billing_run` | `name`, `notify`, `recipients` | TYP-0549, TYP-0550, TYP-0551 |

<a id="api-typing-catalogue"></a>
## Service catalogue and item administration

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Inventory item identifiers, scope selectors, names/descriptions, setup flags and serialized seen/selections maps; preserve guarded item changes and GET numeric-string pagination.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.audit_item_integrity` | `limit`, `since`, `until` | TYP-0057, TYP-0058, TYP-0059 |
| `internal.create_msp_service` | `description`, `invoice_label`, `item_code`, `item_name`, `scope` | TYP-0164, TYP-0165, TYP-0166, TYP-0167, TYP-0168 |
| `internal.enable_item_for_msp` | `add_month_uom`, `allow_sales`, `description`, `enable_item`, `fix_month_factor`, `invoice_label`, `item`, `item_name`, `scope`, `seen` | TYP-0184, TYP-0185, TYP-0186, TYP-0187, TYP-0188, TYP-0189, TYP-0190, TYP-0191, TYP-0192, TYP-0193 |
| `internal.get_item_msp_compatibility` | `item` | TYP-0266 |
| `internal.get_service` | `name` | TYP-0288 |
| `internal.list_services` | `scope`, `search`, `status` | TYP-0350, TYP-0351, TYP-0352 |
| `internal.remove_service_from_msp` | `effective_date`, `item`, `mode`, `reason` | TYP-0423, TYP-0424, TYP-0425, TYP-0426 |
| `internal.restore_item_state` | `selections` | TYP-0450 |
| `internal.search_catalogue_items` | `page_length`, `search`, `start` | TYP-0514, TYP-0515, TYP-0516 |

<a id="api-typing-contracts"></a>
## Contracts and contract rates

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Inventory serialized profiles/services, names, dates, quantities/rates/discounts and flags. Preserve native currency precision, existing defaults and access decisions.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.delete_contract_rate` | `name` | TYP-0171 |
| `internal.get_contract` | `customer` | TYP-0251 |
| `internal.get_msp_contract` | `name` | TYP-0267 |
| `internal.get_msp_contract_options` | `customer` | TYP-0268 |
| `internal.list_contract_rates` | `customer`, `service_item` | TYP-0312, TYP-0313 |
| `internal.list_msp_contracts` | `billable_only`, `customer`, `status` | TYP-0333, TYP-0334, TYP-0335 |
| `internal.save_contract` | `customer`, `profile`, `services` | TYP-0469, TYP-0470, TYP-0471 |
| `internal.save_contract_rate` | `customer`, `discount_percent`, `name`, `note`, `rate`, `service_item`, `valid_from`, `valid_upto` | TYP-0472, TYP-0473, TYP-0474, TYP-0475, TYP-0476, TYP-0477, TYP-0478, TYP-0479 |
| `internal.save_msp_contract` | `contract`, `name`, `services` | TYP-0492, TYP-0493, TYP-0494 |
| `internal.set_msp_contract_status` | `name`, `status` | TYP-0527, TYP-0528 |
| `internal.set_service_eligibility` | `customer`, `is_eligible`, `service_item` | TYP-0537, TYP-0538, TYP-0539 |

<a id="api-typing-customers"></a>
## Internal customers and contacts

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Preserve customer/contact identifiers and serialized/decoded profile/address inputs, numeric service amounts and optional/default values; retain customer and commercial-access checks.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.add_customer_billing_contact` | `customer`, `email`, `full_name` | TYP-0007, TYP-0008, TYP-0009 |
| `internal.assign_customer_service` | `agreed_rate`, `customer`, `effective_date`, `notes`, `quantity`, `rate_override_reason`, `service_item`, `source_request` | TYP-0025, TYP-0026, TYP-0027, TYP-0028, TYP-0029, TYP-0030, TYP-0031, TYP-0032 |
| `internal.change_customer_service` | `action`, `agreed_rate`, `assignment`, `confirm_billed`, `effective_date`, `notes`, `quantity`, `rate_override_reason`, `service_item`, `source_request` | TYP-0094, TYP-0095, TYP-0096, TYP-0097, TYP-0098, TYP-0099, TYP-0100, TYP-0101, TYP-0102, TYP-0103 |
| `internal.create_customer` | `address`, `customer_name`, `details` | TYP-0149, TYP-0150, TYP-0151 |
| `internal.customer_service_availability` | `customer` | TYP-0169 |
| `internal.get_customer_details` | `customer` | TYP-0256 |
| `internal.list_customer_contacts` | `customer` | TYP-0314 |
| `internal.list_customers` | `search` | TYP-0320 |
| `internal.save_customer_details` | `address`, `contact`, `customer`, `details` | TYP-0483, TYP-0484, TYP-0485, TYP-0486 |
| `internal.set_customer_billing_contact` | `contact`, `customer` | TYP-0525, TYP-0526 |

<a id="api-typing-departments"></a>
## Department administration

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Preserve department/customer names and numeric/string flags, with existing staff authorization and ownership validation.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.delete_department` | `name` | TYP-0172 |
| `internal.disable_department` | `name` | TYP-0180 |
| `internal.list_departments` | `customer`, `enabled_only` | TYP-0324, TYP-0325 |
| `internal.save_department` | `department`, `name` | TYP-0487, TYP-0488 |

<a id="api-typing-devices"></a>
## Internal devices and lifecycle

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Inventory device identifiers, dates, holder changes, interface collections and end-service flags; preserve existing list/filter wire values and lifecycle authorization.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.assign_device` | `client_user`, `device`, `effective_date`, `note` | TYP-0033, TYP-0034, TYP-0035, TYP-0036 |
| `internal.assign_device_service` | `device`, `effective_date`, `notes`, `serial_number`, `service_item`, `source_request`, `username` | TYP-0037, TYP-0038, TYP-0039, TYP-0040, TYP-0041, TYP-0042, TYP-0043 |
| `internal.change_device_status` | `action`, `assigned_client_user`, `device`, `effective_date`, `end_services`, `notes`, `status` | TYP-0104, TYP-0105, TYP-0106, TYP-0107, TYP-0108, TYP-0109, TYP-0110 |
| `internal.create_managed_device` | `assigned_client_user`, `assigned_date`, `customer`, `device_type`, `hostname`, `interfaces`, `manufacturer`, `model`, `operating_system`, `remarks`, `serial_number`, `source_request` | TYP-0152, TYP-0153, TYP-0154, TYP-0155, TYP-0156, TYP-0157, TYP-0158, TYP-0159, TYP-0160, TYP-0161, TYP-0162, TYP-0163 |
| `internal.delete_device` | `device` | TYP-0173 |
| `internal.find_device_hostname` | `customer`, `hostname` | TYP-0245, TYP-0246 |
| `internal.find_device_serial` | `exclude`, `serial_number` | TYP-0247, TYP-0248 |
| `internal.get_device` | `device` | TYP-0257 |
| `internal.get_device_context` | `device` | TYP-0258 |
| `internal.get_device_stats` | `coverage`, `customer`, `device_type`, `search`, `status` | TYP-0259, TYP-0260, TYP-0261, TYP-0262, TYP-0263 |
| `internal.hand_over_device` | `client_user`, `device`, `note`, `on_date` | TYP-0299, TYP-0300, TYP-0301, TYP-0302 |
| `internal.list_customer_devices` | `customer`, `exclude_holder` | TYP-0315, TYP-0316 |
| `internal.list_customer_users` | `customer` | TYP-0319 |
| `internal.list_devices` | `coverage`, `customer`, `device_type`, `page_length`, `search`, `start`, `status` | TYP-0326, TYP-0327, TYP-0328, TYP-0329, TYP-0330, TYP-0331, TYP-0332 |
| `internal.reinstate_device` | `client_user`, `device`, `effective_date`, `note` | TYP-0417, TYP-0418, TYP-0419, TYP-0420 |
| `internal.repossess_device` | `device`, `effective_date`, `note` | TYP-0428, TYP-0429, TYP-0430 |
| `internal.retire_device` | `device`, `effective_date`, `end_services`, `note` | TYP-0455, TYP-0456, TYP-0457, TYP-0458 |
| `internal.transfer_device` | `client_user`, `device`, `effective_date`, `note` | TYP-0558, TYP-0559, TYP-0560, TYP-0561 |
| `internal.update_managed_device` | `assigned_date`, `device`, `device_type`, `hostname`, `interfaces`, `manufacturer`, `model`, `operating_system`, `remarks`, `serial_number` | TYP-0569, TYP-0570, TYP-0571, TYP-0572, TYP-0573, TYP-0574, TYP-0575, TYP-0576, TYP-0577, TYP-0578 |

<a id="api-typing-exports"></a>
## Internal and portal exports

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Inventory filter fields and serialized selected/service column collections; preserve GET string transport, row visibility and existing export column allowlists.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.export_devices` | `columns`, `coverage`, `customer`, `device_type`, `search`, `service_columns`, `status` | TYP-0216, TYP-0217, TYP-0218, TYP-0219, TYP-0220, TYP-0221, TYP-0222 |
| `internal.export_requests` | `columns`, `customer`, `priority`, `request_type`, `scope`, `search`, `status` | TYP-0223, TYP-0224, TYP-0225, TYP-0226, TYP-0227, TYP-0228, TYP-0229 |
| `internal.export_services` | `columns`, `scope`, `search`, `status` | TYP-0230, TYP-0231, TYP-0232, TYP-0233 |
| `internal.export_users` | `columns`, `coverage`, `customer`, `department`, `search`, `service`, `service_columns`, `status` | TYP-0234, TYP-0235, TYP-0236, TYP-0237, TYP-0238, TYP-0239, TYP-0240, TYP-0241 |
| `portal.export_client_users` | `columns`, `customer`, `search`, `service`, `service_columns`, `status` | TYP-0609, TYP-0610, TYP-0611, TYP-0612, TYP-0613, TYP-0614 |
| `portal.export_devices` | `columns`, `coverage`, `customer`, `search`, `service`, `service_columns`, `status` | TYP-0615, TYP-0616, TYP-0617, TYP-0618, TYP-0619, TYP-0620, TYP-0621 |

<a id="api-typing-invoice-email"></a>
## Invoice email delivery

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Preserve legacy recipients as delimited/JSON strings or decoded lists, existing request-id semantics and optional values. Keep invoice authorization/scope, current reviewed To/CC contracts, address validation and idempotency behavior.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.get_sales_invoice_email_history` | `name` | TYP-0286 |
| `internal.get_sales_invoice_email_recipients` | `name` | TYP-0287 |
| `internal.send_sales_invoice_email` | `name`, `recipients`, `request_id` | TYP-0517, TYP-0518, TYP-0519 |

<a id="api-typing-notifications"></a>
## Notification administration

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Inventory rule/template identifiers, locales, revision counters, serialized changes/policies, text/HTML and recipient/source selectors. Preserve protected-recipient restrictions, revision conflicts and preview/send authorization.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.notification_delivery_history` | `business_name`, `page`, `page_length`, `rule_key`, `search`, `status` | TYP-0365, TYP-0366, TYP-0367, TYP-0368, TYP-0369, TYP-0370 |
| `internal.notification_dispatch_evidence` | `dispatch` | TYP-0371 |
| `internal.notification_rule_detail` | `rule_key` | TYP-0372 |
| `internal.notification_rule_eligibility` | `page`, `page_length`, `rule_key` | TYP-0373, TYP-0374, TYP-0375 |
| `internal.notification_rule_recipient_policies` | `rule_key` | TYP-0376 |
| `internal.notification_settings_overview` | `category`, `enabled`, `kind`, `page`, `page_length`, `search` | TYP-0377, TYP-0378, TYP-0379, TYP-0380, TYP-0381, TYP-0382 |
| `internal.notification_template_detail` | `locale`, `template_name` | TYP-0383, TYP-0384 |
| `internal.notification_template_history` | `locale`, `template_name` | TYP-0385, TYP-0386 |
| `internal.notification_template_preview` | `locale`, `source`, `template_name` | TYP-0387, TYP-0388, TYP-0389 |
| `internal.preview_notification_rule` | `rule_key` | TYP-0394 |
| `internal.publish_notification_template` | `change_note`, `draft_revision`, `locale`, `template_name` | TYP-0399, TYP-0400, TYP-0401, TYP-0402 |
| `internal.resolve_notification_dispatch` | `decision`, `dispatch`, `email_queue`, `note` | TYP-0437, TYP-0438, TYP-0439, TYP-0440 |
| `internal.restore_notification_template` | `draft_revision`, `locale`, `revision_number`, `template_name` | TYP-0451, TYP-0452, TYP-0453, TYP-0454 |
| `internal.save_notification_rule` | `changes`, `expected_revision`, `rule_key` | TYP-0495, TYP-0496, TYP-0497 |
| `internal.save_notification_rule_recipient_policies` | `expected_revision`, `policies`, `rule_key` | TYP-0498, TYP-0499, TYP-0500 |
| `internal.save_notification_template_draft` | `draft_revision`, `html`, `locale`, `subject`, `template_name`, `text` | TYP-0501, TYP-0502, TYP-0503, TYP-0504, TYP-0505, TYP-0506 |
| `internal.test_notification_rule` | `recipient`, `rule_key` | TYP-0552, TYP-0553 |
| `internal.test_notification_template` | `locale`, `recipient`, `source`, `template_name` | TYP-0554, TYP-0555, TYP-0556, TYP-0557 |

<a id="api-typing-people"></a>
## Internal people and services

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Inventory identifiers, dates, numeric quantities, boolean-like flags and serialized interface/assignment objects; preserve default values and service-level lifecycle constraints.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.add_user_device` | `assigned_date`, `client_user`, `device_type`, `hostname`, `interfaces`, `manufacturer`, `model`, `operating_system`, `remarks`, `serial_number`, `source_request` | TYP-0013, TYP-0014, TYP-0015, TYP-0016, TYP-0017, TYP-0018, TYP-0019, TYP-0020, TYP-0021, TYP-0022, TYP-0023 |
| `internal.assign_user_service` | `client_user`, `device_mode`, `device_type`, `effective_date`, `hostname`, `interfaces`, `managed_device`, `notes`, `serial_number`, `service_item`, `source_request`, `target_scope`, `username` | TYP-0044, TYP-0045, TYP-0046, TYP-0047, TYP-0048, TYP-0049, TYP-0050, TYP-0051, TYP-0052, TYP-0053, TYP-0054, TYP-0055, TYP-0056 |
| `internal.change_user_service` | `action`, `assignment`, `confirm_billed`, `effective_date`, `notes`, `quantity`, `service_item`, `source_request` | TYP-0111, TYP-0112, TYP-0113, TYP-0114, TYP-0115, TYP-0116, TYP-0117, TYP-0118 |
| `internal.create_client_user` | `customer`, `department`, `email`, `full_name`, `remarks`, `source_request`, `start_date`, `username` | TYP-0140, TYP-0141, TYP-0142, TYP-0143, TYP-0144, TYP-0145, TYP-0146, TYP-0147 |
| `internal.delete_client_user` | `name` | TYP-0170 |
| `internal.disable_client_user` | `effective_date`, `end_services`, `name`, `reason` | TYP-0176, TYP-0177, TYP-0178, TYP-0179 |
| `internal.get_user` | `name` | TYP-0290 |
| `internal.get_user_history` | `limit`, `name` | TYP-0291, TYP-0292 |
| `internal.get_user_stats` | `coverage`, `customer`, `department`, `search`, `service`, `status` | TYP-0293, TYP-0294, TYP-0295, TYP-0296, TYP-0297, TYP-0298 |
| `internal.list_users` | `coverage`, `customer`, `department`, `page_length`, `search`, `service`, `start`, `status` | TYP-0357, TYP-0358, TYP-0359, TYP-0360, TYP-0361, TYP-0362, TYP-0363, TYP-0364 |
| `internal.reactivate_client_user` | `name` | TYP-0403 |
| `internal.stop_all_client_user_services` | `effective_date`, `name`, `notes`, `source_request` | TYP-0545, TYP-0546, TYP-0547, TYP-0548 |
| `internal.update_client_user` | `department`, `email`, `full_name`, `name`, `remarks`, `start_date`, `username` | TYP-0562, TYP-0563, TYP-0564, TYP-0565, TYP-0566, TYP-0567, TYP-0568 |

<a id="api-typing-portal-billing"></a>
## Portal billing

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Define invoice/run/customer identifiers and dispute reasons; retain document/customer visibility and billing-state checks.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `portal.dispute_invoice` | `name`, `reason` | TYP-0597, TYP-0598 |
| `portal.download_breakdown` | `name` | TYP-0599 |
| `portal.download_invoice` | `name` | TYP-0600 |
| `portal.get_billing_detail` | `name` | TYP-0622 |
| `portal.list_billing` | `customer` | TYP-0652 |

<a id="api-typing-portal-builder"></a>
## Portal request builder and scope

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Inventory customer/person/device selection and serialized/decoded operation/scope collections; preserve customer membership, requested-device visibility and optional values.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `portal.evaluate_request_operations` | `action_groups`, `customer`, `request`, `requested_devices`, `subject_keys`, `subjects` | TYP-0601, TYP-0602, TYP-0603, TYP-0604, TYP-0605, TYP-0606 |
| `portal.evaluate_request_scope` | `customer`, `subjects` | TYP-0607, TYP-0608 |
| `portal.get_company_selection` | `customer` | TYP-0623 |
| `portal.get_department_selection` | `customer`, `department` | TYP-0624, TYP-0625 |
| `portal.get_new_person_context` | `customer` | TYP-0628 |
| `portal.get_request_subject_context` | `client_user` | TYP-0641 |
| `portal.get_request_submission_context` | `customer` | TYP-0642 |
| `portal.search_request_users` | `customer`, `limit`, `search` | TYP-0732, TYP-0733, TYP-0734 |

<a id="api-typing-portal-devices"></a>
## Portal devices

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Define device identifiers and filter/pagination wire values, preserving numeric strings and customer visibility.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `portal.get_device_detail` | `device` | TYP-0626 |
| `portal.list_device_choices` | `customer` | TYP-0661 |
| `portal.list_devices` | `coverage`, `customer`, `page_length`, `search`, `service`, `start`, `status` | TYP-0662, TYP-0663, TYP-0664, TYP-0665, TYP-0666, TYP-0667, TYP-0668 |
| `portal.list_selectable_devices` | `customer`, `limit`, `search` | TYP-0683, TYP-0684, TYP-0685 |

<a id="api-typing-portal-overview"></a>
## Portal overview and activity

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Define customer/KPI identifiers, filters and numeric-string limits without changing customer membership or visibility.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `portal.get_portal_filter_options` | `customer` | TYP-0629 |
| `portal.get_recent_activity` | `customer`, `limit` | TYP-0630, TYP-0631 |
| `portal.get_report_filter_options` | `customer` | TYP-0632 |
| `portal.get_summary` | `customer` | TYP-0648 |
| `portal.list_kpi_rows` | `customer`, `kpi`, `page_length`, `start` | TYP-0669, TYP-0670, TYP-0671, TYP-0672 |

<a id="api-typing-portal-people"></a>
## Portal people

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Define identifiers and filter/pagination wire values, preserving numeric strings and customer visibility.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `portal.get_user_detail` | `client_user` | TYP-0649 |
| `portal.get_user_history` | `client_user`, `limit` | TYP-0650, TYP-0651 |
| `portal.list_client_users` | `customer`, `page_length`, `search`, `service`, `start`, `status` | TYP-0654, TYP-0655, TYP-0656, TYP-0657, TYP-0658, TYP-0659 |
| `portal.list_departments` | `customer` | TYP-0660 |
| `portal.list_selectable_client_users` | `customer`, `limit`, `search` | TYP-0680, TYP-0681, TYP-0682 |
| `portal.list_user_choices` | `customer` | TYP-0703 |

<a id="api-typing-portal-requests"></a>
## Portal request lifecycle

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Inventory JSON-string and decoded subjects, lines, requested devices and action groups plus dates/text/defaults; preserve requester/customer scope, own-draft privacy and lifecycle authorization.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `portal.approve_request` | `name`, `reason` | TYP-0584, TYP-0585 |
| `portal.create_request` | `action_groups`, `customer`, `details`, `lines`, `name`, `priority`, `request_type`, `requested_date`, `requested_devices`, `subjects` | TYP-0586, TYP-0587, TYP-0588, TYP-0589, TYP-0590, TYP-0591, TYP-0592, TYP-0593, TYP-0594, TYP-0595 |
| `portal.discard_request_draft` | `name` | TYP-0596 |
| `portal.get_my_approval_rights` | `customer` | TYP-0627 |
| `portal.get_request` | `name` | TYP-0633 |
| `portal.get_request_filter_options` | `customer` | TYP-0637 |
| `portal.list_requests` | `customer`, `page_length`, `priority`, `request_type`, `search`, `start`, `status` | TYP-0673, TYP-0674, TYP-0675, TYP-0676, TYP-0677, TYP-0678, TYP-0679 |
| `portal.reject_request` | `name`, `reason` | TYP-0720, TYP-0721 |
| `portal.save_request_draft` | `action_groups`, `customer`, `details`, `lines`, `name`, `priority`, `request_type`, `requested_date`, `requested_devices`, `subjects` | TYP-0722, TYP-0723, TYP-0724, TYP-0725, TYP-0726, TYP-0727, TYP-0728, TYP-0729, TYP-0730, TYP-0731 |
| `portal.update_request` | `action_groups`, `customer`, `details`, `lines`, `name`, `priority`, `request_type`, `requested_date`, `requested_devices`, `subjects` | TYP-0735, TYP-0736, TYP-0737, TYP-0738, TYP-0739, TYP-0740, TYP-0741, TYP-0742, TYP-0743, TYP-0744 |

<a id="api-typing-portal-services"></a>
## Portal service portfolio

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Inventory service/person/device identifiers, filters, dates and pagination; preserve customer visibility and existing numeric-string defaults.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `portal.get_service_portfolio` | `customer` | TYP-0643 |
| `portal.get_service_state` | `client_user`, `customer`, `managed_device`, `service_item` | TYP-0644, TYP-0645, TYP-0646, TYP-0647 |
| `portal.list_catalogue` | `customer` | TYP-0653 |
| `portal.list_service_assignments` | `client_user`, `customer`, `page_length`, `search`, `start`, `status` | TYP-0686, TYP-0687, TYP-0688, TYP-0689, TYP-0690, TYP-0691 |
| `portal.list_service_rows` | `customer`, `department`, `last_billed_after`, `last_billed_before`, `page_length`, `search`, `service_item`, `start`, `status`, `user_status` | TYP-0692, TYP-0693, TYP-0694, TYP-0695, TYP-0696, TYP-0697, TYP-0698, TYP-0699, TYP-0700, TYP-0701 |
| `portal.list_subscribed_services` | `customer` | TYP-0702 |
| `portal.list_users_with_services` | `customer`, `page_length`, `search`, `start`, `status` | TYP-0704, TYP-0705, TYP-0706, TYP-0707, TYP-0708 |

<a id="api-typing-request-comments"></a>
## Request comments

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Preserve comment text, cursor/limit defaults, idempotency keys and JSON-string or decoded mention lists for both internal and portal clients; reject invalid nested shapes with stable application errors.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.get_request_comments` | `before`, `limit`, `request` | TYP-0270, TYP-0271, TYP-0272 |
| `internal.get_request_mentionable` | `request`, `search` | TYP-0274, TYP-0275 |
| `internal.post_request_comment` | `body`, `idempotency_key`, `mentions`, `request` | TYP-0390, TYP-0391, TYP-0392, TYP-0393 |
| `portal.get_request_comments` | `before`, `limit`, `request` | TYP-0634, TYP-0635, TYP-0636 |
| `portal.get_request_mentionable` | `request`, `search` | TYP-0638, TYP-0639 |
| `portal.post_request_comment` | `body`, `idempotency_key`, `mentions`, `request` | TYP-0709, TYP-0710, TYP-0711, TYP-0712 |

<a id="api-typing-request-execution"></a>
## Internal request execution

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Inventory execution arrays, serialized JSON work orders, identifier maps, dates and boolean-like flags. Preserve existing parsing and all role, ownership and transition checks.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.build_request_execution_plan` | `name` | TYP-0087 |
| `internal.cancel_requested_client_user` | `name`, `reason` | TYP-0090, TYP-0091 |
| `internal.cancel_requested_device` | `name`, `reason` | TYP-0092, TYP-0093 |
| `internal.complete_request` | `name` | TYP-0119 |
| `internal.execute_device_operation` | `customer_note`, `effective_date`, `execution_holder`, `notes`, `override_reason`, `work_order` | TYP-0194, TYP-0195, TYP-0196, TYP-0197, TYP-0198, TYP-0199 |
| `internal.execute_service_action` | `action`, `confirm_billed`, `customer_note`, `effective_date`, `notes`, `operation_code`, `quantity`, `serial_number`, `service_item`, `username`, `work_order` | TYP-0200, TYP-0201, TYP-0202, TYP-0203, TYP-0204, TYP-0205, TYP-0206, TYP-0207, TYP-0208, TYP-0209, TYP-0210 |
| `internal.execute_service_actions` | `confirm_billed`, `effective_date`, `work_orders` | TYP-0211, TYP-0212, TYP-0213 |
| `internal.execute_work_orders` | `executions`, `request` | TYP-0214, TYP-0215 |
| `internal.get_request_execution_plan` | `name` | TYP-0273 |
| `internal.get_requested_client_user` | `name` | TYP-0283 |
| `internal.get_requested_device` | `name` | TYP-0284 |
| `internal.record_request_activity` | `detail`, `label`, `name`, `subject_key` | TYP-0413, TYP-0414, TYP-0415, TYP-0416 |
| `internal.resolve_requested_client_user` | `client_user`, `mode`, `name`, `values` | TYP-0441, TYP-0442, TYP-0443, TYP-0444 |
| `internal.resolve_requested_device` | `interfaces`, `managed_device`, `mode`, `name`, `values` | TYP-0445, TYP-0446, TYP-0447, TYP-0448, TYP-0449 |
| `internal.save_requested_client_user` | `name`, `values` | TYP-0508, TYP-0509 |
| `internal.save_requested_device` | `name`, `values` | TYP-0510, TYP-0511 |
| `internal.save_required_identifiers` | `request`, `values` | TYP-0512, TYP-0513 |
| `internal.settle_request_work_done_elsewhere` | `name` | TYP-0544 |
| `internal.verify_work_item` | `checklist`, `customer_note`, `notes`, `work_order` | TYP-0580, TYP-0581, TYP-0582, TYP-0583 |

<a id="api-typing-request-lifecycle"></a>
## Internal request lifecycle

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Define request identifiers, lifecycle actions, free text and line selectors; preserve optional/default values, role and state checks, and partial-closure behavior. Test list-valued line selectors separately from scalar names.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.get_request` | `name` | TYP-0269 |
| `internal.get_request_stats` | `customer`, `priority`, `request_type`, `scope`, `search`, `status` | TYP-0277, TYP-0278, TYP-0279, TYP-0280, TYP-0281, TYP-0282 |
| `internal.list_customer_requests` | `customer`, `limit` | TYP-0317, TYP-0318 |
| `internal.list_requests` | `customer`, `page_length`, `priority`, `request_type`, `scope`, `search`, `start`, `status` | TYP-0336, TYP-0337, TYP-0338, TYP-0339, TYP-0340, TYP-0341, TYP-0342, TYP-0343 |
| `internal.list_selectable_client_users` | `customer`, `limit`, `search` | TYP-0344, TYP-0345, TYP-0346 |
| `internal.list_selectable_devices` | `customer`, `limit`, `search` | TYP-0347, TYP-0348, TYP-0349 |
| `internal.run_request_action` | `action`, `name`, `reason` | TYP-0463, TYP-0464, TYP-0465 |
| `internal.set_request_line_status` | `idx`, `line_status`, `name`, `reason` | TYP-0529, TYP-0530, TYP-0531, TYP-0532 |
| `internal.set_request_line_statuses` | `idxs`, `line_status`, `name`, `reason` | TYP-0533, TYP-0534, TYP-0535, TYP-0536 |

<a id="api-typing-request-presentation"></a>
## Request presentation

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Preserve request identifiers and serialized/decoded draft-building payloads; retain portal/internal visibility filtering and optional values.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.get_request_presentation` | `name` | TYP-0276 |
| `portal.get_request_presentation` | `name` | TYP-0640 |
| `portal.preview_request` | `action_groups`, `customer`, `details`, `priority`, `requested_date`, `requested_devices`, `subjects` | TYP-0713, TYP-0714, TYP-0715, TYP-0716, TYP-0717, TYP-0718, TYP-0719 |

<a id="api-typing-service-availability"></a>
## Internal service availability

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Define client-user and managed-device identifiers; preserve omitted values and existing access/eligibility semantics.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.device_service_availability` | `managed_device` | TYP-0175 |
| `internal.user_service_availability` | `client_user` | TYP-0579 |

<a id="api-typing-settings-imports"></a>
## Settings and imports

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Inventory settings/mapping maps, file references and dry-run/fill-blanks flags; preserve JSON-string and decoded payloads, authorization and upload-access checks.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.describe_asset_file` | `file_url` | TYP-0174 |
| `internal.run_asset_import` | `dry_run`, `file_url`, `fill_blanks_only` | TYP-0460, TYP-0461, TYP-0462 |
| `internal.run_user_import` | `dry_run`, `file_url`, `fill_blanks_only` | TYP-0466, TYP-0467, TYP-0468 |
| `internal.save_import_mappings` | `customers`, `services` | TYP-0489, TYP-0490 |
| `internal.save_invoice_settings` | `settings` | TYP-0491 |
| `internal.save_portal_settings` | `settings` | TYP-0507 |

<a id="api-typing-team"></a>
## Team and account administration

Owner: **MSP maintainer**. Status: **Open migration; accepted debt until 2027-03-31**.

Define identities, role/kind selectors, enabled/send-email flags and serialized customer-reference collections while preserving current account-administration permission checks.

| Endpoint | Missing contracts | Finding IDs |
| --- | --- | --- |
| `internal.create_account` | `customer`, `email`, `first_name`, `kind`, `last_name`, `role`, `send_email` | TYP-0120, TYP-0121, TYP-0122, TYP-0123, TYP-0124, TYP-0125, TYP-0126 |
| `internal.get_team_member` | `email` | TYP-0289 |
| `internal.list_team` | `kind`, `role`, `search`, `status` | TYP-0353, TYP-0354, TYP-0355, TYP-0356 |
| `internal.resend_team_invitation` | `email` | TYP-0431 |
| `internal.resolve_account_access` | `customers`, `email`, `source` | TYP-0432, TYP-0433, TYP-0434 |
| `internal.set_team_enabled` | `email`, `enabled` | TYP-0540, TYP-0541 |
| `internal.set_team_role` | `email`, `role` | TYP-0542, TYP-0543 |


## SQL scope review

Owner: MSP maintainer. Reviewed: 2026-12-31. Re-review deadline: 2027-03-31.

The reviewed differential scan contains 73 SQL-format rule occurrences. Each has
its own path, qualified function, exact call ordinal, source context hash, review
reason, and original-base correspondence. Of these, 56 were rule occurrences at
the original base and 17 are introduced SQL-pattern occurrences. A former static
SQL or ORM operation becoming an f-string is recorded as introduced even when
the business operation already existed.

The retained constructions use application-owned SQL fragments, fixed identifier
registries or explicitly bounded selectors. Variable record names, customer
identities, search text, dates, and cursor values remain parameters. The dated
assignment expression uses literal aliases and an internally parsed site date.
These dispositions apply to the reviewed producers and callers, not to arbitrary
strings supplied to an internal helper. Changes to those dependencies require a
new review; changing only the line number must not transfer approval to another
call.

The previously missing DeviceService.get_device_context occurrence is included.
It obtains the customer from the retrieved device after the internal-staff guard,
builds request visibility through _history_scope/_list_conditions, and binds
customer/session values separately. Its former static customer-history query is
preserved as predecessor evidence. The new expression narrows private-request
visibility; the occurrence is not mislabeled inherited.

Remaining work is to retain meaningful native authorization/query tests and
reassess every changed fragment producer or caller. No entire SQL rule, file,
directory, or future occurrence is exempted by this review. Non-whitelisted
benchmark and migration helpers are accepted only within their recorded
development/migration call paths; no additional deployment safety guarantee is
implied.

## Public auth boundaries

Owner: MSP maintainer. Reviewed: 2026-12-31. Re-review deadline: 2027-03-31.

Seven guest-whitelisted endpoints are individually retained: credential entry,
login completion, reset request, session context, the caller's CSRF token, and
two-factor enrollment start/confirmation. Their review depends on the current
credential or server-issued pending-token checks, account identity derivation,
rate limits, session scoping, and enabled-account checks where applicable. Guest
bootstrap does not return another account's customer or role context, and the
CSRF reader accepts no target-session selector.

The reset endpoint deliberately distinguishes an unknown or disabled account,
as recorded in the existing AuthService product decision. This remains an
account-enumeration tradeoff, not a finding that the response is indistinguishable.
Accepting the intentional public endpoint does not silently change that policy
or certify all authentication behavior. New guest endpoints, broader identity
selectors, or changes to the dependent authentication/rate-limit code require
fresh review and remain outside these seven exact dispositions.

## Transaction boundaries

Owner: MSP maintainer. Reviewed: 2026-12-31. Re-review deadline: 2027-03-31.

Four reported manual commits are individually retained. The two billing commits
follow completion of their credit-run/native-credit operations. Their exact
terminal counterparts exist at the original base. They are not new commits
inserted inside ledger construction.

The two reported RequestCommentService._deliver commits are the false/uncertain
delivery and confirmed-delivery terminal boundaries. Current call ordinals 3/4
map semantically to original ordinals 1/2. The earlier added current ordinals 1/2
close a stale caller snapshot before the claim or release an already-notified
replay lock. They must not consume the terminal calls' baseline attribution just
because commit() ASTs are identical. Production callers persist business work
before entering delivery. Queue savepoint/receipt handling, including Unknown
outcomes, is part of the dependent reviewed context.

Native ledger integrity, rollback behavior, replay safety, and two-connection
delivery tests remain separate acceptance requirements. A source disposition
does not substitute for their results or authorize arbitrary new commits.

## Evidence limits

The supplied scanner run still reports 834 blocking differential findings:
750 typing findings and these 84 non-typing findings. This intermediate review
does not change that result. The complete scan reported 986 findings before
baseline subtraction. Earlier documents describing a 1,014-match full scan refer
to another snapshot and to AST attribution, not this executed differential run.

The real scanner JSON also retains one PartialParsing warning covering two inline
import-type expressions at frontend/src/lib/api/internal.ts lines 125-126. The
log's approximate parsed percentage is not proof of zero parsing errors. This
review grants no parsing-error exception; an equivalent syntax correction and a
fresh scan with no parser error remain required before claiming the gate passes.

The detailed non-typing evidence preserves both source identities: local commit
17130cca0129cd208d06c7790f9301a903102aa9 and scanned remote commit
8591129636b64ce64da1b99caa8fb4f98b5e238c share the root-verified tree
2e9a39f169149d06ebcf3e1b746b16bd76b06609. The original baseline remains
3dd2e89af419184168f556bb2673b8253c1602ac. No security certification or unreviewed
exception is asserted.
