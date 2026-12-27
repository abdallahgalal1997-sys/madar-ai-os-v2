"""Continue the accepted MADAR preview with strict, ordered staging journey evidence.
No product changes, provider requests, real data, or production approval.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from tools.run_staging_acceptance import EvidenceResult, acceptance_complete, preflight

SOURCE = "5bb217a6bd4cfa810dd8f7389ef848b8f430f1af"
PREVIEW = "002ebdf66facf92fd1987c7207fe5404b50fd262"
PREVIEW_RUN = 52175613058
HTTP = "test_postgres_http_staging."
GATES = {
    "auth": [
        HTTP + "PostgresHTTPGuardTests.test_exposure_and_runtime_are_rejected_before_database_initialization",
        HTTP + "PostgresHTTPTests.test_migrated_authentication_reads_and_tenant_scope",
        HTTP + "PostgresHTTPTests.test_bootstrap_respects_membership_representative_scope_and_profile",
        HTTP + "PostgresHTTPTests.test_workspace_read_projection_preserves_staff_scope_and_rejects_privilege_drift",
        HTTP + "PostgresHTTPTests.test_dedicated_authentication_role_serializes_revocation_and_denies_business_access",
        HTTP + "PostgresHTTPTests.test_published_access_changes_apply_before_replay",
    ],
    "operations": [
        HTTP + "PostgresHTTPTests.test_company_bound_sales_posts_and_reserves_alongside_scoped_receipts",
        HTTP + "PostgresHTTPTests.test_browser_sales_approval_delivery_and_customer_statement",
        HTTP + "PostgresStockTransferTests.test_company_bound_transfer_concurrency_partial_receive_recover_and_return",
        HTTP + "PostgresCustodyReturnTests.test_custody_return_to_representative_and_main_with_reconciliation",
        HTTP + "PostgresProcurementTests.test_purchase_concurrent_receive_and_late_rollback",
        HTTP + "PostgresProcurementTests.test_browser_supplier_purchase_receipt_invoice_statement",
        HTTP + "PostgresFinanceTests.test_finance_concurrency_wallet_receipt_rollback_and_isolation",
        HTTP + "PostgresFinanceTests.test_browser_rep_handover_and_office_wallet_cash_count",
    ],
    "owner": [
        HTTP + "PostgresFinanceTests.test_accounting_reports_ledger_chart_and_receivables",
        HTTP + "PostgresFinanceTests.test_browser_chart_trial_ledger_reconciliation",
        HTTP + "PostgresAccountingSnapshotTests.test_migrated_financial_reports_match_sqlite",
        HTTP + "PostgresProcurementSnapshotTests.test_migrated_supplier_reports_match_and_continue",
        HTTP + "PostgresInventoryCountTests.test_stock_reconciliation_matches_legacy_and_detects_drift",
        HTTP + "PostgresCatalogTests.test_import_preview_policy_replay_and_concurrency",
        HTTP + "PostgresCatalogTests.test_browser_customer_and_product_management",
        HTTP + "PostgresOpeningTests.test_opening_and_correction_balance_reports_and_scope",
        "preview.owner_journey.OwnerJourney.test_collection_to_owner_reporting_in_one_runtime",
    ],
    "commerce": [
        "test_postgres_commerce_identity.CommerceIdentityTests.test_browser_registration_review_and_order",
        "test_postgres_public_commerce.ScopedCommerceTests.test_public_database_role_cannot_read_private_data_or_other_customer_history",
        "test_postgres_public_mutations.ScopedMutationTests.test_scoped_last_stock_replay_price_and_role_denial",
        "test_postgres_public_mutations.ScopedMutationTests.test_admission_without_execution_and_revocation",
        "test_postgres_public_mutations.ScopedMutationTests.test_atomic_rollback_after_command_and_successful_replay",
        "test_postgres_public_mutations.ScopedMutationTests.test_owner_role_denials_and_offer_publication",
        "test_postgres_public_mutations.ScopedMutationFinanceTests.test_reviewed_commission_cash_payout_and_return_recovery",
    ],
    "field": [
        "test_postgres_field_runtime.FieldRuntimeTests.test_plan_visit_target_and_followup_cycle",
        "test_postgres_field_runtime.FieldRuntimeTests.test_prospect_conversion_and_location_link",
        "test_postgres_field_runtime.FieldRuntimeTests.test_notification_assignment_plan_and_read_scope",
        "test_postgres_field_runtime.FieldRuntimeTests.test_browser_field",
        "test_postgres_field_runtime.FieldRuntimeTests.test_today_reporting_and_performance",
        "test_postgres_field_runtime.FieldRuntimeTests.test_master_automation_drain_and_scope",
        "test_postgres_field_runtime.FieldRuntimeTests.test_tracking_device_session_events_scope_and_recovery",
        "test_postgres_field_runtime.FieldRuntimeTests.test_live_browser_reconnect_preserves_unsaved_form_and_access",
        "test_postgres_mobile_business.MobileBusinessTests.test_mobile_scope_replay_conflicts_and_reconnect",
        "test_postgres_mobile_business.MobileBusinessTests.test_verified_offline_visit_dependency_and_scope",
        "test_postgres_native_push.NativePushTests.test_registration_recipient_retry_ack_rotation_revoke_and_restore",
        "test_postgres_native_push.NativePushTests.test_automatic_worker_and_explicit_pilot_gate",
    ],
    "recovery": [
        "test_postgres_cutover_rehearsal.CutoverPostgreSQLTests.test_integrated_migrate_repeat_restore_verify_and_application_scope",
        "test_postgres_cutover_rehearsal.CutoverPostgreSQLTests.test_read_only_verify_rejects_origin_and_drift",
        "test_postgres_recovery.PostgreSQLRecoveryTests.test_matching_recovery_on_new_cluster_preserves_data_and_identity",
        "test_postgres_recovery.PostgreSQLRecoveryTests.test_activation_uses_target_logins_and_enforces_row_policies",
        "test_postgres_recovery.PostgreSQLRecoveryTests.test_rejected_role_rolls_back_entire_activation_then_retry_works",
        "test_postgres_recovery.PostgreSQLRecoveryTests.test_sql_failure_inside_native_restore_rolls_back_and_allows_retry",
        HTTP + "PostgresOpeningRecoveryTests.test_c14_upgrade_preserves_history_and_restore",
    ],
}
NEXT = {"auth": "operations", "operations": "review_owner_operations_and_reporting_journey",
        "owner": "commerce", "commerce": "review_B2B_and_field_runtime_gaps",
        "field": "recovery", "recovery": "review_remaining_B2B_device_and_production_blockers"}
OPERATIONS_RUN = "52180376214"
OPERATIONS_SUPPORT = "84eb90b042ba8db283a6f5b2de710cb1dbc07f87"
OPERATIONS_RECEIPT = "11e4ffc1eca777f22bc43e82f65c9963c6ffdefabbb64681a0420e0285131d9f"
COMMERCE_RUN = "52181591572"
COMMERCE_SUPPORT = "8b6ab38f611bd99b1e00c284f7a667225336716a"
COMMERCE_RECEIPT = "cf381cff9636353702cc31d517ecddbd842e8de2b3ff78226bccd77d815b2d3c"

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def verify_previous(path, report):
    prev = json.loads(path.read_text())
    identity = {"operations": "auth", "owner": "operations", "commerce": "owner",
                "field": "commerce", "recovery": "field"}[report["gate"]]
    assert prev["gate"] == identity and prev["status"] == "passed"
    assert prev["source_sha"] == SOURCE and prev["preview_sha"] == PREVIEW
    if identity == "operations":
        assert prev["support_sha"] == OPERATIONS_SUPPORT and prev["run_id"] == OPERATIONS_RUN
        assert digest(path) == OPERATIONS_RECEIPT
    elif identity == "commerce":
        assert prev["support_sha"] == COMMERCE_SUPPORT and prev["run_id"] == COMMERCE_RUN
        assert digest(path) == COMMERCE_RECEIPT
    else:
        assert prev["support_sha"] == report["support_sha"]
        assert prev["run_id"] == report["run_id"] and prev["attempt"] == report["attempt"]
    assert prev["preview_run_id"] == PREVIEW_RUN
    assert prev["production_approved"] is False and prev["next_action"] == NEXT[identity]
    assert prev["tests_run"] == len(GATES[identity])
    assert prev["failed"] == prev["errors"] == prev["skipped"] == 0
    assert prev["expected_test_ids"] == GATES[identity]
    assert prev["cases"] == [{"test": name, "status": "passed"} for name in GATES[identity]]
    return digest(path)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("gate", choices=GATES)
    p.add_argument("--previous", type=Path)
    p.add_argument("--report", type=Path, required=True)
    args = p.parse_args()
    run = os.environ.get("GITHUB_RUN_ID")
    sha = os.environ.get("GITHUB_SHA")
    attempt = os.environ.get("GITHUB_RUN_ATTEMPT")
    report = dict(schema=1, gate=args.gate, source_sha=SOURCE, preview_sha=PREVIEW,
                  preview_run_id=PREVIEW_RUN, support_sha=sha, run_id=run, attempt=attempt,
                  production_approved=False, environment="disposable_PostgreSQL_staging",
                  openrouter_calls=0, status="blocked", next_action="inspect_evidence",
                  expected_test_ids=GATES[args.gate], cases=[])
    code = 1
    try:
        if not run or not sha or not attempt:
            raise ValueError("GitHub run identity required")
        if args.gate != "auth":
            if args.previous is None:
                raise ValueError("Previous gate receipt required")
            report["previous_receipt_sha256"] = verify_previous(args.previous, report)
        elif args.previous is not None:
            raise ValueError("Unexpected previous receipt")
        preflight()
        if args.gate in ("operations", "owner", "commerce", "field") and os.environ.get("MADAR_BROWSER_TEST") != "1":
            raise ValueError("Browser acceptance required")
        suite = unittest.defaultTestLoader.loadTestsFromNames(GATES[args.gate])
        if unittest.defaultTestLoader.errors or suite.countTestCases() != len(GATES[args.gate]):
            raise ValueError("Exact journey tests could not be loaded")
        result = unittest.TextTestRunner(verbosity=2, resultclass=EvidenceResult).run(suite)
        report.update(tests_run=result.testsRun, cases=result.cases, failed=len(result.failures),
                      errors=len(result.errors), skipped=len(result.skipped))
        if acceptance_complete(result, len(GATES[args.gate])) and result.cases == [
                {"test": name, "status": "passed"} for name in GATES[args.gate]]:
            report.update(status="passed", next_action=NEXT[args.gate])
            code = 0
        else:
            report["next_action"] = "review_exact_failure_for_existing_bounded_repair"
    except Exception as exc:
        report["blocker_type"] = type(exc).__name__
    finally:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n")
        print("MADAR_CLOSURE_GATE", json.dumps(report, sort_keys=True))
    return code

if __name__ == "__main__":
    raise SystemExit(main())
