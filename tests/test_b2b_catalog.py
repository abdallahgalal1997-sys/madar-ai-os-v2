"""B2B contract: company-bound wholesale prices for a reviewed linked customer.
All identities and values are synthetic. No public launch or new sales engine.
"""
import unittest
from uuid import uuid4
from contextlib import closing
from psycopg.conninfo import make_conninfo
from madar import core, postgres_tenant
from test_postgres_public_mutations import ScopedMutationTests


class PrivateB2BCatalogTests(unittest.TestCase):
    def test_private_catalog_requires_approved_wholesale_customer(self):
        fixture = ScopedMutationTests("test_scoped_last_stock_replay_price_and_role_denial")
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        c=fixture.c
        owner=fixture.login("approval@example.test")
        fixture.publish(owner)
        wholesale, linked=fixture.buyer(owner,"b2b-approved@example.test","01013555551")
        retail, other=fixture.buyer(owner,"b2b-retail@example.test","01013555552")
        product=fixture.product
        company=fixture.company
        c.request(fixture.path+"/products/"+product+"/commercial",fixture.owner,
                  data={"pack_size":12,"wholesale_price":700,"retail_price":1000,"revision":0},key=uuid4())
        c.request(fixture.path+"/customers/"+linked["customer"]+"/commercial",fixture.owner,
                  data={"price_tier":"wholesale"},key=uuid4())
        public=fixture.req("/catalog")[0]
        self.assertEqual(900,next(p["price"] for p in public["products"] if p["id"]==product))
        reader=c.server.blanca_pilot.public_reader
        self.assertTrue(callable(getattr(reader,"b2b_catalog",None)),"MADAR-B2B-CATALOG")
        def token(cookie):
            return cookie.split("=",1)[1]
        quote=reader.b2b_catalog(token(wholesale))
        item=next(p for p in quote["products"] if p["id"]==product)
        self.assertEqual(700,item["price"])
        self.assertEqual(12,item["pack_size"])
        self.assertNotIn("retail_price",item)
        self.assertNotIn("wholesale_price",item)
        self.assertNotIn("customer",quote)
        for who in (token(retail),token(owner),""):
            with self.assertRaises(core.Problem) as err:
                reader.b2b_catalog(who)
            self.assertIn(err.exception.status,(401,403))
        dsn=make_conninfo(c.dsn,**fixture.public_credentials)
        with closing(c.pg.connect(dsn,c.schema)) as db,postgres_tenant.tenant_transaction(db,c.schema,company):
            with self.assertRaises(c.pg.DatabaseError):
                db.execute("SELECT wholesale_price FROM commercial_products")
        # Revoking the owner's price tier takes effect immediately in the same session.
        c.request(fixture.path+"/customers/"+linked["customer"]+"/commercial",fixture.owner,
                  data={"price_tier":"standard"},key=uuid4())
        with self.assertRaises(core.Problem) as err:
            reader.b2b_catalog(token(wholesale))
        self.assertIn(err.exception.status,(401,403))
        c.request(fixture.path+"/customers/"+linked["customer"]+"/commercial",fixture.owner,
                  data={"price_tier":"wholesale"},key=uuid4())
        fixture.req("/logout",{},cookie=wholesale)
        with self.assertRaises(core.Problem) as err:
            reader.b2b_catalog(token(wholesale))
        self.assertIn(err.exception.status,(401,403))


