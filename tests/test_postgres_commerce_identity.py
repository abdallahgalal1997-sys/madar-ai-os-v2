"""Native isolated C14 identity acceptance."""
import json,os,unittest
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from uuid import uuid4
from madar import blanca_gateway
import test_postgres_http_staging as fixtures

@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test','isolated PostgreSQL required')
class CommerceIdentityTests(unittest.TestCase):
    def setUp(self):
        c=fixtures.PostgresHTTPTests('test_company_bound_partial_return_and_cash_refund');self.c=c
        self.addCleanup(c.doCleanups);c.setUp(procurement_staff=True)
        self.path=c.company_b;self.company=self.path.rsplit('/',1)[-1]
        c.stop();self.assertEqual(36,c.pg.initialize_opening_balances(c.dsn,c.schema))
        self.assertEqual(37,c.pg.initialize_commerce_identity(c.dsn,c.schema))
        self.assertEqual(37,c.pg.initialize_commerce_identity(c.dsn,c.schema))
        if getattr(self,"finance_schema",False):
            self.assertEqual(38,c.pg.initialize_affiliate_finance(c.dsn,c.schema))
            self.assertEqual(38,c.pg.initialize_affiliate_finance(c.dsn,c.schema))
        if getattr(self,'automation_schema',False):
            self.assertEqual(39,c.pg.initialize_affiliate_automation(c.dsn,c.schema))
            self.assertEqual(39,c.pg.initialize_affiliate_automation(c.dsn,c.schema))
        if getattr(self,'mutation_schema',False):
            self.assertEqual(40,c.pg.initialize_native_push(c.dsn,c.schema))
            self.assertEqual(41,c.pg.initialize_public_mutation_intents(c.dsn,c.schema))
            self.assertEqual(41,c.pg.initialize_public_mutation_intents(c.dsn,c.schema))
        c.start();c.configure_sales_writers()
        self.owner=c.login('approval');master=c.login('master')
        workflow='/master'+self.path+'/workflow';state=c.request(workflow,master)[0]
        draft=c.request(workflow+'/draft',master,data={'expected_version':state['active']['version'],'expected_draft':state['draft']['id'] if state['draft'] else None,'approval':False,'fulfillment':True})[0]['draft']
        c.request(workflow+'/publish',master,data={'draft_id':draft['id']})
        self.product=c.request(self.path+'/products',self.owner,data={'name':'Synthetic signup product','price':1000,'stock':8},key=uuid4())[0]['id']
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            self.service=c.pg.one(db,"SELECT user_id FROM members WHERE company=%s AND role='owner'",self.company)['user_id']
        self.config=c.database.parent/'company-sales.json';c.stop();self.start()
    def start(self):
        c=self.c;gateway=blanca_gateway.BlancaGateway(c.dsn,c.schema,self.company,self.service,{})
        c.start(sales_write_config=self.config,blanca_pilot=gateway)
    def req(self,path,data=None,cookie='',status=200,origin=None,key=None):
        c=self.c;headers={'Cookie':cookie}
        if data is not None:headers.update({'Content-Type':'application/json','Origin':c.server.origin if origin is None else origin})
        if key:headers['Idempotency-Key']=str(key)
        with closing(HTTPConnection('127.0.0.1',c.server.server_port,timeout=12)) as h:
            h.request('GET' if data is None else 'POST','/api/v1/blanca'+path,json.dumps(data) if data is not None else None,headers)
            r=h.getresponse();result=json.loads(r.read());self.assertEqual(status,r.status,result)
            return result,r.getheader('Set-Cookie','').split(';')[0]
    def login(self,email,status=200):
        return self.req('/login',{'email':email,'password':fixtures.PASSWORD},status=status)[1]
    def registration(self,email='signup-buyer@example.test',phone='01066667777',kind='both'):
        return {'name':'Synthetic signup buyer','email':email,'password':fixtures.PASSWORD,'phone':phone,'address':'Synthetic address','kind':kind}
    def test_registration_review_checkout_restart_disable(self):
        c=self.c;owner=self.login('approval@example.test')
        self.assertFalse(self.req('/catalog')[0]['signup_enabled'])
        self.req('/register',self.registration(),status=403)
        self.req('/management/identity/policy',{'signup_enabled':True,'expected_revision':0},cookie=owner)
        self.req('/management/identity/policy',{'signup_enabled':False,'expected_revision':0},cookie=owner,status=409)
        self.req('/register',self.registration(),origin='https://foreign.invalid',status=403)
        self.req('/register',{**self.registration(),'customer':c.customer},status=400)
        self.req('/register',self.registration('approval@example.test'))
        reg=self.registration()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=[f.result()[0] for f in [pool.submit(self.req,'/register',reg) for _ in range(2)]]
        self.assertEqual([{'status':'received'}]*2,results)
        logged=self.login(reg['email']);self.assertEqual('pending',self.req('/account',cookie=logged)[0]['identity_status'])
        order={'lines':[{'product':self.product,'qty':2,'expected_unit_price':900}]}
        self.req('/checkout',order,cookie=logged,key=uuid4(),status=403)
        self.req('/affiliate/apply',{'name':'pending'},cookie=logged,key=uuid4(),status=403)
        rows=self.req('/management/identity',cookie=owner)[0]['identities'];self.assertEqual(1,len(rows))
        target=rows[0]['user_id'];review='/management/identity/'+target+'/review'
        self.req('/management/identity',cookie=logged,status=403)
        self.req(review,{'action':'approve_new','expected_revision':1,'confirm':False},cookie=owner,status=400)
        self.req(review,{'action':'approve_new','expected_revision':1,'confirm':True},cookie=owner)
        self.req('/management/products/'+self.product,{'published':True,'online_price':900,'collection':'TEST','description':'Synthetic','image_url':'','expected_revision':0},cookie=owner,key=uuid4())
        key=uuid4();first=self.req('/checkout',order,cookie=logged,key=key)[0]
        self.assertEqual(1800,first['total']);self.assertEqual(first,self.req('/checkout',order,cookie=logged,key=key)[0])
        self.req('/affiliate/apply',{'name':'Synthetic partner'},cookie=logged,key=uuid4())
        self.assertEqual('pending',self.req('/affiliate',cookie=logged)[0]['status'])
        self.req('/management/partners/'+target,{'status':'active','rate_bps':2000,'expected_revision':1},cookie=owner,key=uuid4())
        code=self.req('/affiliate',cookie=logged)[0]['code']
        before=self.req('/orders',cookie=logged)[0]['orders'];self.assertEqual(1,len(before))
        c.stop();self.start()
        self.assertEqual(before,self.req('/orders',cookie=logged)[0]['orders'])
        customer=self.req('/management/identity',cookie=owner)[0]['identities'][0]['customer']
        c.request(c.company_a+'/customers/'+customer+'/statement',c.login('direct'),status=404)
        self.req(review,{'action':'disable','expected_revision':2,'confirm':True},cookie=owner)
        self.req('/account',cookie=logged,status=401);self.login(reg['email'],status=403)
        from madar import postgres_affiliate,core
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db),self.assertRaises(core.Problem) as denied:
            postgres_affiliate.resolve(db,self.company,code)
        self.assertEqual(404,denied.exception.status)
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            self.assertEqual('disabled',c.pg.one(db,'SELECT status FROM commerce_identities WHERE user_id=%s',target)['status'])
            self.assertEqual(0,c.pg.one(db,'SELECT count(*) AS n FROM sessions WHERE user_id=%s',target)['n'])
    def test_link_and_rate_limit(self):
        c=self.c;owner=self.login('approval@example.test')
        self.req('/management/identity/policy',{'signup_enabled':True,'expected_revision':0},cookie=owner)
        existing=c.request(self.path+'/customers',self.owner,data={'name':'Review existing','phone':'01088889999','address':'Synthetic'},key=uuid4())[0]['id']
        reg=self.registration('link-review@example.test','01088889999','customer')
        self.req('/register',reg)
        target=self.req('/management/identity',cookie=owner)[0]['identities'][0]['user_id']
        review='/management/identity/'+target+'/review'
        self.req(review,{'action':'approve_new','expected_revision':1,'confirm':True},cookie=owner,status=409)
        self.req(review,{'action':'link_existing','customer':c.customer,'expected_revision':1,'confirm':True},cookie=owner,status=404)
        self.req(review,{'action':'link_existing','customer':existing,'expected_revision':1,'confirm':True},cookie=owner)
        self.assertTrue(self.req('/account',cookie=self.login(reg['email']))[0]['customer_linked'])
        for _ in range(8):self.login('nonexistent@example.test',status=401)
        self.login('nonexistent@example.test',status=429)
        c.stop();self.start();self.login('nonexistent@example.test',status=429)
    def test_browser_registration_review_and_order(self):
        from playwright.sync_api import sync_playwright,expect
        c=self.c;owner=self.login('approval@example.test')
        self.req('/management/identity/policy',{'signup_enabled':True,'expected_revision':0},cookie=owner)
        self.req('/management/products/'+self.product,{'published':True,'online_price':900,'collection':'TEST','description':'Synthetic only','image_url':'','expected_revision':0},cookie=owner,key=uuid4())
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],args=['--no-sandbox','--no-proxy-server'])
            buyer=browser.new_page();buyer.goto(c.server.origin+'/blanca')
            f=buyer.locator('#registration');expect(f).to_be_visible()
            for k,v in self.registration().items():
                if k=='kind':f.locator('[name=kind]').select_option(v)
                else:f.locator('[name='+k+']').fill(v)
            f.get_by_role('button',name='إرسال طلب التسجيل').click();expect(buyer.locator('#notice')).to_contain_text('ينتظر مراجعة')
            admin=browser.new_page();admin.goto(c.server.origin+'/blanca/manage')
            admin.locator('#login input[name=email]').fill('approval@example.test')
            admin.locator('#login input[name=password]').fill(fixtures.PASSWORD)
            admin.locator('#login button').click()
            row=admin.locator('#identity-management section.panel').filter(has=admin.get_by_role('heading',name='Synthetic signup buyer',exact=True))
            expect(row).to_be_visible();row.locator('input[name=confirm]').first.check()
            row.get_by_role('button',name='اعتماد حساب جديد').click();expect(row).to_contain_text('active')
            buyer.locator('#login input[name=email]').fill(self.registration()['email'])
            buyer.locator('#login input[name=password]').fill(fixtures.PASSWORD);buyer.locator('#login button').click()
            expect(buyer.locator('#signed')).to_be_visible()
            buyer.locator('article.product').filter(has=buyer.get_by_role('heading',name='Synthetic signup product')).get_by_role('button',name='أضيفي للحقيبة').click()
            buyer.locator('#checkout').click();expect(buyer.locator('#notice')).to_contain_text('تم إنشاء طلب الاختبار')
            expect(buyer.locator('#orders .record')).to_have_count(1)
            row.locator('input[name=confirm]').first.check();row.get_by_role('button',name='إيقاف الحساب').click()
            expect(row).to_contain_text('disabled')
            expect(buyer.locator('#login')).to_be_visible(timeout=25000)
            expect(buyer.locator('#orders .record')).to_have_count(0)
            browser.close()
