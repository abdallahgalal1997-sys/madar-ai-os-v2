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
from datetime import datetime
from madar import reports

from playwright.sync_api import expect, sync_playwright
from test_postgres_http_staging import PostgresFinanceTests
from test_workflows import PASSWORD


class OperatingWorkspace(unittest.TestCase):
    def test_role_workspace_preview(self):
        fixture=PostgresFinanceTests("test_accounting_reports_ledger_chart_and_receivables")
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        c=fixture.case
        # Populated, entirely synthetic business records created by the normal API.
        client_a=fixture.post("/customers",{"name":"صيدلية الرواد - اختبار","phone":"01000000001","address":"عنوان تجريبي","rep":c.rep_id})["id"]
        client_b=fixture.post("/customers",{"name":"متجر النور - اختبار","phone":"01000000002","address":"عنوان تجريبي","rep":c.rep_id})["id"]
        product_a=fixture.post("/products",{"name":"كريم ترطيب 100 مل","price":18500,"stock":120,"category":None})["id"]
        product_b=fixture.post("/products",{"name":"سيروم عناية 50 مل","price":9500,"stock":85,"category":None})["id"]
        def order(customer,product,price,qty,stage):
            result=fixture.post("/sales-documents/orders",{"customer":customer,"lines":[{"product":product,"qty":qty,"expected_unit_price":price}]})
            self.assertEqual("waiting",result["status"])
            endpoint="/orders/"+result["lines"][0]["id"]
            if stage!="waiting":
                for act in ("approve","ready","ship"):
                    fixture.post(endpoint+"/"+act,{})
            if stage=="delivered":
                posted=fixture.post(endpoint+"/deliver",{"recipient":"مستلم تجريبي","delivery_note":"اختبار تشغيل","receipt_amount":50000})
                self.assertEqual("invoiced",posted["status"])
            return result
        order(client_a,product_a,18500,12,"waiting")
        order(client_b,product_b,9500,8,"shipped")
        order(client_a,product_a,18500,10,"delivered")
        fixture.post("/customers/"+c.rep_customer+"/receipts",{"amount":6000},fixture.rep)
        fixture.post("/handovers",{"amount":4000},fixture.rep)
        today=datetime.now(reports.CAIRO).date().isoformat()
        daily=fixture.get("/reports?from="+today+"&to="+today)
        expected_metrics={"net_sales":daily["net_sales"],"receipts":daily["totals"]["receipt"]["amount"],"due":daily["snapshot"]["due"],"cash":daily["snapshot"]["cash"]}
        self.assertGreater(expected_metrics["net_sales"],0)
        self.assertGreater(expected_metrics["receipts"],0)
        evidence=Path(os.environ.get("MADAR_SCREENSHOTS","ux-evidence"))
        evidence.mkdir(parents=True,exist_ok=True)
        url=f"http://127.0.0.1:{c.server.server_port}/"
        proof={"source_sha":os.environ.get("GITHUB_SHA","local"),"synthetic":True,
               "production_approved":False,"role_checks":{},"viewports":[],"verified_owner_metrics_minor":expected_metrics}
        errors=[]
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),
                                     args=["--no-sandbox","--no-proxy-server"])
            def login(email, mode, width, height):
                page=browser.new_page(viewport={"width":width,"height":height})
                page.set_default_timeout(20000)
                page.on("pageerror",lambda exc:errors.append(str(exc)))
                page.goto(url+("?ui=operating" if mode else ""))
                if mode and email=="approval":
                    art=page.get_by_role("img",name="هوية مدار الرسمية الكاملة")
                    expect(art).to_be_visible()
                    value=art.evaluate("(n)=>getComputedStyle(n).backgroundImage")
                    self.assertIn("/madar-identity.webp",value)
                    response=page.request.get(url+"madar-identity.webp")
                    self.assertTrue(response.ok)
                    self.assertEqual("image/webp",response.headers["content-type"])
                    self.assertIn("img-src 'self'",response.headers["content-security-policy"])
                    digest=hashlib.sha256(response.body()).hexdigest()
                    self.assertEqual("6ec81c2e25dd0bd93d2b78411a2524c17dbdda45f54c9bc1d9ff5a58ff2d247b",digest)
                    loaded=art.evaluate("""async n=>{
                      const img=new Image();img.src='/madar-identity.webp';
                      await img.decode();
                      if(!getComputedStyle(n).backgroundImage.includes('/madar-identity.webp'))throw Error('brand artwork not applied');
                      return [img.naturalWidth,img.naturalHeight];
                    }""")
                    self.assertEqual([1536,512],loaded)
                    proof["owner_brand_sha256"]=digest
                    capture(page,"brand-login.png")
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
                    expect(page.locator(".operating-shell")).to_have_attribute("data-foundation","unity")
                    expect(page.get_by_role("img",name="هوية مدار الرسمية",exact=True)).to_be_visible()
                    expect(page.locator(".operating-account > summary")).to_be_visible()
                    expect(page.locator(".operating-signout")).not_to_be_visible()
                    expect(page.locator(".operating-connection > summary")).to_be_visible()
                    expect(page.locator("#madar-connectivity")).not_to_be_visible()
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
                self.assertTrue(page.evaluate("""() => {
                    const header=document.querySelector('body > header');
                    const controls=[...header.querySelectorAll('.brand,.operating-account>summary,.operating-connection>summary')];
                    return controls.every(n=>{const r=n.getBoundingClientRect();return r.left>=-1 && r.right<=innerWidth+1;});
                }"""),f"header overflow {w}x{h}")
                selector=".operating-bottom" if w<=740 else ".operating-sidebar"
                expect(page.locator(selector)).to_be_visible()
                active=page.locator(selector+" [aria-current=page]")
                if active.count():expect(active).to_be_visible()
                visible_buttons=page.locator(selector+" button").evaluate_all(
                    "(nodes)=>nodes.filter(n=>n.getClientRects().length).map(n=>({h:n.getBoundingClientRect().height,w:n.getBoundingClientRect().width}))")
                self.assertTrue(visible_buttons and all(x["h"]>=44 and x["w"]>=24 for x in visible_buttons),visible_buttons)
                # Verify the previously observed wrong fill/low contrast is fixed.
                colors=page.locator(selector).evaluate("""nav=>{
                  const active=nav.querySelector('button[aria-current=page]'),inactive=nav.querySelector('button:not([aria-current])');
                  const rgb=s=>s.match(/[\\d.]+/g).map(Number);
                  const luminance=c=>c.slice(0,3).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4}).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
                  const contrast=(a,b)=>{const x=luminance(a),y=luminance(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05)};
                  const measure=b=>{const css=getComputedStyle(b);let bg=rgb(css.backgroundColor);if(bg.length===4&&bg[3]===0)bg=rgb(getComputedStyle(nav).backgroundColor);
                    return {background:css.backgroundColor,contrast:contrast(rgb(css.color),bg)};};
                  return {active:active?measure(active):null,inactive:inactive?measure(inactive):null};
                }""")
                if colors["active"] and colors["inactive"]:
                    self.assertNotEqual(colors["active"]["background"],colors["inactive"]["background"])
                    self.assertGreaterEqual(colors["active"]["contrast"],4.5)
                    self.assertGreaterEqual(colors["inactive"]["contrast"],4.5)
                proof["viewports"].append({"role":role,"width":w,"height":h,"screen":screen,"nav_contrast":colors})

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
                    "routes":page.locator(".operating-sidebar button[data-section]").evaluate_all("(els)=>els.map(e=>e.dataset.section)")}
                if role=="owner":
                    navigate(page,"today")
                    page.get_by_text("آخر قراءة ناجحة:",exact=False).wait_for()
                    for key,value in expected_metrics.items():
                        metric=page.locator(".operating-kpi[data-metric="+key+"]")
                        expect(metric).to_have_attribute("data-minor",str(value))
                        expect(metric.locator(".operating-kpi-amount")).to_be_visible()
                        self.assertEqual(value,round(float(metric.locator(".operating-kpi-amount").inner_text().replace(",",""))*100))
                        expect(metric.locator(".operating-kpi-currency")).to_have_text("ج.م.")
                    proof["currency_value_preserved"]=True
                    expect(page.get_by_text("صيدلية الرواد - اختبار",exact=True).first).to_be_visible()
                    for width,height in [(1440,960),(1280,800),(768,1024)]:
                        viewport(page,width,height,role,"today")
                    page.set_viewport_size({"width":1440,"height":960})
                    capture(page,"owner-desktop.png")
                    sidebar=page.locator(".operating-sidebar")
                    toggle=sidebar.locator(".operating-sidebar-collapse")
                    expect(toggle).to_have_attribute("aria-expanded","true")
                    expanded=sidebar.bounding_box()["width"]
                    toggle.click()
                    expect(page.locator(".operating-shell")).to_have_attribute("data-sidebar","compact")
                    expect(toggle).to_have_attribute("aria-expanded","false")
                    self.assertLess(sidebar.bounding_box()["width"],expanded/2)
                    capture(page,"owner-compact-sidebar.png")
                    navigate(page,"customers")
                    expect(sidebar.locator("[data-section=customers]")).to_have_attribute("aria-current","page")
                    toggle.click()
                    expect(toggle).to_have_attribute("aria-expanded","true")
                    navigate(page,"today")
                    proof["desktop_sidebar_collapse_and_navigation"]=True
                    page.locator(".operating-account > summary").click()
                    expect(page.locator(".operating-signout")).to_be_visible()
                    expect(page.locator(".operating-account-identity bdi")).to_have_text("approval@example.test")
                    capture(page,"owner-account-menu.png")
                    page.locator(".operating-account > summary").press("Escape")
                    expect(page.locator(".operating-signout")).not_to_be_visible()
                    page.locator(".operating-connection > summary").click()
                    expect(page.locator("#madar-connectivity")).to_be_visible()
                    page.locator(".operating-connection > summary").click()
                    expect(page.locator("#madar-connectivity")).not_to_be_visible()
                    page.locator(".operating-sidebar-search").click()
                    page.get_by_role("searchbox",name="ابحث عن قسم أو وظيفة").fill("العملاء")
                    expect(page.locator(".operating-menu [data-section=customers]")).to_be_visible()
                    expect(page.locator(".operating-menu [data-section=sales]")).not_to_be_visible()
                    page.locator(".operating-menu [data-section=customers]").click()
                    expect(page.locator(".operating-shell")).to_have_attribute("data-page","customers")
                    proof["account_and_directory"]=True
                    # A global search result opens the existing authorized panel directly.
                    page.locator(".operating-sidebar-search").click()
                    page.get_by_role("searchbox",name="ابحث عن قسم أو وظيفة").fill("ميزان مراجعة")
                    direct=page.locator(".operating-search-tasks [data-task-section=finance]").filter(has_text="ميزان مراجعة القيود التشغيلية")
                    expect(direct).to_be_visible()
                    capture(page,"owner-global-function-search.png")
                    direct.click()
                    expect(page.locator(".operating-shell")).to_have_attribute("data-page","finance")
                    expect(page.get_by_role("heading",name="ميزان مراجعة القيود التشغيلية",exact=True)).to_be_visible()
                    proof["cross_section_function_search"]=True
                    # Keyboard navigation uses the same existing, named buttons.
                    btn=page.locator(".operating-sidebar [data-section=customers]")
                    btn.focus()
                    btn.press("Enter")
                    expect(page.locator(".operating-shell")).to_have_attribute("data-page","customers")
                    expect(page.locator(".operating-page-heading h1")).to_be_focused()
                    navigate(page,"sales")
                    expect(page.get_by_role("heading",name="طلب جديد",exact=True)).to_be_visible()
                    page.locator(".operating-account > summary").click()
                    page.locator(".operating-signout").click()
                    expect(page.locator("input[name=email]")).to_be_visible()
                    self.assertEqual(1,page.locator("#madar-connectivity").count())
                    proof["signout_verified"]=True
                elif role=="accountant":
                    expect(page.locator(".operating-shell")).to_have_attribute("data-page","finance")
                    viewport(page,w,h,role,"finance")
                    expect(page.get_by_role("heading",name="ميزان مراجعة القيود التشغيلية",exact=True)).not_to_be_visible()
                    capture(page,"accountant-desktop.png")
                    sidebar=page.locator(".operating-sidebar")
                    side_toggle=sidebar.locator("button[aria-controls=operating-sidebar-tasks-finance]")
                    expect(side_toggle).to_have_attribute("aria-expanded","false")
                    side_toggle.click()
                    expect(side_toggle).to_have_attribute("aria-expanded","true")
                    subnav=sidebar.locator("#operating-sidebar-tasks-finance")
                    expect(subnav).to_be_visible()
                    direct_side=subnav.get_by_role("button",name="ميزان مراجعة القيود التشغيلية",exact=True)
                    direct_side.click()
                    expect(direct_side).to_have_attribute("aria-pressed","true")
                    expect(page.get_by_role("heading",name="ميزان مراجعة القيود التشغيلية",exact=True)).to_be_visible()
                    capture(page,"accountant-sidebar-functions.png")
                    subnav.get_by_role("button",name="الخزينة وعهد المناديب",exact=True).click()
                    expect(page.get_by_role("heading",name="الخزينة وعهد المناديب",exact=True)).to_be_visible()
                    side_toggle.click()
                    expect(subnav).not_to_be_visible()
                    proof["sidebar_function_navigation_and_sync"]=True
                    tabs=page.locator(".operating-page:not([hidden]) .operating-task-tabs")
                    expect(tabs).to_be_visible()
                    direct=tabs.get_by_role("button",name="ميزان مراجعة القيود التشغيلية",exact=True)
                    direct.click()
                    expect(direct).to_have_attribute("aria-pressed","true")
                    expect(page.get_by_role("heading",name="ميزان مراجعة القيود التشغيلية",exact=True)).to_be_visible()
                    expect(page.get_by_role("heading",name="الخزينة وعهد المناديب",exact=True)).not_to_be_visible()
                    proof["accountant_direct_function_clicks"]=1
                    tabs.get_by_role("button",name="الخزينة وعهد المناديب",exact=True).click()
                    picker=page.locator(".operating-page:not([hidden]) .operating-task-trigger")
                    expect(picker).to_be_visible()
                    picker.click()
                    capture(page,"accountant-functions.png")
                    page.get_by_role("searchbox",name="ابحث عن وظيفة").fill("ميزان مراجعة")
                    page.locator(".operating-task-menu").get_by_role("button",name="ميزان مراجعة القيود التشغيلية",exact=True).click()
                    expect(page.get_by_role("heading",name="ميزان مراجعة القيود التشغيلية",exact=True)).to_be_visible()
                    expect(page.get_by_role("heading",name="الخزينة وعهد المناديب",exact=True)).not_to_be_visible()
                    focused=page.evaluate("document.activeElement.querySelector('h2')?.textContent")
                    self.assertEqual("ميزان مراجعة القيود التشغيلية",focused)
                    proof["finance_section_jump"]=True
                    proof["focused_task_navigation"]=True
                    capture(page,"accountant-ledger.png")
                    navigate(page,"customers")
                    expect(page.get_by_role("heading",name="كشف حساب العميل",exact=True)).to_be_visible()
                else:
                    self.assertNotIn("settings",proof["role_checks"][role]["routes"])
                    self.assertNotIn("procurement",proof["role_checks"][role]["routes"])
                    for width,height in [(360,800),(390,844)]:
                        viewport(page,width,height,role,"today")
                    page.get_by_text("آخر قراءة ناجحة:",exact=False).wait_for()
                    capture(page,"rep-mobile.png")
                    # The same action search is usable from the mobile page header.
                    expect(page.locator(".operating-menu-trigger")).to_be_visible()
                    page.locator(".operating-menu-trigger").click()
                    page.get_by_role("searchbox",name="ابحث عن قسم أو وظيفة").fill("ميزان مراجعة")
                    expect(page.locator(".operating-search-tasks [data-task-section=finance]")).to_have_count(0)
                    expect(page.locator(".operating-menu .empty")).to_be_visible()
                    page.locator(".operating-menu button",has_text="إغلاق").click()
                    proof["mobile_search_role_scoped"]=True
                    page.locator(".operating-bottom button[aria-haspopup=dialog]").click()
                    drawer=page.locator(".operating-menu")
                    expect(drawer).to_be_visible()
                    expect(drawer.locator("[data-section=customers]")).to_be_visible()
                    expect(drawer.locator("[data-section=settings]")).to_have_count(0)
                    expect(drawer.locator("[data-section=procurement]")).to_have_count(0)
                    capture(page,"rep-sections.png")
                    rect=drawer.bounding_box()
                    self.assertTrue(page.evaluate("document.querySelector('.operating-menu').getBoundingClientRect().right>=innerWidth-2"),rect)
                    self.assertTrue(page.evaluate("document.querySelector('.operating-menu').getBoundingClientRect().height>=innerHeight-2"),rect)
                    proof["mobile_role_scoped_sidebar_drawer"]=True
                    page.locator(".operating-menu button",has_text="إغلاق").click()
                    # Access the existing collection form from a single action, preserve
                    # draft through route changes, and submit against genuine PG.
                    t=time.monotonic()
                    page.locator(".operating-actions [data-action=collect]").click()
                    expect(page.locator(".operating-shell")).to_have_attribute("data-page","finance")
                    collection=page.locator(".operating-page:not([hidden]) section").filter(
                        has=page.get_by_role("heading",name="تحصيل على حساب عميل",exact=True)).last
                    expect(collection).to_be_visible()
                    expect(page.get_by_role("heading",name="عهدة التحصيل",exact=True)).not_to_be_visible()
                    self.assertEqual(1,page.locator(".operating-page:not([hidden]) > section:not([hidden])").count())
                    proof["rep_single_task"]=True
                    proof["rep_collect_action_clicks"]=1
                    proof["rep_collect_form_open_seconds"]=round(time.monotonic()-t,3)
                    collection.locator("select[name=customer]").select_option(c.rep_customer)
                    collection.locator("input[name=amount]").fill("25")
                    navigate(page,"customers")
                    navigate(page,"finance")
                    expect(collection.locator("input[name=amount]")).to_have_value("25")
                    page.locator(".operating-actions [data-action=collect]").click()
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
                    fixture.get("/trial-balance?from="+today+"&to="+today,fixture.rep,status=403)
                    proof["rep_finance_ledger_denied"]=True
                page.close()
            browser.close()
        self.assertFalse(errors,errors)
        self.assertFalse(c.database.exists(),"Unexpected SQLite fallback")
        proof["runtime_sqlite_file"]=False
        proof["screenshots"]={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(evidence.glob("*.png"))}
        (evidence/"ux-proof.json").write_text(json.dumps(proof,ensure_ascii=False,indent=2)+"\n")