class WholesaleJourneyTests(unittest.TestCase):
    def fixture(self):
        fixture=ScopedMutationTests("test_scoped_last_stock_replay_price_and_role_denial")
        self.addCleanup(fixture.doCleanups);fixture.setUp()
        owner=fixture.login("approval@example.test");fixture.publish(owner)
        wholesale,linked=fixture.buyer(owner,"journey-b2b@example.test","01013555561")
        retail,other=fixture.buyer(owner,"journey-retail@example.test","01013555562")
        c=fixture.c;product=fixture.product
        c.request(fixture.path+"/products/"+product+"/commercial",fixture.owner,
                  data={"pack_size":12,"wholesale_price":700,"retail_price":1000,"revision":0},key=uuid4())
        c.request(fixture.path+"/customers/"+linked["customer"]+"/commercial",fixture.owner,
                  data={"price_tier":"wholesale"},key=uuid4())
        return fixture,owner,wholesale,linked,retail

    def test_http_wholesale_checkout(self):
        f,owner,wholesale,linked,retail=self.fixture()
        c=f.c;company=f.company;product=f.product
        try:
            data=f.req("/b2b/catalog",cookie=wholesale)[0]
        except AssertionError as exc:
            self.fail("MADAR-B2B-HTTP: "+str(exc))
        item=next(p for p in data["products"] if p["id"]==product)
        self.assertEqual((700,12,8),(item["price"],item["pack_size"],item["available"]))
        for cookie,status in (("",401),(retail,403),(owner,403)):
            f.req("/b2b/catalog",cookie=cookie,status=status)
        self.assertEqual(900,f.req("/catalog")[0]["products"][0]["price"])
        payload={"lines":[{"product":product,"qty":2,"expected_unit_price":700}]}
        f.req("/b2b/checkout",payload,cookie=retail,key=uuid4(),status=403)
        stale={"lines":[{"product":product,"qty":2,"expected_unit_price":900}]}
        self.assertEqual("sales_price_changed",f.req("/b2b/checkout",stale,cookie=wholesale,key=uuid4(),status=409)[0]["error"])
        f.req("/b2b/checkout",{**payload,"referral":"a"*32},cookie=wholesale,key=uuid4(),status=400)
        f.req("/b2b/checkout",payload,cookie=wholesale,key=uuid4(),origin="https://foreign.invalid",status=403)
        key=uuid4();first=f.req("/b2b/checkout",payload,cookie=wholesale,key=key)[0]
        self.assertEqual(1400,first["total"])
        self.assertEqual(first,f.req("/b2b/checkout",payload,cookie=wholesale,key=key)[0])
        f.req("/checkout",payload,cookie=wholesale,key=key,status=409)
        f.req("/b2b/checkout",payload,cookie=wholesale,key=uuid4(),status=200)
        self.assertEqual(4,f.req("/catalog")[0]["products"][0]["available"])
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            row=c.pg.one(db,"""SELECT o.total,l.list_price,l.price_tier,o.qty
                FROM sales_documents d JOIN sales_document_lines l ON l.company=d.company AND l.document=d.id
                JOIN orders o ON o.company=l.company AND o.id=l.order_id WHERE d.company=%s AND d.id=%s""",company,first["id"])
            self.assertEqual((1400,700,"wholesale",2),(row["total"],row["list_price"],row["price_tier"],row["qty"]))
            self.assertEqual(2,c.pg.one(db,"SELECT count(*) AS n FROM online_orders WHERE company=%s",company)["n"])
            self.assertEqual(4,c.pg.one(db,"SELECT reserved FROM products WHERE company=%s AND id=%s",company,product)["reserved"])
        dsn=make_conninfo(c.dsn,**f.execution_credentials)
        with closing(c.pg.connect(dsn,c.schema)) as db,postgres_tenant.tenant_transaction(db,c.schema,company,writable=True):
            result=c.pg.one(db,"SELECT * FROM public_exec_wholesale_price(%s,%s)",company,product)
            self.assertEqual((False,None),(result["allowed"],result["price"]))
        with closing(c.pg.connect(dsn,c.schema)) as db,postgres_tenant.tenant_transaction(db,c.schema,company,writable=True):
            with self.assertRaises(c.pg.DatabaseError):
                db.execute("SELECT wholesale_price FROM commercial_products")
        c.request(f.path+"/customers/"+linked["customer"]+"/commercial",f.owner,
                  data={"price_tier":"standard"},key=uuid4())
        f.req("/b2b/catalog",cookie=wholesale,status=403)
        f.req("/b2b/checkout",payload,cookie=wholesale,key=key,status=403)
        self.assertEqual(4,f.req("/catalog")[0]["products"][0]["available"])

    def test_browser_wholesale_purchase_then_logout(self):
        import os
        if os.environ.get("MADAR_BROWSER_TEST")!="1":self.skipTest("opt-in browser test")
        from playwright.sync_api import sync_playwright
        from test_postgres_http_staging import PASSWORD
        f,owner,wholesale,linked,retail=self.fixture();c=f.c
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ["CHROMIUM_PATH"],args=["--no-sandbox","--no-proxy-server"])
            try:
                page=browser.new_page(viewport={"width":390,"height":844})
                errors=[];page.on("pageerror",lambda err:errors.append(str(err)))
                page.goto(c.server.origin+"/blanca/b2b")
                page.locator("#login input[name=email]").fill("journey-b2b@example.test")
                page.locator("#login input[name=password]").fill(PASSWORD)
                page.locator("#login button").click()
                page.locator("#products .product").first.wait_for()
                self.assertIn("12",page.locator("#products .product").first.inner_text())
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth<=innerWidth+2"))
                screenshots=os.environ.get("MADAR_SCREENSHOTS")
                if screenshots:
                    from pathlib import Path
                    path=Path(screenshots);path.mkdir(parents=True,exist_ok=True)
                    page.screenshot(path=str(path/"b2b-wholesale-catalog.png"),full_page=True)
                page.locator("#products .product button").first.click()
                self.assertFalse(page.locator("#checkout").is_disabled())
                with page.expect_response(lambda r:r.url.endswith("/api/v1/blanca/b2b/checkout")) as posted:
                    page.locator("#checkout").click()
                self.assertEqual(200,posted.value.status)
                self.assertEqual(700,posted.value.json()["total"])
                page.locator("#notice").get_by_text("تم إنشاء طلب الاختبار",exact=False).wait_for()
                page.locator("#logout").click()
                page.locator("#login").wait_for(state="visible")
                self.assertTrue(page.locator("#store").is_hidden())
                self.assertEqual(0,page.locator("#products .product").count())
                page.locator("#login input[name=email]").fill("journey-retail@example.test")
                page.locator("#login input[name=password]").fill(PASSWORD)
                page.locator("#login button").click()
                page.locator("#notice").get_by_text("أسعار الجملة متاحة فقط",exact=False).wait_for()
                self.assertTrue(page.locator("#store").is_hidden())
                self.assertEqual(0,page.locator("#products .product").count())
                self.assertFalse(errors,errors)
            finally:
                browser.close()
