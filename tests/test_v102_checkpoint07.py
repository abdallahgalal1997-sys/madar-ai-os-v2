import os
import unittest
from contextlib import closing
from uuid import uuid4
from madar import affiliate, core
import test_v102_checkpoint06 as previous


class AffiliateContracts(unittest.TestCase):
    def test_rate_policy_requires_explicit_value(self):
        valid={'status':'active','rate_bps':2000,'expected_revision':1}
        self.assertEqual(affiliate.partner_policy(valid),valid)
        for change in ({'rate_bps':0},{'rate_bps':True},{'rate_bps':10001},{'status':'pending'},{'expected_revision':0}):
            with self.subTest(change=change),self.assertRaises(core.Problem): affiliate.partner_policy({**valid,**change})
    def test_referral_format(self):
        self.assertEqual(affiliate.referral_code('a'*32),'a'*32)
        for code in ('unknown','a'*33,None,'A'*32):
            with self.assertRaises(core.Problem): affiliate.referral_code(code)
    def test_commission_requires_delivery_and_collection(self):
        for delivered,paid,expected in ((0,40000,0),(40000,0,0),(40000,20000,4000),(40000,50000,8000)):
            self.assertEqual(affiliate.commission(rate_bps=2000,delivered=delivered,returned=0,collected=paid)['commission'],expected)
    def test_return_and_full_return(self):
        for returned,expected in ((10000,6000),(40000,0)):
            self.assertEqual(affiliate.commission(rate_bps=2000,delivered=40000,returned=returned,collected=40000)['commission'],expected)
    def test_rounding_and_refund_hold(self):
        self.assertEqual(affiliate.commission(rate_bps=2000,delivered=999,returned=0,collected=999)['commission'],199)
        self.assertEqual(affiliate.commission(rate_bps=2000,delivered=999,returned=0,collected=999,refund_hold=True)['commission'],0)
    def test_invalid_reconciliation(self):
        for change in ({'returned':101},{'collected':-1},{'rate_bps':10001},{'delivered':True}):
            with self.assertRaises(core.Problem): affiliate.commission(**({'rate_bps':2000,'delivered':100,'returned':0,'collected':100}|change))


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_ENV')=='test','isolated PostgreSQL test DSN and MADAR_ENV=test required')
class AffiliatePostgres(unittest.TestCase):
    schema_prefix='madar_pilot_c07_'
    schema_initializer='initialize_affiliate'
    read=previous.OnlinePostgres.read
    publish=previous.OnlinePostgres.publish
    checkout=previous.OnlinePostgres.checkout
    def setUp(self):
        previous.OnlinePostgres.setUp(self)
        from madar import postgres_affiliate as service
        self.service=service
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute("INSERT INTO users(id,email,password) VALUES ('partner','partner@example.invalid','unused'),('otherpartner','otherpartner@example.invalid','unused')")
        self.service.apply(self.dsn,self.schema,'a','partner',str(uuid4()),{'name':'Partner'})
    def activate(self,rate=2000,revision=1,status='active'):
        return self.service.configure(self.dsn,self.schema,'a','owner','partner',str(uuid4()),{'status':status,'rate_bps':rate,'expected_revision':revision})
    def dashboard(self):
        return self.service.dashboard(self.dsn,self.schema,'a','partner')
    def order(self):
        return self.checkout(source='AFFILIATE',referral=self.dashboard()['code'])
    def deliver(self,order,amount=None):
        for action in ('ready','ship','deliver'):
            self.tx.advance_order_document(self.dsn,self.schema,'a','owner',order['id'],str(uuid4()),action,{'receipt_amount':amount} if action=='deliver' and amount is not None else {})
    def test_activation_and_tenant_scope(self):
        self.assertIsNone(self.dashboard()['code'])
        self.assertEqual(self.service.management(self.dsn,self.schema,'a','owner')[0]['status'],'pending')
        with self.assertRaises(core.Problem): self.service.management(self.dsn,self.schema,'a','partner')
        self.activate(); code=self.dashboard()['code']
        with self.assertRaises(core.Problem): self.service.dashboard(self.dsn,self.schema,'b','partner')
        with self.assertRaises(core.Problem): self.service.dashboard(self.dsn,self.schema,'a','otherpartner')
        self.activate(2000,2,'disabled')
        with self.assertRaises(core.Problem): self.checkout(source='AFFILIATE',referral=code)
    def test_snapshot_and_checkout_replay(self):
        self.activate(); code=self.dashboard()['code']; key=str(uuid4())
        one=self.checkout(key=key,source='AFFILIATE',referral=code)
        self.activate(3000,2)
        self.assertEqual(one,self.checkout(key=key,source='AFFILIATE',referral=code))
        self.assertEqual(self.dashboard()['orders'][0]['rate_bps'],2000)
        self.assertEqual(self.read('SELECT count(*) AS n FROM affiliate_attributions')['n'],1)
    def test_collection_and_return(self):
        self.activate(); order=self.order(); self.assertEqual(self.dashboard()['estimated_commission'],0)
        self.deliver(order,750); self.assertEqual(self.dashboard()['estimated_commission'],150)
        key=str(uuid4()); receive=lambda:self.service.receive_order(self.dsn,self.schema,'a','owner',order['id'],key,{'amount':750})
        self.assertEqual(receive(),receive()); self.assertEqual(self.dashboard()['estimated_commission'],300)
        line=self.read('SELECT order_id FROM sales_document_lines')['order_id']
        ret=self.tx.request_order_return(self.dsn,self.schema,'a','owner',line,str(uuid4()),{'qty':1})
        self.tx.advance_order_return(self.dsn,self.schema,'a','owner',ret['id'],str(uuid4()),'approve',{})
        self.tx.advance_order_return(self.dsn,self.schema,'a','owner',ret['id'],str(uuid4()),'receive',{'sellable_qty':1})
        self.assertEqual(self.dashboard()['estimated_commission'],150)
    def test_payout_request_hold_and_reject(self):
        self.activate(); order=self.order(); self.deliver(order,1500)
        key=str(uuid4()); req=lambda:self.service.request_payout(self.dsn,self.schema,'a','partner',key,{'amount':200})
        one=req(); self.assertEqual(one,req()); self.assertEqual(self.dashboard()['available_to_request'],100)
        with self.assertRaises(core.Problem): self.service.request_payout(self.dsn,self.schema,'a','partner',str(uuid4()),{'amount':101})
        self.service.reject_payout(self.dsn,self.schema,'a','owner',one['id'],str(uuid4()))
        self.assertEqual(self.dashboard()['available_to_request'],300); self.assertFalse(self.dashboard()['disbursement_enabled'])
    def test_unallocated_customer_receipt_does_not_earn(self):
        self.activate(); order=self.order(); self.deliver(order)
        self.tx.receive_customer(self.dsn,self.schema,'a','owner',str(uuid4()),{'customer':'c','amount':1500})
        self.assertEqual(self.dashboard()['estimated_commission'],0)
