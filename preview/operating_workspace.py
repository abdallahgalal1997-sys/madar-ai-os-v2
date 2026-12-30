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
        fixture.post("/customers/"+client_a+"/receipts",{"amount":3000})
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
                page=browser.new_page(viewport={"width":width,"height":height},has_touch=width<=740)
                page.add_init_script("""Object.defineProperty(navigator,'vibrate',{configurable:true,value:(pattern)=>{(window.__madarTestHaptics ||= []).push(pattern);return true;}});""")
                # Keep a genuine live summary request in flight: no synthetic
                # success or placeholder figures can appear before its response.
                held=[]
                def hold_live(route):
                    if not held: held.append(route)
                    else: route.continue_()
                if mode and email=="approval":page.route("**/api/v1/companies/*/live-summary",hold_live)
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
                    if email=="approval":
                        skeleton=page.locator(".operating-overview .madar-skeleton")
                        expect(skeleton).to_be_visible()
                        expect(skeleton).to_have_attribute("aria-busy","true")
                        expect(skeleton.locator(".madar-skeleton-card")).to_have_count(4)
                        expect(page.locator(".operating-overview [data-minor]")).to_have_count(0)
                        capture(page,"owner-skeleton.png")
                        self.assertTrue(held,"Expected delayed live summary request")
                        held[0].continue_()
                        page.unroute("**/api/v1/companies/*/live-summary",hold_live)
                        expect(skeleton).to_have_count(0)
                        proof["skeleton_waits_for_real_data"]=True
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
                    # Theme changes are local, preserve the mounted workspace and
                    # change actual computed palette tokens, not only the selector.
                    swatches=page.locator(".madar-palette-choice")
                    expect(swatches).to_have_count(6)
                    rendered=set()
                    brand_hex={"royal":"#142D50","titanium":"#454D59","emerald":"#145C46","amethyst":"#543779","burgundy":"#690D2A","pearl":"#929EAF"}
                    for color,brand in brand_hex.items():
                        choice=page.locator(".madar-palette-choice[data-palette="+color+"]")
                        choice.click()
                        expect(page.locator("html")).to_have_attribute("data-madar-palette",color)
                        rendered.add(page.locator("html").evaluate("(n)=>getComputedStyle(n).getPropertyValue('--unity-nav').trim()"))
                        self.assertEqual(brand,page.locator("html").evaluate("(n)=>getComputedStyle(n).getPropertyValue('--unity-brand').trim()"))
                        rgb="rgb("+", ".join(str(int(brand[i:i+2],16)) for i in (1,3,5))+")"
                        self.assertEqual(rgb,choice.locator("i").evaluate("(n)=>getComputedStyle(n).backgroundColor"))
                        expect(page.locator(".operating-shell")).to_have_attribute("data-page","today")
                    self.assertEqual(6,len(rendered))
                    proof["master_dna_canonical_palette_bases"]=brand_hex
                    swatches.filter(has_text="زمردي").click()
                    capture(page,"owner-emerald-palette.png")
                    page.locator(".appearance-controls button[aria-label='الوضع الداكن']").click()
                    expect(page.locator("html")).to_have_attribute("data-theme","navy")
                    capture(page,"owner-emerald-dark.png")
                    page.locator(".appearance-controls button[aria-label='الوضع الفاتح']").click()
                    expect(page.locator("html")).to_have_attribute("data-theme","classic")
                    page.locator(".madar-palette-choice[data-palette=royal]").click()
                    proof["six_unity_palettes_and_local_dark_mode"]=True

                    page.locator(".operating-account > summary").press("Escape")
                    expect(page.locator(".operating-signout")).not_to_be_visible()
                    # Exercise the actual mounted pages in both motion modes, not a mock.
                    page.emulate_media(reduced_motion="no-preference")
                    navigate(page,"customers")
                    active=page.locator(".operating-page:not([hidden])")
                    self.assertEqual("madar-unity-route-reveal",active.evaluate("(n)=>getComputedStyle(n).animationName"))
                    page.emulate_media(reduced_motion="reduce")
                    navigate(page,"today")
                    self.assertEqual("none",active.evaluate("(n)=>getComputedStyle(n).animationName"))
                    page.emulate_media(reduced_motion="no-preference")
                    proof["unity_route_motion_respects_system_preference"]=True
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
                    tab=page.locator(".operating-page:not([hidden]) .operating-task-tabs").get_by_role("button",name="كشف حساب العميل",exact=True)
                    if tab.count():tab.click()
                    search=page.get_by_role("searchbox",name="بحث العملاء",exact=True)
                    expect(search).to_be_visible()
                    search.fill("صيدلية الرواد")
                    card=page.locator(".madar-customer-result")
                    expect(card).to_have_count(1)
                    card.click()
                    expect(page.locator(".madar-profile-head")).to_be_visible()
                    expect(page.locator(".madar-profile-head")).to_contain_text("صيدلية الرواد")
                    expect(page.get_by_role("button",name="بيع لهذا العميل",exact=True)).to_be_visible()
                    capture(page,"owner-customer-profile.png")
                    proof["customer_directory_and_context_actions"]=True
                    navigate(page,"field")
                    gps=page.locator(".madar-tracking-dashboard")
                    expect(gps).to_have_count(1)
                    with page.expect_response(lambda r:"/location/sessions?" in r.url and r.request.method=="GET") as gps_response:
                        gps_tab=page.locator(".operating-page:not([hidden]) .operating-task-tabs").get_by_role("button",name="مركز التتبع الميداني",exact=True)
                        if gps_tab.count():gps_tab.click()
                        if not gps.evaluate("n=>n.open"):gps.locator("summary").first.click()
                    self.assertTrue(gps_response.value.ok,gps_response.value.text())
                    expect(gps.locator(".madar-tracking-metric")).to_have_count(4)
                    capture(page,"owner-tracking-dashboard.png")
                    proof["owner_scoped_gps_sessions_dashboard"]=True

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
                    # Access an actual posted document and reconcile all account
                    # movements on the Cairo date, including standalone receipts.
                    order_tab=page.locator(".operating-page:not([hidden]) .operating-task-tabs").get_by_role("button",name="أحدث 100 طلب",exact=True)
                    order_tab.click()
                    order_summary=page.locator(".operating-page:not([hidden])").get_by_role("button",name="حساب يوم الفاتورة",exact=True)
                    expect(order_summary).to_have_count(1)
                    order_summary.click()
                    posted=page.locator("dialog.madar-posted-account[open]")
                    expect(posted).to_be_visible()
                    day=posted.locator(".madar-day-account")
                    statement=fixture.get("/customers/"+client_a+"/statement")
                    self.assertEqual(53000,sum(e["credit"] for e in statement["entries"] if e["kind"]=="receipt"))
                    expect(day.locator('[data-day-field="invoices"]')).to_have_attribute("data-amount-minor","185000")
                    expect(day.locator('[data-day-field="receipts"]')).to_have_attribute("data-amount-minor","53000")
                    expect(day.locator('[data-day-field="closing"]')).to_have_attribute("data-amount-minor",str(statement["balance"]))
                    capture(page,"owner-invoice-day-account.png")
                    proof["invoice_same_day_independent_and_linked_receipt_reconciled_minor"]=53000
                    posted.get_by_role("button",name="إغلاق",exact=True).click()
                    # A non-financial optimistic read must visibly roll back on
                    # a rejected POST, then synchronize against real PostgreSQL.
                    navigate(page,"notifications")
                    row=page.locator(".luxe-notice-row.is-unread").first
                    expect(row).to_be_visible()
                    row_id=row.get_attribute("data-notice-id")
                    row=page.locator('.luxe-notice-row[data-notice-id="'+row_id+'"]')
                    read=row.locator(".madar-notice-read-button")
                    expect(read).to_be_visible()
                    held_read=[]
                    receipt_pattern="**/api/v1/companies/*/notifications/"+row_id+"/read"
                    def hold_read(route):held_read.append(route)
                    page.route(receipt_pattern,hold_read)
                    read.click()
                    expect(row).to_have_attribute("data-read-pending","true")
                    expect(read).to_be_disabled()
                    expect(row.locator(".madar-notice-read-state")).to_contain_text("جارٍ الحفظ")
                    capture(page,"owner-optimistic-notification.png")
                    self.assertEqual(1,len(held_read))
                    held_read.pop().fulfill(status=503,content_type="application/json",body='{"error":"network"}')
                    expect(row).not_to_have_attribute("data-read-pending","true")
                    expect(row.locator(".madar-notice-read-state")).to_have_text("جديد")
                    expect(read).to_be_enabled()
                    expect(page.locator("#notice")).to_have_class("error")
                    read.click()
                    expect(row).to_have_attribute("data-read-pending","true")
                    self.assertEqual(1,len(held_read))
                    held_read.pop().continue_()
                    expect(row.locator(".madar-notice-read-state")).to_have_text("مقروء")
                    expect(read).not_to_be_visible()
                    page.unroute(receipt_pattern,hold_read)
                    page.get_by_role("button",name="تحديث",exact=True).last.click()
                    expect(row.locator(".madar-notice-read-state")).to_have_text("مقروء")
                    proof["optimistic_notice_pending_rollback_and_reconcile"]=True
                    # Content-level records: desktop remains a table, mobile
                    # cards preserve the original cells and action forms.
                    navigate(page,"sales")
                    page.locator(".operating-page:not([hidden]) .operating-task-tabs").get_by_role("button",name="أحدث 100 طلب",exact=True).click()
                    records=page.locator(".operating-page:not([hidden]) > section:not([hidden]) .madar-record-table").first
                    expect(records).to_be_visible()
                    self.assertEqual("table-row",records.locator("tbody>tr").first.evaluate("(n)=>getComputedStyle(n).display"))
                    expect(records.locator(".madar-table-toggle")).not_to_be_visible()
                    page.set_viewport_size({"width":390,"height":844})
                    expect(records.locator(".madar-table-toggle")).to_be_visible()
                    first=records.locator("tbody>tr").first
                    self.assertEqual("grid",first.evaluate("(n)=>getComputedStyle(n).display"))
                    self.assertTrue(first.evaluate("(n)=>n.getBoundingClientRect().left>=0&&n.getBoundingClientRect().right<=innerWidth+1"))
                    self.assertTrue(first.locator("td").evaluate_all("(nodes)=>nodes.every(n=>!!n.dataset.label)"))
                    first.scroll_into_view_if_needed()
                    capture(page,"owner-mobile-content-records.png")
                    row=records.locator("tbody>tr").filter(has=page.locator(".madar-record-actions-body form")).first
                    trigger=row.locator(".madar-record-actions-trigger")
                    expect(trigger).to_be_visible()
                    row.evaluate("(r)=>window.__madarOriginalForm=r.querySelector('.madar-record-actions-body form')")
                    trigger.click()
                    content_sheet=page.locator("dialog.madar-content-sheet[open]")
                    expect(content_sheet).to_be_visible()
                    page.wait_for_function("() => Math.abs(document.querySelector('.madar-content-sheet[open]').getBoundingClientRect().bottom-innerHeight)<2")
                    self.assertTrue(content_sheet.evaluate("(n)=>n.contains(window.__madarOriginalForm)"))
                    expect(content_sheet.locator("form").first).to_be_visible()
                    self.assertAlmostEqual(content_sheet.bounding_box()["width"],390,delta=2)
                    capture(page,"owner-mobile-record-actions-sheet.png")
                    content_sheet.get_by_role("button",name="إغلاق",exact=True).click()
                    expect(content_sheet).to_have_count(0)
                    self.assertTrue(row.evaluate("(r)=>r.contains(window.__madarOriginalForm)"))
                    expect(trigger).to_be_focused()
                    records.locator(".madar-table-toggle").click()
                    expect(records).to_have_attribute("data-record-layout","table")
                    self.assertEqual("table-row",first.evaluate("(n)=>getComputedStyle(n).display"))
                    expect(trigger).not_to_be_visible()
                    records.locator(".madar-table-toggle").click()
                    expect(records).to_have_attribute("data-record-layout","cards")
                    page.set_viewport_size({"width":1440,"height":960})
                    proof["responsive_content_cards_table_switch_and_single_action_sheet"]=True
                    # A new catalog SKU starts at zero before a purchase; do not invent opening stock.
                    navigate(page,"inventory")
                    catalog_tab=page.locator(".operating-page:not([hidden]) .operating-task-tabs").get_by_role("button",name="إدارة الأصناف والأسعار",exact=True)
                    if catalog_tab.count():catalog_tab.click()
                    stock_input=page.locator(".operating-page:not([hidden]) input[name=stock]")
                    expect(stock_input).to_have_count(1)
                    expect(stock_input).to_be_visible()
                    expect(stock_input).to_have_attribute("min","0")
                    expect(stock_input).to_have_value("0")
                    self.assertTrue(stock_input.evaluate("(n)=>n.checkValidity()"))
                    stock_input.fill("-1")
                    self.assertFalse(stock_input.evaluate("(n)=>n.checkValidity()"))
                    stock_input.fill("0")
                    self.assertTrue(stock_input.evaluate("(n)=>n.checkValidity()"))
                    proof["catalog_zero_opening_stock_control"]=True
                    page.locator(".operating-account > summary").click()
                    page.locator(".operating-signout").click()
                    expect(page.locator("input[name=email]")).to_be_visible()
                    self.assertEqual(1,page.locator("#madar-connectivity").count())
                    proof["signout_verified"]=True
                elif role=="accountant":
                    expect(page.locator(".madar-tracking-dashboard")).to_have_count(0)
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
                    expect(page.locator(".madar-tracking-dashboard")).to_have_count(0)
                    proof["rep_gps_dashboard_not_exposed"]=True
                    self.assertNotIn("settings",proof["role_checks"][role]["routes"])
                    self.assertNotIn("procurement",proof["role_checks"][role]["routes"])
                    for width,height in [(360,800),(390,844)]:
                        viewport(page,width,height,role,"today")
                    page.get_by_text("آخر قراءة ناجحة:",exact=False).wait_for()
                    capture(page,"rep-mobile.png")
                    # Emulate a notched portrait screen, independent of the
                    # runner's physical display; actual CSS uses env safe areas.
                    page.evaluate("""() => {const s=document.documentElement.style;s.setProperty('--madar-safe-top','32px');s.setProperty('--madar-safe-bottom','28px');s.setProperty('--madar-safe-left','12px');s.setProperty('--madar-safe-right','12px');}""")
                    self.assertGreaterEqual(page.locator("body>header").evaluate("(n)=>parseFloat(getComputedStyle(n).paddingTop)"),32)
                    self.assertGreaterEqual(page.locator(".operating-bottom").evaluate("(n)=>innerHeight-n.getBoundingClientRect().bottom"),27)
                    capture(page,"rep-safe-area.png")
                    page.evaluate("""() => {const s=document.documentElement.style;for(const k of ['top','bottom','left','right'])s.removeProperty('--madar-safe-'+k);}""")
                    proof["safe_area_insets"]=True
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
                    # Actual content GET with held response, rejection and retry.
                    navigate(page,"customers")
                    account_section=page.locator(".operating-page:not([hidden]) > section").filter(has=page.get_by_role("heading",name="كشف حساب العميل",exact=True))
                    expect(account_section).to_be_visible()
                    account_section.locator("select[name=customer]").first.select_option(c.rep_customer)
                    read_account=account_section.get_by_role("button",name="عرض كشف الحساب",exact=True)
                    held_account=[]
                    account_route="**/api/v1/companies/*/customers/"+c.rep_customer+"/account"
                    def hold_account(route):held_account.append(route)
                    page.route(account_route,hold_account)
                    selection_before=page.evaluate("(window.__madarTestHaptics||[]).filter(x=>x===8).length")
                    read_account.click()
                    expect(account_section.locator(".madar-skeleton")).to_be_visible()
                    expect(read_account).to_be_disabled()
                    self.assertGreater(page.evaluate("(window.__madarTestHaptics||[]).filter(x=>x===8).length"),selection_before)
                    capture(page,"rep-customer-content-skeleton.png")
                    self.assertEqual(1,len(held_account))
                    held_account.pop().fulfill(status=503,content_type="application/json",body='{"error":"network"}')
                    expect(account_section.locator(".madar-skeleton")).to_have_count(0)
                    expect(account_section.locator(".madar-form-feedback.error")).to_be_visible()
                    expect(read_account).to_be_enabled()
                    read_account.click()
                    expect(account_section.locator(".madar-skeleton")).to_be_visible()
                    page.wait_for_timeout(100)
                    self.assertEqual(1,len(held_account));held_account.pop().continue_()
                    expect(account_section.locator(".madar-skeleton")).to_have_count(0)
                    expect(account_section.locator(".account-balance").first).to_be_visible()
                    expect(account_section.locator(".madar-form-feedback.error")).to_have_count(0)
                    page.unroute(account_route,hold_account)
                    capture(page,"rep-customer-content-ready.png")
                    proof["content_read_skeleton_error_retry_and_touch"]=True
                    # Local draft change and undo do not make a business POST.
                    navigate(page,"sales")
                    composer=page.locator(".operating-page:not([hidden]) .sales-composer:not([hidden])").first
                    expect(composer).to_be_visible()
                    product_search=composer.get_by_role("searchbox",name="بحث في شجرة المنتجات")
                    product_search.fill("كريم ترطيب")
                    product=composer.locator(".sale-product").filter(has_text="كريم ترطيب 100 مل").first
                    expect(product).to_be_visible()
                    sent=[]
                    def collect_post(req):
                        if req.method=="POST":sent.append(req.url)
                    page.on("request",collect_post)
                    composer.locator("select[name=customer]").select_option(client_a)
                    product.get_by_role("button",name="+ إضافة",exact=True).click()
                    cart=composer.locator(".sale-cart")
                    expect(cart.locator(".sale-cart-row")).to_have_count(1)
                    cart.locator("input[name=qty]").fill("3")
                    cart.get_by_role("button",name="حذف",exact=True).click()
                    expect(cart.locator(".sale-cart-row")).to_have_count(0)
                    undo=composer.locator(".madar-draft-feedback")
                    expect(undo.get_by_role("button",name="تراجع",exact=True)).to_be_visible()
                    capture(page,"rep-sales-draft-undo.png")
                    undo.get_by_role("button",name="تراجع",exact=True).click()
                    expect(cart.locator("input[name=qty]")).to_have_value("3")
                    expect(composer.locator(".sale-totals")).to_contain_text("3")
                    expect(cart.locator(".madar-line-units")).to_contain_text("3 قطعة")
                    customer_select=composer.locator("select[name=customer]")
                    selected=customer_select.input_value()
                    customer_search=composer.locator("input[name=customer_search]")
                    customer_search.fill("متجر النور")
                    expect(customer_select).to_have_value(selected)
                    # The real PG projection exposes only name/id here. Never
                    # downgrade the test to a no-match path: choose the second
                    # authorized customer and verify the active draft is protected.
                    expect(customer_select.locator("option[value='"+client_b+"']")).to_have_count(1)
                    self.assertEqual(client_a,selected)
                    customer_select.select_option(client_b)
                    expect(customer_select).to_have_value(selected)
                    expect(composer.locator(".madar-transaction-hint")).to_contain_text("مسودة البيع")
                    expect(cart.locator("input[name=qty]")).to_have_value("3")
                    capture(page,"rep-sales-line-draft.png")
                    proof["sale_search_preserves_selected_customer_and_draft"]=True
                    self.assertFalse(sent,sent)
                    page.remove_listener("request",collect_post)
                    proof["local_sales_draft_undo_no_write"]=True
                    navigate(page,"today")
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
                    # Real mobile task chooser is a native modal at the bottom,
                    # with the existing role-authorized tasks and keyboard close.
                    picker=page.locator(".operating-page:not([hidden]) .operating-task-trigger")
                    picker.click()
                    sheet=page.locator(".operating-task-menu")
                    expect(sheet).to_be_visible()
                    expect(sheet.locator(".madar-sheet-grip")).to_be_visible()
                    page.wait_for_function("() => Math.abs(document.querySelector('.operating-task-menu').getBoundingClientRect().bottom-innerHeight)<2")
                    self.assertLessEqual(abs(sheet.bounding_box()["x"]),1)
                    self.assertAlmostEqual(sheet.bounding_box()["width"],390,delta=2)
                    self.assertEqual("madar-sheet-spring",sheet.evaluate("(n)=>getComputedStyle(n).animationName"))
                    capture(page,"rep-bottom-sheet.png")
                    sheet.get_by_role("button",name="إغلاق",exact=True).click()
                    expect(sheet).not_to_be_visible()
                    page.emulate_media(reduced_motion="reduce")
                    picker.click()
                    expect(sheet).to_be_visible()
                    self.assertEqual("none",sheet.evaluate("(n)=>getComputedStyle(n).animationName"))
                    sheet.press("Escape")
                    expect(sheet).not_to_be_visible()
                    page.emulate_media(reduced_motion="no-preference")
                    proof["mobile_bottom_sheet_and_reduced_motion"]=True
                    self.assertIn(8,page.evaluate("window.__madarTestHaptics||[]"))
                    proof["touch_haptic_api_supported_path"]=True
                    collection.locator("select[name=customer]").select_option(c.rep_customer)
                    statement="/customers/"+c.rep_customer+"/statement"
                    before=fixture.get(statement)["balance"]
                    expect(collection.locator(".madar-receipt-snapshot")).to_have_attribute("data-amount-minor",str(before))
                    collection.locator("input[name=amount]").fill("٢٥")
                    expect(collection.locator("input[name=amount]")).to_have_value("25")
                    expect(collection.locator(".madar-receipt-projection")).to_have_attribute("data-amount-minor",str(before-2500))
                    collection.get_by_role("searchbox",name="بحث عميل التحصيل").fill("متجر النور")
                    expect(collection.locator("select[name=customer]")).to_have_value(c.rep_customer)
                    expect(collection.locator("select[name=customer] option[value='"+client_b+"']")).to_have_count(1)
                    collection.locator("select[name=customer]").select_option(client_b)
                    expect(collection.locator("select[name=customer]")).to_have_value(c.rep_customer)
                    expect(collection.locator("input[name=amount]")).to_have_value("25")
                    capture(page,"rep-receipt-account-projection.png")
                    proof["receipt_scoped_account_and_arabic_amount_projection_minor"]=before-2500
                    navigate(page,"customers")
                    navigate(page,"finance")
                    expect(collection.locator("input[name=amount]")).to_have_value("25")
                    page.locator(".operating-actions [data-action=collect]").click()
                    expect(collection.locator("input[name=amount]")).to_have_value("25")
                    capture(page,"rep-collection.png")
                    statement="/customers/"+c.rep_customer+"/statement"
                    before=fixture.get(statement)["balance"]
                    receipt_route="**/api/v1/companies/*/customers/"+c.rep_customer+"/receipts"
                    held_receipt=[]
                    def hold_receipt(route):held_receipt.append(route)
                    page.route(receipt_route,hold_receipt)
                    submit=collection.get_by_role("button",name="تسجيل تحصيل",exact=True)
                    confirmed_before=page.evaluate("(window.__madarTestHaptics||[]).filter(Array.isArray).length")
                    submit.click()
                    expect(submit).to_be_disabled()
                    expect(submit).to_have_attribute("aria-busy","true")
                    self.assertNotIn("تم تسجيل التحصيل",page.locator("#notice").inner_text())
                    self.assertEqual(before,fixture.get(statement)["balance"])
                    self.assertEqual(confirmed_before,page.evaluate("(window.__madarTestHaptics||[]).filter(Array.isArray).length"))
                    self.assertEqual(1,len(held_receipt))
                    capture(page,"rep-receipt-pending.png")
                    with page.expect_response(lambda r:r.url.endswith("/customers/"+c.rep_customer+"/receipts") and r.request.method=="POST") as response:
                        held_receipt[0].continue_()
                    self.assertTrue(response.value.ok,response.value.text())
                    page.unroute(receipt_route,hold_receipt)
                    expect(page.locator("#notice")).to_contain_text("تم تسجيل التحصيل")
                    self.assertEqual(before-2500,fixture.get(statement)["balance"])
                    self.assertEqual(confirmed_before+1,page.evaluate("(window.__madarTestHaptics||[]).filter(Array.isArray).length"))
                    proof["financial_pending_no_optimistic_success"]=True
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

