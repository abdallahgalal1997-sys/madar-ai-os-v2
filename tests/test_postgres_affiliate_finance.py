"""Native staged financial accrual, cash recording and return recovery."""
import os,unittest
from contextlib import closing
from uuid import uuid4
from madar import treasury
import test_postgres_commerce_identity as fixture

@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test','isolated PostgreSQL required')
class AffiliateFinanceTests(unittest.TestCase):
    finance_schema=True
    setUp=fixture.CommerceIdentityTests.setUp
    start=fixture.CommerceIdentityTests.start
    req=fixture.CommerceIdentityTests.req
    login=fixture.CommerceIdentityTests.login
    registration=fixture.CommerceIdentityTests.registration

    def test_reviewed_commission_cash_payout_and_return_recovery(self):
        c=self.c;owner=self.login('approval@example.test')
        self.req('/management/identity/policy',{'signup_enabled':True,'expected_revision':0},cookie=owner)
        buyer_reg=self.registration('finance-buyer@example.test','01033334444','customer')
        partner_reg=self.registration('finance-partner@example.test','01033335555','partner')
        self.req('/register',buyer_reg);self.req('/register',partner_reg)
        records=self.req('/management/identity',cookie=owner)[0]['identities']
        for r in records:self.req('/management/identity/'+r['user_id']+'/review',{'action':'approve_new','expected_revision':1,'confirm':True},cookie=owner)
        partner=next(r['user_id'] for r in records if r['email']==partner_reg['email'])
        buyer=self.login(buyer_reg['email']);partner_cookie=self.login(partner_reg['email'])
        self.req('/affiliate/apply',{'name':'Synthetic finance partner'},cookie=partner_cookie,key=uuid4())
        self.req('/management/partners/'+partner,{'status':'active','rate_bps':2000,'expected_revision':1},cookie=owner,key=uuid4())
        code=self.req('/affiliate',cookie=partner_cookie)[0]['code']
        self.req('/management/products/'+self.product,{'published':True,'online_price':900,'collection':'TEST','description':'Synthetic','image_url':'','expected_revision':0},cookie=owner,key=uuid4())
        order=self.req('/checkout',{'lines':[{'product':self.product,'qty':2,'expected_unit_price':900}],'referral':code},cookie=buyer,key=uuid4())[0]
        doc=next(r for r in c.request(self.path,self.owner)[0]['order_documents'] if r['id']==order['id'])
        line=self.path+'/orders/'+doc['first_line']
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):cash_before=treasury.cash_balance(db,self.company,postgres=True)
        for action,data in [('ready',{}),('ship',{}),('deliver',{'recipient':'Synthetic','receipt_amount':1800})]:
            c.request(line+'/'+action,self.owner,data=data,key=uuid4())
        def dash():return self.req('/affiliate',cookie=partner_cookie)[0]
        self.assertEqual(360,dash()['estimated_commission']);self.assertEqual(0,dash()['available_to_request'])
        base='/management/finance';reconcile=base+'/partners/'+partner+'/reconcile'
        def call(path,data,**kw):return self.req(path,data,cookie=owner,key=kw.pop('key',uuid4()),**kw)[0]
        call(reconcile,{'confirm':True},status=403)
        if getattr(self,'automation_schema',False):
            self.assertFalse(self.req(base,cookie=owner)[0]['policy']['automatic_reconciliation'])
        automatic=getattr(self,'automation_schema',False)
        opt={'automatic_reconciliation':True} if automatic else {}
        call(base+'/policy',{'enabled':True,'review_days':1,'expected_revision':0,**opt})
        self.assertEqual(0,call(reconcile,{'confirm':True})['booked'])
        self.req('/affiliate/payouts',{'amount':100},cookie=partner_cookie,key=uuid4(),status=409)
        call(base+'/policy',{'enabled':True,'review_days':0,'expected_revision':1,**opt})
        def wait_for(field,value):
            import time
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                if dash()['financial_position'][field]==value:return
                time.sleep(.3)
            self.fail('Automatic reconciliation did not reach '+field)
        if automatic:
            wait_for('booked',360)
            self.assertEqual(0,dash()['financial_position']['paid'])

        key=uuid4();first=call(reconcile,{'confirm':True},key=key)
        self.assertEqual(first,call(reconcile,{'confirm':True},key=key))
        self.assertEqual((360,360),(first['booked'],first['available']))
        # The same finance writer is verified using its actual limited database login.
        from madar import postgres_affiliate_finance as finance,core
        writer=c.server.postgres_runtime.sales_writer
        other=c.company_a.rsplit('/',1)[-1]
        with writer.locked_company(other) as db:
            self.assertEqual(0,c.pg.one(db,'SELECT count(*) AS n FROM affiliate_financial_entries WHERE company=%s',self.company)['n'])
            db.execute("SELECT set_config('madar.company',%s,true)",(self.company,))
            self.assertEqual(0,c.pg.one(db,'SELECT count(*) AS n FROM affiliate_financial_entries')['n'])
        with self.assertRaises(c.pg.DatabaseError),writer.locked_company(self.company) as db:
            db.execute("UPDATE affiliate_finance_policies SET review_days=5 WHERE company=%s",(self.company,))
            # RLS can silently reject UPDATE; force a forbidden INSERT instead.
            db.execute("INSERT INTO affiliate_financial_entries(company,id,partner,document,kind,amount,debit,credit,actor) VALUES (%s,%s,%s,%s,'affiliate_accrual',1,'AFFILIATE_EXPENSE','AFFILIATE_PAYABLE',%s)",(self.company,str(uuid4()),partner,order['id'],self.service))
        with self.assertRaises(core.Problem) as denied:
            finance.reconcile(c.dsn,c.schema,other,self.service,partner,str(uuid4()),{'confirm':True},writer=writer)
        self.assertIn(denied.exception.status,(403,404))
        self.req(reconcile,{'confirm':True},cookie=partner_cookie,key=uuid4(),status=404)
        request=self.req('/affiliate/payouts',{'amount':300},cookie=partner_cookie,key=uuid4())[0]
        self.req('/affiliate/payouts',{'amount':100},cookie=partner_cookie,key=uuid4(),status=409)
        payout=base+'/payouts/'+request['id']
        call(payout+'/pay',{'confirm':True},status=409)
        from playwright.sync_api import sync_playwright,expect
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],args=['--no-sandbox','--no-proxy-server'])
            page=browser.new_page();page.goto(c.server.origin+'/blanca/manage')
            page.locator('#login input[name=email]').fill('approval@example.test');page.locator('#login input[name=password]').fill(fixture.fixtures.PASSWORD)
            page.locator('#login button').click()
            panel=page.locator('#affiliate-finance')
            row=panel.locator('.record').filter(has_text=request['id'])
            expect(row).to_be_visible()
            form=row.locator('form').filter(has=page.get_by_role('button',name='اعتماد الصرف'))
            form.locator('input[name=confirm]').check()
            form.get_by_role('button',name='اعتماد الصرف').click()
            expect(row).to_contain_text('approved')
            browser.close()
        key=uuid4();paid=call(payout+'/pay',{'confirm':True},key=key)
        self.assertEqual(paid,call(payout+'/pay',{'confirm':True},key=key))
        self.assertEqual('paid',paid['status']);call(payout+'/pay',{'confirm':True},status=409)
        self.assertEqual(60,dash()['available_to_request'])
        returned=c.request(line+'/returns',self.owner,data={'qty':1},key=uuid4())[0]
        c.request(self.path+'/returns/'+returned['id']+'/approve',self.owner,data={},key=uuid4())
        c.request(self.path+'/returns/'+returned['id']+'/receive',self.owner,data={'sellable_qty':1},key=uuid4())
        self.assertEqual(180,dash()['estimated_commission']);self.assertEqual(0,dash()['available_to_request'])
        if automatic:wait_for('recoverable',120)
        pos=call(reconcile,{'confirm':True})
        self.assertEqual((180,300,0,120),(pos['booked'],pos['paid'],pos['payable'],pos['recoverable']))
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            entries=c.pg.rows(db,"SELECT kind,debit,credit,amount FROM affiliate_financial_entries WHERE company=%s ORDER BY created,id",self.company)
            self.assertCountEqual([('affiliate_accrual','AFFILIATE_EXPENSE','AFFILIATE_PAYABLE',360),('affiliate_payout','AFFILIATE_PAYABLE','CASH',300),('affiliate_reversal','AFFILIATE_PAYABLE','AFFILIATE_EXPENSE',60),('affiliate_reversal','AFFILIATE_RECOVERABLE','AFFILIATE_EXPENSE',120)],[(r['kind'],r['debit'],r['credit'],r['amount']) for r in entries])
            self.assertEqual(4,c.pg.one(db,"SELECT COUNT(*) AS n FROM journal WHERE company=%s AND kind LIKE %s",self.company,'affiliate_%')['n'])
            self.assertEqual(cash_before+1500,treasury.cash_balance(db,self.company,postgres=True))
        if automatic:
            with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
                self.assertEqual(3,c.pg.one(db,"SELECT COUNT(*) AS n FROM outbox WHERE event IN ('affiliate_accrual','affiliate_reversal') AND payload::jsonb->>'company'=%s AND payload::jsonb->>'automatic'='true'",self.company)['n'])
        from madar import postgres_write
        with self.assertRaises(c.pg.DatabaseError),closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            postgres_write._post_journal(db,self.company,'affiliate_accrual',str(uuid4()),'AFFILIATE_EXPENSE','AFFILIATE_PAYABLE',1)
        with self.assertRaises(c.pg.DatabaseError),closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute("UPDATE affiliate_payout_requests SET status='rejected' WHERE company=%s AND id=%s",(self.company,request['id']))
        if automatic:
            # Unallocated refund must suspend commission entitlement, even with worker enabled.
            with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
                customer=c.pg.one(db,'SELECT customer FROM sales_documents WHERE company=%s AND id=%s',self.company,order['id'])['customer']
            c.request(self.path+'/customers/'+customer+'/refunds',self.owner,data={'amount':100,'reason':'Synthetic refund hold'},key=uuid4())
            self.assertTrue(dash()['financial_position']['refund_hold'])
            self.assertEqual(0,finance.collect_due(c.server.postgres_runtime.sales_writer,self.company))
            self.assertEqual(120,dash()['financial_position']['recoverable'])
            call(reconcile,{'confirm':True},status=409)
            call(base+'/policy',{'enabled':False,'review_days':0,'expected_revision':2,'automatic_reconciliation':False})
            self.assertEqual(0,finance.collect_due(c.server.postgres_runtime.sales_writer,self.company))
        report=c.request(self.path+'/reconciliation',self.owner)[0]
        self.assertEqual(0,report['count'],report)
        c.stop();self.start()
        self.assertEqual(120,dash()['financial_position']['recoverable'])
        # Recover the actual post-payout ledger on the independent disposable cluster.
        import hashlib,tempfile
        from pathlib import Path
        from psycopg import sql
        from madar import postgres_recovery,postgres_affiliate_finance as finance,reconciliation
        c.stop()
        target=os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        def cleanup_target():
            with closing(c.pg.connect(target,c.schema)) as db,c.pg.write(db):
                db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(c.schema)))
        self.addCleanup(cleanup_target)
        def state(db):
            tables=c.pg.rows(db,"SELECT table_name FROM information_schema.tables WHERE table_schema=current_schema() AND table_type='BASE TABLE' ORDER BY table_name")
            result={}
            for row in tables:
                name=row['table_name']
                if name in ('sessions','tenant_bindings','native_push_tokens','public_mutation_intents'):continue
                digest=hashlib.sha256();count=0
                for value in db.execute(sql.SQL('SELECT to_jsonb(t)::text AS value FROM {} t ORDER BY to_jsonb(t)::text COLLATE "C"').format(sql.Identifier(name))):
                    digest.update(value['value'].encode()+b'\n');count+=1
                result[name]=(count,digest.hexdigest())
            return result
        def generic_policies(db):
            return c.pg.rows(db,'''SELECT tablename,policyname,permissive,cmd,roles::text,qual,with_check
                FROM pg_policies WHERE schemaname=current_schema() AND roles=ARRAY['public'::name]
                ORDER BY tablename,policyname''')
        with tempfile.TemporaryDirectory() as directory:
            archive=Path(directory)/'affiliate038.dump'
            with closing(c.pg.connect(c.dsn,c.schema)) as db:
                before=state(db);policies=generic_policies(db);expected=finance.position(db,self.company,partner)
                cash=treasury.cash_balance(db,self.company,postgres=True)
                extra=['--exclude-table-data='+c.schema+'.'+t for t in ('native_push_tokens','public_mutation_intents') if c.pg.one(db,'SELECT to_regclass(%s) IS NOT NULL AS present',t)['present']]
                postgres_recovery._native(db,'pg_dump','--format=custom','--no-owner','--no-privileges',
                    '--schema='+c.schema,'--exclude-table-data='+c.schema+'.sessions',
                    '--exclude-table-data='+c.schema+'.tenant_bindings',*extra,'--file='+str(archive))
            self.assertGreater(postgres_recovery.restore_unbound_staging_snapshot(c.dsn,target,c.schema,archive),0)
            with closing(c.pg.connect(target,c.schema)) as db:
                self.assertEqual(before,state(db))
                self.assertEqual(policies,generic_policies(db))
                self.assertEqual(0,c.pg.one(db,"SELECT count(*) AS n FROM pg_policies WHERE schemaname=current_schema() AND roles<>ARRAY['public'::name]")['n'])
                self.assertEqual(expected,finance.position(db,self.company,partner))
                self.assertEqual(cash,treasury.cash_balance(db,self.company,postgres=True))
                self.assertEqual(0,reconciliation.report(db,self.company,'owner','',postgres=True)['count'])
                self.assertEqual(0,c.pg.one(db,'SELECT count(*) AS n FROM sessions')['n'])
                self.assertEqual(0,c.pg.one(db,'SELECT count(*) AS n FROM tenant_bindings')['n'])
                if getattr(self,'mutation_schema',False):
                    self.assertEqual(0,c.pg.one(db,'SELECT count(*) AS n FROM public_mutation_intents')['n'])
                    self.assertEqual(0,c.pg.one(db,'SELECT count(*) AS n FROM native_push_tokens')['n'])
                self.assertEqual(41 if getattr(self,'mutation_schema',False) else 39 if automatic else 38,c.pg.one(db,'SELECT max(version) AS n FROM storage_migrations')['n'])
        self.start()

class AffiliateAutomationTests(AffiliateFinanceTests):
    automation_schema=True

    def setUp(self):
        from unittest.mock import patch
        env=patch.dict(os.environ,{'MADAR_STAGING_AFFILIATE_AUTO':'1'})
        env.start();self.addCleanup(env.stop)
        super().setUp()
