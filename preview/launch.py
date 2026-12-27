"""Loopback-only disposable actual MADAR staging runtime; synthetic accounts only."""
import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

from test_postgres_http_staging import PostgresHTTPTests
from test_workflows import PASSWORD
from madar import postgres_auth, postgres_receipt_writer, postgres_sales_writer
from tools.run_staging_acceptance import preflight

SOURCE = "5bb217a6bd4cfa810dd8f7389ef848b8f430f1af"
ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "preview-evidence"

def private_file(case, name, content):
    path = case.database.parent / name
    path.touch(mode=0o600)
    path.write_text(json.dumps(content), encoding="utf-8")
    return path

def setup(case):
    preflight()
    case.setUp(procurement_staff=True)
    companies = (case.company, case.company_b.rsplit("/", 1)[-1])
    sales = {c: case.provision_company_writer(postgres_sales_writer.bind, c) for c in companies}
    receipts = {c: case.provision_company_writer(postgres_receipt_writer.bind, c) for c in companies}
    auth = case.provision_company_writer(lambda dsn, schema, login, _: postgres_auth.bind(dsn, schema, login), case.company)
    workspace, _ = case.workspace_readers()
    auth_path = private_file(case, "preview-auth.json", auth)
    sales_path = private_file(case, "preview-sales.json", sales)
    receipt_path = private_file(case, "preview-receipts.json", receipts)
    case.stop()
    case.start(auth_config=auth_path, workspace_read_config=workspace,
               sales_write_config=sales_path, receipt_write_config=receipt_path)
    assert case.server.server_address[0] == "127.0.0.1", "Preview must remain loopback-only"
    assert case.request("/readyz", api=False)[0] == {"status":"ready"}
    assert not case.database.exists()

def smoke(case):
    from playwright.sync_api import expect, sync_playwright
    EVIDENCE.mkdir(exist_ok=True)
    origin = f"http://127.0.0.1:{case.server.server_port}"
    owner, rep, accountant = (case.login(name) for name in ("direct", "rep", "procurement-accountant"))
    for session in (owner, rep, accountant):
        assert case.request("/me", session)[0]["companies"]
    case.request(case.company_a + "/customers", rep, status=404)
    case.request(case.company_b + "/products", owner, status=404)
    statement_path = case.receipt_path.removesuffix("/receipts") + "/statement"
    before = case.request(statement_path, owner)[0]["balance"]
    sale_path = case.company_a + "/sales-documents/orders"
    sale = {"customer":case.customer,"lines":[{"product":case.product,"qty":1,"expected_unit_price":4000}]}
    key = uuid4()
    order = case.request(sale_path, owner, data=sale, key=key)[0]
    assert order["status"] == "invoiced" and order["total"] == 4000
    assert case.request(sale_path, owner, data=sale, key=key)[0] == order
    receipt_key = uuid4()
    receipt = case.request(case.receipt_path, owner, data={"amount":2000}, key=receipt_key)[0]
    assert case.request(case.receipt_path, owner, data={"amount":2000}, key=receipt_key)[0] == receipt
    after = case.request(statement_path, owner)[0]["balance"]
    assert after == before + 4000 - 2000
    assert not case.database.exists()
    case.request("/logout", owner, data={})
    case.request("/me", owner, status=401)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--no-sandbox", "--no-proxy-server"])
        page = browser.new_page(viewport={"width":1440,"height":960})
        page.set_default_timeout(15000)
        page.goto(origin + "/")
        form = page.locator("form").filter(has=page.get_by_role("button", name="دخول", exact=True))
        form.locator("input[name=email]").fill("direct@example.test")
        form.locator("input[name=password]").fill(PASSWORD)
        with page.expect_response(lambda r: r.url.endswith("/api/v1/login") and r.request.method=="POST") as response:
            form.get_by_role("button", name="دخول", exact=True).click()
        assert response.value.ok
        expect(page.get_by_role("heading", name="طلب جديد", exact=True)).to_be_visible()
        page.screenshot(path=str(EVIDENCE / "owner-desktop.png"))
        browser.close()
    result={"source_sha":SOURCE,"ready":True,"postgres_disposable":True,
            "sqlite_runtime_file_created":False,"owner_rep_accountant_login":True,
            "tenant_denial":True,"sale_and_receipt_idempotent":True,
            "balance_change_minor_units":after-before,"browser_login":True,
            "production_approved":False,"scope":"synthetic operational smoke only"}
    (EVIDENCE/"smoke.json").write_text(json.dumps(result, indent=2)+"\n")
    print("MADAR_PREVIEW_SMOKE_PASSED",json.dumps(result))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--smoke",action="store_true")
    parser.add_argument("--serve",action="store_true")
    args=parser.parse_args()
    if args.smoke == args.serve:
        parser.error("Choose exactly one mode")
    case=PostgresHTTPTests()
    try:
        setup(case)
        if args.smoke: smoke(case)
        else:
            print(f"MADAR Preview: http://127.0.0.1:{case.server.server_port}/",flush=True)
            print("Synthetic accounts only: direct, approval, rep, procurement-accountant @example.test",flush=True)
            print("Synthetic shared password:",PASSWORD,flush=True)
            print("Ctrl+C closes the server and disposable databases.",flush=True)
            case.thread.join()
    except KeyboardInterrupt:
        pass
    finally:
        case.doCleanups()

if __name__=="__main__":
    main()
