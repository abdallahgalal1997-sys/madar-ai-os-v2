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
}
NEXT = {"auth": "operations", "operations": "review_owner_operations_and_reporting_journey"}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def verify_previous(path, report):
    prev = json.loads(path.read_text())
    assert prev["gate"] == "auth" and prev["status"] == "passed"
    assert prev["source_sha"] == SOURCE and prev["support_sha"] == report["support_sha"]
    assert prev["run_id"] == report["run_id"] and prev["attempt"] == report["attempt"]
    assert prev["preview_run_id"] == PREVIEW_RUN
    assert prev["production_approved"] is False and prev["next_action"] == "operations"
    assert prev["tests_run"] == len(GATES["auth"])
    assert prev["cases"] == [{"test": name, "status": "passed"} for name in GATES["auth"]]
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
        if args.gate == "operations":
            if args.previous is None:
                raise ValueError("Authentication gate receipt required")
            report["previous_receipt_sha256"] = verify_previous(args.previous, report)
        elif args.previous is not None:
            raise ValueError("Unexpected previous receipt")
        preflight()
        if args.gate == "operations" and os.environ.get("MADAR_BROWSER_TEST") != "1":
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
