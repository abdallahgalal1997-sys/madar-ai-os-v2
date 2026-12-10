import os
import unittest
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from madar import core, online_commerce as online
import test_v102_checkpoint04 as fixture


def request(price=750,qty=2,product='p'):
    return {'lines':[{'product':product,'qty':qty,'expected_unit_price':price}]}


def publication(price=750,revision=0,published=True):
    return {'published':published,'online_price':price,'collection':'GLOW','description':'Test',
            'image_url':'https://example.invalid/p.jpg','expected_revision':revision}


class OnlineContracts(unittest.TestCase):
    def test_publication_validation(self):
        self.assertEqual(online.publication(publication())['online_price'],750)
        for bad in ({'online_price':True},{'online_price':0},{'image_url':'javascript:alert(1)'},
                    {'image_url':'https://secret:pw@example.invalid/x'},{'published':1},{'expected_revision':-1}):
            with self.subTest(bad=bad),self.assertRaises(core.Problem): online.publication({**publication(),**bad})
    def test_online_price_not_internal_price(self):
        lookup=lambda p:{'published':True,'active':True,'online_price':750,'price':1000,'wholesale_price':200}
        result=online.price_checkout(request(),lookup)
        self.assertEqual(result[0]['total'],1500)
        self.assertEqual(result[0]['price_tier'],'retail')
        with self.assertRaises(core.Problem) as err: online.price_checkout(request(200),lookup)
        self.assertEqual(err.exception.code,'sales_price_changed')
    def test_unpublished_or_archived_hidden(self):
        for row in (None,{'published':False,'active':True},{'published':True,'active':False}):
            with self.assertRaises(core.Problem) as err: online.price_checkout(request(),lambda p:row)
            self.assertEqual(err.exception.code,'online_product_not_found')
    def test_no_customer_or_discount_in_body(self):
        for data in ({**request(),'customer':'other'},{'lines':[{**request()['lines'][0],'discount_per_unit':749}]},
                     request(qty=True),request(price=True),{'lines':[]}):
            with self.assertRaises(core.Problem): online.checkout_lines(data)
    def test_attribution_requires_validated_source(self):
        self.assertEqual(online.attribution('ORGANIC',None),('ORGANIC',None))
        self.assertEqual(online.attribution('DIRECT_REFERRAL','r1'),('DIRECT_REFERRAL','r1'))
        for args in [('AFFILIATE','unknown'),('DIRECT_REFERRAL',None),('ORGANIC','r1')]:
            with self.assertRaises(core.Problem): online.attribution(*args)
    def test_fixed_bundle_exact_total_and_eligibility(self):
        data={'lines':[{'product':'p','qty':2,'expected_unit_price':15000},{'product':'q','qty':2,'expected_unit_price':12000}],
              'offer':{'code':'PICK4','revision':1,'expected_total':40000}}
        product=lambda p:{'published':True,'active':True,'online_price':15000 if p=='p' else 12000,'collection':'GLOW'}
        offer={'published':True,'revision':1,'quantity':4,'fixed_total':40000,'collection':''}
        result=online.price_checkout(data,product,lambda c:offer)
        self.assertEqual(sum(x['total'] for x in result),40000)
        self.assertEqual(sum(x['allocated_discount'] for x in result),14000)
        for changed in ({'revision':2},{'quantity':3},{'collection':'STRONG'},{'published':False}):
            with self.assertRaises(core.Problem): online.price_checkout(data,product,lambda c:{**offer,**changed})
    def test_offer_publication_validation(self):
        data={'published':True,'title':'Pick 4','quantity':4,'fixed_total':40000,'collection':'','expected_revision':0}
        self.assertEqual(online.offer_publication(data),data)
        for change in ({'quantity':1},{'fixed_total':0},{'expected_revision':True}):
            with self.assertRaises(core.Problem): online.offer_publication({**data,**change})
    def test_projection_whitelist(self):
        row={'product':'p','name':'P','collection':'GLOW','description':'Test','image_url':'','online_price':750,
             'revision':1,'wholesale_price':100,'cost':10,'company':'private'}
        result=online.public_item(row,2)
        self.assertEqual(set(result),{'id','name','collection','description','image_url','price','available','revision'})


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_ENV')=='test','isolated PostgreSQL test DSN and MADAR_ENV=test required')
class OnlinePostgres(unittest.TestCase):
    schema_prefix='madar_pilot_c06_'
    schema_initializer='initialize_online_commerce'
    def setUp(self):
        fixture.Checkpoint04Postgres.setUp(self)
        from madar import postgres_online_commerce as commerce
        self.commerce=commerce
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute("INSERT INTO flows(company,version,approval,actor,created,fulfillment) VALUES ('a',2,0,'owner',now(),1)")
        self.publish()
    read=fixture.Checkpoint04Postgres.read
    def publish(self,data=None,product='p',actor='owner',key=None):
        return self.commerce.publish(self.dsn,self.schema,'a',actor,product,key or str(uuid4()),data or publication())
    def checkout(self,data=None,key=None,customer='c',**kwargs):
        return self.commerce.checkout(self.dsn,self.schema,'a','owner',customer,key or str(uuid4()),data or request(),**kwargs)
    def test_catalog_and_price_changes(self):
        catalog=lambda:self.commerce.catalog(self.dsn,self.schema,'a')
        self.assertEqual([(x['id'],x['price']) for x in catalog()],[('p',750)])
        self.assertEqual(self.commerce.catalog(self.dsn,self.schema,'b'),[])
        self.publish(publication(800,1)); self.assertEqual(catalog()[0]['price'],800)
        with self.assertRaises(core.Problem): self.checkout()
        self.publish(publication(800,2,False)); self.assertEqual(catalog(),[])
    def test_checkout_and_cancellation(self):
        key=str(uuid4()); order=self.checkout(key=key); self.assertEqual(order,self.checkout(key=key))
        self.assertEqual(order['channel'],'ONLINE_STORE'); self.assertEqual(order['total'],1500)
        self.assertEqual(self.read("SELECT reserved FROM products WHERE company='a' AND id='p'")['reserved'],2)
        with self.assertRaises(core.Problem): self.checkout(key=key,customer='other')
        self.tx.advance_order_document(self.dsn,self.schema,'a','owner',order['id'],str(uuid4()),'cancel',{})
        self.assertEqual(self.read("SELECT reserved FROM products WHERE company='a' AND id='p'")['reserved'],0)
        self.assertEqual(self.read('SELECT count(*) AS n FROM online_orders')['n'],1)
    def test_concurrent_staff_and_store(self):
        def online_order(): return self.checkout()['status']
        def staff_order(): return self.tx.create_order_document(self.dsn,self.schema,'a','owner',str(uuid4()),{'customer':'c','lines':[{'product':'p','qty':2,'expected_unit_price':1000}]})['status']
        def attempt(f):
            try: return f()
            except core.Problem as e: return e.code
        with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(attempt,[online_order,staff_order]))
        self.assertCountEqual(results,['preparing','stock_short'])
    def test_policy_and_authorization(self):
        with self.assertRaises(core.Problem): self.publish(actor='rep',data=publication(800,1))
        with self.assertRaises(core.Problem): self.publish(publication(800,0))
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute("INSERT INTO flows(company,version,approval,actor,created,fulfillment) VALUES ('a',3,1,'owner',now(),1)")
        with self.assertRaises(core.Problem) as err: self.checkout()
        self.assertEqual(err.exception.code,'online_fulfillment_policy_unsupported')
        self.assertEqual(self.read('SELECT count(*) AS n FROM online_orders')['n'],0)
    def test_delivery_uses_online_price_and_existing_journal(self):
        order=self.checkout(source='DIRECT_REFERRAL',referral='trusted-ref')
        for action in ('ready','ship','deliver'):
            self.tx.advance_order_document(self.dsn,self.schema,'a','owner',order['id'],str(uuid4()),action,{})
        self.assertEqual(self.read("SELECT amount FROM journal WHERE kind='invoice'")['amount'],1500)
        self.assertEqual(self.read('SELECT acquisition_source FROM online_orders')['acquisition_source'],'DIRECT_REFERRAL')

    def test_bundle_published_and_allocated_in_document(self):
        self.publish(publication(1000,1)); self.publish(publication(1000,0),product='q')
        offer={'published':True,'title':'Pick 4','quantity':4,'fixed_total':3000,'collection':'','expected_revision':0}
        self.commerce.publish_offer(self.dsn,self.schema,'a','owner','PICK4',str(uuid4()),offer)
        self.assertEqual(self.commerce.offers(self.dsn,self.schema,'a')[0]['fixed_total'],3000)
        data={'lines':[{'product':'p','qty':2,'expected_unit_price':1000},{'product':'q','qty':2,'expected_unit_price':1000}],
              'offer':{'code':'PICK4','revision':1,'expected_total':3000}}
        order=self.checkout(data=data); self.assertEqual(order['total'],3000)
        self.assertEqual(self.read('SELECT sum(allocated_discount) AS total FROM sales_document_lines')['total'],1000)
        self.assertEqual(self.read('SELECT offer_code,offer_revision FROM online_orders'),{'offer_code':'PICK4','offer_revision':1})
