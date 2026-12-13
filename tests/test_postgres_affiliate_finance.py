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
        call(base+'/policy',{'enabled':True,'review_days':1,'expected_revision':0})
        self.assertEqual(0,call(reconcile,{'confirm':True})['booked'])
        self.req('/affiliate/payouts',{'amount':100},cookie=partner_cookie,key=uuid4(),status=409)
        call(base+'/policy',{'enabled':True,'review_days':0,'expected_revision':1})
        key=uuid4();first=call(reconcile,{'confirm':True},key=key)
        self.assertEqual(first,call(reconcile,{'confirm':True},key=key))
        self.assertEqual((360,360),(first['booked'],first['available']))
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
        pos=call(reconcile,{'confirm':True})
        self.assertEqual((180,300,0,120),(pos['booked'],pos['paid'],pos['payable'],pos['recoverable']))
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            entries=c.pg.rows(db,"SELECT kind,debit,credit,amount FROM affiliate_financial_entries WHERE company=%s ORDER BY created,id",self.company)
            self.assertCountEqual([('affiliate_accrual','AFFILIATE_EXPENSE','AFFILIATE_PAYABLE',360),('affiliate_payout','AFFILIATE_PAYABLE','CASH',300),('affiliate_reversal','AFFILIATE_PAYABLE','AFFILIATE_EXPENSE',60),('affiliate_reversal','AFFILIATE_RECOVERABLE','AFFILIATE_EXPENSE',120)],[(r['kind'],r['debit'],r['credit'],r['amount']) for r in entries])
            self.assertEqual(4,c.pg.one(db,"SELECT COUNT(*) AS n FROM journal WHERE company=%s AND kind LIKE %s",self.company,'affiliate_%')['n'])
            self.assertEqual(cash_before+1500,treasury.cash_balance(db,self.company,postgres=True))
        from madar import postgres_write
        with self.assertRaises(c.pg.DatabaseError),closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            postgres_write._post_journal(db,self.company,'affiliate_accrual',str(uuid4()),'AFFILIATE_EXPENSE','AFFILIATE_PAYABLE',1)
        with self.assertRaises(c.pg.DatabaseError),closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute("UPDATE affiliate_payout_requests SET status='rejected' WHERE company=%s AND id=%s",(self.company,request['id']))
        report=c.request(self.path+'/reconciliation',self.owner)[0]
        self.assertEqual(0,report['count'],report)
        c.stop();self.start()
        self.assertEqual(120,dash()['financial_position']['recoverable'])
