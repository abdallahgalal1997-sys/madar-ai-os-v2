"""Source-backed, opt-in operating workspace acceptance on the real PG HTTP server.

This is a presentation preview, not production acceptance or a new runtime.
"""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import time
import unittest

from playwright.sync_api import expect, sync_playwright
from test_postgres_http_staging import PostgresFinanceTests
from test_workflows import PASSWORD


class OperatingWorkspace(unittest.TestCase):
    def test_role_workspace_preview(self):
        fixture=PostgresFinanceTests("test_accounting_reports_ledger_chart_and_receivables")
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        c=fixture.case
        evidence=Path(os.environ.get("MADAR_SCREENSHOTS","ux-evidence"))
        evidence.mkdir(parents=True,exist_ok=True)
        url=f"http://127.0.0.1:{c.server.server_port}/"
        proof={"source_sha":os.environ.get("GITHUB_SHA","local"),"synthetic":True,
               "production_approved":False,"role_checks":{},"viewports":[]}
        errors=[]
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),
                                     args=["--no-sandbox","--no-proxy-server"])
            def login(email, mode, width, height):
                page=browser.new_page(viewport={"width":width,"height":height})
                page.set_default_timeout(20000)
                page.on("pageerror",lambda exc:errors.append(str(exc)))
                page.goto(url+("?ui=operating" if mode else ""))
                page.locator("input[name=email]").fill(email+"@example.test")
                page.locator("input[name=password]").fill(PASSWORD)
                with page.expect_response(lambda r:r.url.endswith("/api/v1/login") and r.request.method=="POST") as response:
                    page.get_by_role("button",name="دخول",exact=True).click()
                self.assertTrue(response.value.ok,response.value.text())
                page.locator("#workspace [data-live-summary=true]").wait_for(state="attached")
                if mode:
                    expect(page.locator(".operating-shell")).to_have_count(1)
                    expect(page.locator(".experience-picker")).to_have_count(0)
                    expect(page.locator(".operating-page:not([hidden])")).to_have_count(1)
                return page

            def headings(page, selector):
                return Counter(page.locator(selector).evaluate_all(
                    "(nodes)=>nodes.map(n=>{const h=n.querySelector('h2');return h?h.textContent.trim():n.tagName})"))

            def navigate(page,id):
                desktop=page.locator(".operating-sidebar [data-section='"+id+"']")
                mobile=page.locator(".operating-bottom [data-section='"+id+"']")
                if desktop.count() and desktop.is_visible():
                    desktop.click()
                elif mobile.count() and mobile.is_visible():
                    mobile.click()
                else:
                    page.locator(".operating-bottom button[aria-haspopup=dialog]").click()
                    page.locator(".operating-menu [data-section='"+id+"']").click()
                expect(page.locator(".operating-shell")).to_have_attribute("data-page",id)
                expect(page.locator(".operating-page:not([hidden])")).to_have_count(1)

            def capture(page,name):
                page.screenshot(path=str(evidence/name),animations="disabled")
                return hashlib.sha256((evidence/name).read_bytes()).hexdigest()

            def viewport(page,w,h,role,screen):
                page.set_viewport_size({"width":w,"height":h})
                # Overall navigation chrome must fit; large business tables can scroll locally.
                page.wait_for_function("document.querySelector('.operating-main').getBoundingClientRect().width>0")
                self.assertTrue(page.evaluate("""() => {
                    const r=document.querySelector('.operating-main').getBoundingClientRect();
                    return r.left>=-2 && r.right<=innerWidth+2;
                }"""),f"main overflow {w}x{h}")
                selector=".operating-bottom" if w<=740 else ".operating-sidebar"
                expect(page.locator(selector)).to_be_visible()
                active=page.locator(selector+" [aria-current=page]")
                if active.count():expect(active).to_be_visible()
                visible_buttons=page.locator(selector+" button").evaluate_all(
                    "(nodes)=>nodes.filter(n=>n.getClientRects().length).map(n=>({h:n.getBoundingClientRect().height,w:n.getBoundingClientRect().width}))")
                self.assertTrue(visible_buttons and all(x["h"]>=44 and x["w"]>=24 for x in visible_buttons),visible_buttons)
                proof["viewports"].append({"role":role,"width":w,"height":h,"screen":screen})

            for email,role,w,h in [("approval","owner",1440,960),
                                   ("procurement-accountant","accountant",1280,800),
                                   ("rep","rep",390,844)]:
                previous=login(email,False,w,h)
                old=headings(previous,"#workspace > section, #workspace > div:not(.operating-shell)")
                if role=="owner":
                    previous.get_by_text("آخر قراءة ناجحة:",exact=False).wait_for()
                    capture(previous,"before-owner.png")
                previous.close()
                page=login(email,True,w,h)
                current=headings(page,".operating-page > section, .operating-page > div")
                self.assertEqual(old,current,f"Panel parity: {role}")
                expect(page.locator(".operating-shell")).to_have_attribute("data-role",role)
                proof["role_checks"][role]={"panel_parity":True,"panels":sum(current.values()),
                    "routes":page.locator(".operating-sidebar button").evaluate_all("(els)=>els.map(e=>e.dataset.section)")}
                if role=="owner":
                    navigate(page,"today")
                    page.get_by_text("آخر قراءة ناجحة:",exact=False).wait_for()
                    for width,height in [(1440,960),(1280,800),(768,1024)]:
                        viewport(page,width,height,role,"today")
                    page.set_viewport_size({"width":1440,"height":960})
                    capture(page,"owner-desktop.png")
                    # Keyboard navigation uses the same existing, named buttons.
                    btn=page.locator(".operating-sidebar [data-section=customers]")
                    btn.focus()
                    btn.press("Enter")
                    expect(page.locator(".operating-shell")).to_have_attribute("data-page","customers")
                    expect(page.locator(".operating-page-heading h1")).to_be_focused()
                    navigate(page,"sales")
                    expect(page.get_by_role("heading",name="طلب جديد",exact=True)).to_be_visible()
                elif role=="accountant":
                    expect(page.locator(".operating-shell")).to_have_attribute("data-page","finance")
                    viewport(page,w,h,role,"finance")
                    expect(page.get_by_role("heading",name="ميزان مراجعة القيود التشغيلية",exact=True)).to_be_visible()
                    capture(page,"accountant-desktop.png")
                    navigate(page,"customers")
                    expect(page.get_by_role("heading",name="كشف حساب العميل",exact=True)).to_be_visible()
                else:
                    self.assertNotIn("settings",proof["role_checks"][role]["routes"])
                    self.assertNotIn("procurement",proof["role_checks"][role]["routes"])
                    for width,height in [(360,800),(390,844)]:
                        viewport(page,width,height,role,"today")
                    capture(page,"rep-mobile.png")
                    # Access the existing collection form from a single action, preserve
                    # draft through route changes, and submit against genuine PG.
                    t=time.monotonic()
                    page.locator(".operating-actions [data-action=collect]").click()
                    expect(page.locator(".operating-shell")).to_have_attribute("data-page","finance")
                    collection=page.locator(".operating-page:not([hidden]) section").filter(
                        has=page.get_by_role("heading",name="تحصيل على حساب عميل",exact=True)).last
                    expect(collection).to_be_visible()
                    proof["rep_collect_action_clicks"]=1
                    proof["rep_collect_form_open_seconds"]=round(time.monotonic()-t,3)
                    collection.locator("select[name=customer]").select_option(c.rep_customer)
                    collection.locator("input[name=amount]").fill("25")
                    navigate(page,"customers")
                    navigate(page,"finance")
                    expect(collection.locator("input[name=amount]")).to_have_value("25")
                    capture(page,"rep-collection.png")
                    statement="/customers/"+c.rep_customer+"/statement"
                    before=fixture.get(statement)["balance"]
                    with page.expect_response(lambda r:r.url.endswith("/customers/"+c.rep_customer+"/receipts") and r.request.method=="POST") as response:
                        collection.get_by_role("button",name="تسجيل تحصيل",exact=True).click()
                    self.assertTrue(response.value.ok,response.value.text())
                    expect(page.locator("#notice")).to_contain_text("تم تسجيل التحصيل")
                    self.assertEqual(before-2500,fixture.get(statement)["balance"])
                    proof["rep_receipt_minor"]=2500
                    proof["rep_draft_preserved"]=True
                    from datetime import datetime
                    from madar import reports
                    today=datetime.now(reports.CAIRO).date().isoformat()
                    fixture.get("/trial-balance?from="+today+"&to="+today,fixture.rep,status=403)
                    proof["rep_finance_ledger_denied"]=True
                page.close()
            browser.close()
        self.assertFalse(errors,errors)
        self.assertFalse(c.database.exists(),"Unexpected SQLite fallback")
        proof["runtime_sqlite_file"]=False
        proof["screenshots"]={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(evidence.glob("*.png"))}
        (evidence/"ux-proof.json").write_text(json.dumps(proof,ensure_ascii=False,indent=2)+"\n")
