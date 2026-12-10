"""Local contracts and opt-in disposable PostgreSQL order lifecycle checks."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from uuid import uuid4
from madar import core, sales_returns
import test_v102_checkpoint04 as fixture

class Checkpoint05Local(unittest.TestCase):
    def test_return_rounding_preserves_total(self):
        amount=sales_returns.proportional_amount
        self.assertEqual(amount(100,3,1,0,0,commercial=True),33)
        self.assertEqual(amount(100,3,1,1,33,commercial=True),33)
        self.assertEqual(amount(100,3,1,2,66,commercial=True),34)
        self.assertEqual(amount(100,3,1,2,66),33)
        with self.assertRaises(core.Problem) as err: amount(100,3,2,2,66,commercial=True)
        self.assertEqual(err.exception.code,'return_quantity_exceeded')

@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_ENV')=='test','isolated PostgreSQL test DSN and MADAR_ENV=test required')
class Checkpoint05Postgres(unittest.TestCase):
    setUp=fixture.Checkpoint04Postgres.setUp
    read=fixture.Checkpoint04Postgres.read
    def flow(self,approval=0,fulfillment=1):
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute("INSERT INTO flows(company,version,approval,actor,created,fulfillment) VALUES ('a',2,%s,'owner',now(),%s)",(approval,fulfillment))
    def order(self,key=None,data=None,actor='owner'):
        return self.tx.create_order_document(self.dsn,self.schema,'a',actor,key or str(uuid4()),data or {'customer':'c','lines':[{'product':'p','qty':2,'expected_unit_price':1000}]})
    def advance(self,document,action,key=None,data=None,actor='owner'):
        return self.tx.advance_order_document(self.dsn,self.schema,'a',actor,document,key or str(uuid4()),action,data or {})
    def position(self):
        return self.read("SELECT stock,reserved FROM products WHERE company='a' AND id='p'")

    def test_published_permissions_gate_combined_sale_and_idempotent_replay(self):
        import json
        from madar import master_access

        config = master_access.defaults()
        config['profiles']['limited'] = {'name':'Sales only','base':'rep','write':['sales']}
        config['assignments']['rep'] = 'limited'
        def publish(version):
            with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
                db.execute("INSERT INTO access_releases(company,version,config,actor) VALUES ('a',%s,%s,'owner')",
                           (version,json.dumps(config)))
        publish(1)
        data = {'customer':'c','lines':[{'product':'p','qty':1,'expected_unit_price':1000}],
                'receipt_amount':100}
        key = str(uuid4())
        with self.assertRaises(core.Problem) as error:
            self.order(key,data,'rep')
        self.assertEqual('profile_write_denied',error.exception.code)
        self.assertEqual(0,self.read('SELECT count(*) AS n FROM orders')['n'])
        config['profiles']['limited']['write'].append('collections')
        publish(2)
        result = self.order(key,data,'rep')
        self.assertEqual(result,self.order(key,data,'rep'))
        config['profiles']['limited']['write'].remove('collections')
        publish(3)
        with self.assertRaises(core.Problem) as error:
            self.order(key,data,'rep')
        self.assertEqual('profile_write_denied',error.exception.code)
        self.assertEqual(1,self.read('SELECT count(*) AS n FROM orders')['n'])
        self.assertEqual(1,self.read('SELECT count(*) AS n FROM receipts')['n'])
    def test_approval_reserve_ship_deliver_receipt_replay(self):
        self.flow(1); doc=self.order(); ident=doc['id']
        self.assertEqual(doc['status'],'waiting'); self.assertEqual(self.position(),{'stock':3,'reserved':0})
        self.assertEqual(self.advance(ident,'approve')['status'],'preparing'); self.assertEqual(self.position(),{'stock':3,'reserved':2})
        self.advance(ident,'ready'); self.advance(ident,'ship'); key=str(uuid4()); data={'recipient':'Test','receipt_amount':500}
        a=self.advance(ident,'deliver',key,data,'rep'); self.assertEqual(a,self.advance(ident,'deliver',key,data,'rep'))
        self.assertEqual(a['status'],'invoiced'); self.assertEqual(self.position(),{'stock':1,'reserved':0})
        self.assertEqual(self.read("SELECT count(*) AS n FROM journal")['n'],2)
        self.assertEqual(self.read("SELECT recipient FROM order_delivery_details")['recipient'],'Test')
    def test_concurrent_reservations_and_cancellation(self):
        self.flow()
        def attempt(_):
            try: return self.order()
            except core.Problem as e: return e.code
        with ThreadPoolExecutor(max_workers=2) as pool: result=list(pool.map(attempt,range(2)))
        self.assertEqual(result.count('stock_short'),1)
        doc=next(x for x in result if isinstance(x,dict)); self.assertEqual(self.position(),{'stock':3,'reserved':2})
        self.advance(doc['id'],'cancel'); self.assertEqual(self.position(),{'stock':3,'reserved':0})
        self.assertEqual(self.read('SELECT count(*) AS n FROM journal')['n'],0)
        self.assertEqual(self.order()['status'],'preparing')
    def test_atomic_multiline_approval_failure(self):
        self.flow(1)
        doc=self.order(data={'customer':'c','lines':[{'product':'p','qty':2,'expected_unit_price':1000},{'product':'q','qty':3,'expected_unit_price':2000}]})
        with self.assertRaises(core.Problem) as err: self.advance(doc['id'],'approve')
        self.assertEqual(err.exception.code,'stock_short'); self.assertEqual(self.position(),{'stock':3,'reserved':0})
        self.assertEqual(self.read("SELECT count(*) AS n FROM orders WHERE stage IS NOT NULL")['n'],0)
    def test_return_rounding_replay_and_stock(self):
        doc=self.order(data={'customer':'c','lines':[{'product':'p','qty':3,'expected_unit_price':1000}], 'document_discount':1})
        child=doc['lines'][0]['id']; amounts=[]
        for i in range(3):
            key=str(uuid4()); f=lambda:self.tx.request_order_return(self.dsn,self.schema,'a','rep',child,key,{'qty':1})
            ret=f(); self.assertEqual(ret,f()); amounts.append(ret['amount'])
            for action in ('approve','receive'):
                self.tx.advance_order_return(self.dsn,self.schema,'a','owner',ret['id'],str(uuid4()),action,{})
        self.assertEqual(sum(amounts),2999); self.assertEqual(self.position(),{'stock':3,'reserved':0})
        self.assertEqual(self.read("SELECT sum(amount) AS total FROM journal WHERE kind='sale_return'")['total'],2999)
    def test_role_scope_invalid_transition(self):
        self.flow(); doc=self.order(); ident=doc['id']
        with self.assertRaises(core.Problem): self.advance(ident,'ready',actor='rep')
        with self.assertRaises(core.Problem): self.advance(ident,'deliver')
        self.advance(ident,'ready'); self.advance(ident,'ship')
        with self.assertRaises(core.Problem): self.advance(ident,'cancel')
        self.assertEqual(self.position(),{'stock':3,'reserved':2})
        with self.assertRaises(core.Problem): self.tx.advance_order_document(self.dsn,self.schema,'b','owner',ident,str(uuid4()),'deliver',{})
        self.assertEqual(self.read('SELECT count(*) AS n FROM journal')['n'],0)
