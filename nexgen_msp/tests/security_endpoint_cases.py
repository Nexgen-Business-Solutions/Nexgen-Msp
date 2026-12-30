"""Reviewed endpoint mutation inventory shared by local and bench regressions."""

# Explicitly reviewed business mutations, including optional apply/dry-run calls.
MUTATIONS = {
    "auth": "pre_login complete_login request_password_reset",
    "two_factor": "start_two_factor_setup verify_two_factor_setup verify_two_factor reset_own_two_factor reset_two_factor",
    "core": "",
    "portal": "approve_request reject_request post_request_comment create_request update_request save_request_draft discard_request_draft dispute_invoice",
    "internal": """post_request_comment run_request_action set_request_line_status
        set_request_line_statuses build_request_execution_plan execute_device_operation
        execute_service_action execute_service_actions save_requested_client_user
        resolve_requested_client_user cancel_requested_client_user save_requested_device
        resolve_requested_device cancel_requested_device resolve_account_access restore_item_state
        settle_request_work_done_elsewhere record_request_activity verify_work_item complete_request
        delete_client_user assign_user_service change_user_service save_contract revalidate_billing_run
        remove_from_billing_run approve_billing_run cancel_billing_run reconcile_billing_run
        finalise_billing_run invoice_billing_run create_cost_center add_user_device create_client_user
        add_remark delete_device assign_device_service update_managed_device set_account_rights
        save_customer_authority hand_over_device change_device_status create_managed_device
        assign_device transfer_device repossess_device retire_device reinstate_device
        assign_customer_service change_customer_service enable_item_for_msp create_msp_service
        remove_service_from_msp save_contract_rate delete_contract_rate set_service_eligibility
        submit_invoice_billing_run create_billing_operation send_sales_invoice_email record_past_coverage
        save_msp_contract set_msp_contract_status discard_billing_invoice set_customer_billing_contact
        add_customer_billing_contact save_customer_details create_customer reopen_billing_run
        save_department disable_department delete_department create_account resend_team_invitation
        set_team_role set_team_enabled save_portal_settings save_import_mappings upload_user_list
        run_asset_import run_user_import save_invoice_settings resolve_billing_dispute update_client_user
        disable_client_user stop_all_client_user_services reactivate_client_user set_billing_line_discount
        execute_work_orders save_required_identifiers save_notification_rule test_notification_rule
        save_notification_rule_recipient_policies save_notification_template_draft
        publish_notification_template restore_notification_template test_notification_template
        resolve_notification_dispatch""",
}
MUTATIONS = {area: set(names.split()) for area, names in MUTATIONS.items()}

