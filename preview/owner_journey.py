"""One real, synthetic, cross-role operating day, with owner browser and ledger proof."""
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from uuid import uuid4
import unittest
from playwright.sync_api import expect, sync_playwright
from test_postgres_http_staging import PostgresFinanceTests
from test_workflows import PASSWORD
from madar import reports


class OwnerJourney(unittest.TestCase):
    def test_collection_to_owner_reporting_in_one_runtime(self):
        f = PostgresFinanceTests("test_accounting_reports_ledger_chart_and_receivables")
        self.addCleanup(f.doCleanups)
        f.setUp()
        c = f.case
        today = datetime.now(reports.CAIRO).date().isoformat()
        query = "?from=" + today + "&to=" + today
        account = lambda report, code: next(a for a in report["accounts"] if a["account"] == code)
        balance = lambda row: row["closing_debit"] - row["closing_credit"]
        before = f.get("/trial-balance" + query)
        statement = "/customers/" + c.rep_customer + "/statement"
        start_receivable = f.get(statement)["balance"]
        receipt_route = "/customers/" + c.rep_customer + "/receipts"
        key = uuid4()
        receipt = f.post(receipt_route, {"amount": 6000}, f.rep, key)
        self.assertEqual(receipt, f.post(receipt_route, {"amount": 6000}, f.rep, key))
        self.assertEqual(start_receivable - 6000, f.get(statement)["balance"])
        handover = f.post("/handovers", {"amount": 4000}, f.rep)["id"]
        f.post("/handovers/" + handover + "/approve", {}, f.accountant)
        cat = f.post("/expense-categories", {"name": "Synthetic owner day"})["id"]
        f.post("/expenses", {"category": cat, "amount": 1000, "note": "Synthetic operating expense"}, f.accountant)
        result = f.get("/trial-balance" + query, f.accountant)
        self.assertEqual(result["totals"]["debit"], result["totals"]["credit"])
        delta = balance(account(result, "CASH")) - balance(account(before, "CASH"))
        self.assertEqual(3000, delta)
        ledger = f.get("/account-ledger" + query + "&account=CASH")
        self.assertEqual(balance(account(result, "CASH")), ledger["closing"])
        self.assertEqual(0, f.get("/reconciliation")["count"])
        self.assertEqual(2000, f.get("", f.rep)["treasury"]["balances"][0]["custody"])
        f.get("/trial-balance" + query, f.rep, status=403)
        c.request(f.path + "/trial-balance" + query, c.login("direct"), status=404)
        # A real owner uses the existing UI against the very same database.
        evidence = Path("closure-evidence")
        evidence.mkdir(exist_ok=True)
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.environ["CHROMIUM_PATH"],
                                        args=["--no-sandbox", "--no-proxy-server"])
            page = browser.new_page(viewport={"width": 1440, "height": 960})
            page.goto(f"http://127.0.0.1:{c.server.server_port}/")
            page.locator("input[name=email]").fill("approval@example.test")
            page.locator("input[name=password]").fill(PASSWORD)
            page.get_by_role("button", name="دخول", exact=True).click()
            trial = page.locator("section").filter(has=page.get_by_role(
                "heading", name="ميزان مراجعة القيود التشغيلية", exact=True)).last
            expect(trial).to_be_visible()
            name = account(result, "CASH")["name"]
            with page.expect_response(lambda r: "/account-ledger?" in r.url) as response:
                trial.get_by_role("button", name=name, exact=True).click()
            self.assertTrue(response.value.ok)
            self.assertEqual(ledger["closing"], response.value.json()["closing"])
            expect(page.get_by_text("كشف حركة " + name, exact=False)).to_be_visible()
            page.screenshot(path=str(evidence / "owner-ledger.png"))
            with page.expect_response(lambda r: "/reconciliation?" in r.url) as response:
                page.get_by_role("button", name="فحص المطابقة", exact=True).click()
            self.assertTrue(response.value.ok)
            self.assertEqual(0, response.value.json()["count"])
            browser.close()
        self.assertFalse(c.database.exists())
        proof = {"synthetic": True, "source_sha": "5bb217a6bd4cfa810dd8f7389ef848b8f430f1af",
                 "received_minor": 6000, "handed_over_minor": 4000, "expense_minor": 1000,
                 "remaining_rep_custody_minor": 2000, "cash_increase_minor": delta,
                 "receivable_decrease_minor": 6000, "ledger_matched": True, "reconciliation_issues": 0,
                 "foreign_tenant_denied": True, "rep_finance_denied": True,
                 "browser_ledger_and_reconciliation": True, "runtime_sqlite_file": False,
                 "screenshot_sha256": hashlib.sha256((evidence / "owner-ledger.png").read_bytes()).hexdigest()}
        (evidence / "owner-journey.json").write_text(json.dumps(proof, indent=2) + "\n")
