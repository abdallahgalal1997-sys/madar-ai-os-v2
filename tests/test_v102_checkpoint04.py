import ast
import os
import re
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from uuid import uuid4
from madar import core, runtime_policy


class Checkpoint04Static(unittest.TestCase):
    def test_lock_relations_exist(self):
        root=Path(__file__).resolve().parents[1]/'madar'
        tree=ast.parse((root/'postgres_transactions.py').read_text())
        locks=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='LOCK_TABLES' for t in n.targets))
        tables=set(re.findall(r'CREATE TABLE\s+(\w+)', '\n'.join(p.read_text() for p in (root/'postgres_migrations').glob('*.sql')),re.I))
        self.assertEqual(set(locks)-tables,set())
        self.assertEqual(len(locks),len(set(locks)))

    def test_production_guard_remains(self):
        with self.assertRaises(ValueError): runtime_policy.require_runtime('production',engine='postgresql')
        with self.assertRaises(ValueError): runtime_policy.require_runtime('production',engine='sqlite')


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_ENV')=='test', 'isolated PostgreSQL test DSN and MADAR_ENV=test required')
class Checkpoint04Postgres(unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage as pg, postgres_transactions as tx
        from psycopg import sql
        self.pg=pg; self.tx=tx; self.dsn=os.environ['MADAR_TEST_POSTGRES_DSN']; self.schema=getattr(self,'schema_prefix','madar_pilot_c04_')+uuid4().hex
        def cleanup():
            with closing(pg.connect(self.dsn,self.schema)) as db, pg.write(db):
                db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(self.schema)))
        self.addCleanup(cleanup)
        getattr(pg,getattr(self,'schema_initializer','initialize_business_schema'))(self.dsn,self.schema)
        with closing(pg.connect(self.dsn,self.schema)) as db, pg.write(db):
            db.execute("INSERT INTO companies VALUES ('a','A'),('b','B')")
            db.execute("INSERT INTO users(id,email,password) VALUES ('owner','o@example.invalid','unused'),('rep','r@example.invalid','unused')")
            db.execute("INSERT INTO members VALUES ('a','owner','owner'),('a','rep','rep')")
            db.execute("INSERT INTO flows(company,version,approval,actor,created,fulfillment) VALUES ('a',1,0,'owner',now(),0)")
            db.execute("INSERT INTO customers(company,id,name,rep) VALUES ('a','c','C','rep'),('a','other','Other',NULL),('b','c','C',NULL)")
            db.execute("INSERT INTO products(company,id,name,price,stock,reserved) VALUES ('a','p','P',1000,3,0),('a','q','Q',2000,2,0),('b','p','P',9000,3,0)")
            db.execute("INSERT INTO inventory_openings VALUES ('a','p',3),('a','q',2),('b','p',3)")
    def sale(self,key=None,data=None,actor='owner',company='a'):
        return self.tx.create_direct_sale(self.dsn,self.schema,company,actor,key or str(uuid4()), data or {'customer':'c','lines':[{'product':'p','qty':2,'expected_unit_price':1000}]})
    def read(self,statement,*params):
        with closing(self.pg.connect(self.dsn,self.schema)) as db, self.pg.read(db):
            return self.pg.one(db,statement,*params)
    def test_sale_receipt_replay_and_atomic_totals(self):
        key=str(uuid4()); data={'customer':'c','lines':[{'product':'p','qty':2,'expected_unit_price':1000},{'product':'q','qty':1,'expected_unit_price':2000}], 'document_discount':101,'receipt_amount':1000}
        a=self.sale(key,data); self.assertEqual(a,self.sale(key,data)); self.assertEqual(a['total'],3899); self.assertEqual(a['receipt']['balance'],2899)
        self.assertEqual(self.read("SELECT stock FROM products WHERE company='a' AND id='p'")['stock'],1)
        self.assertEqual(self.read("SELECT count(*) AS n FROM journal WHERE company='a'")['n'],3)
        self.assertEqual(self.read("SELECT count(*) AS n FROM sales_document_lines WHERE company='a'")['n'],2)
        self.assertEqual(self.read("SELECT count(*) AS n FROM outbox")['n'],6)
        with self.assertRaises(core.Problem) as err: self.sale(key,{**data,'receipt_amount':2000})
        self.assertEqual(err.exception.code,'idempotency_conflict')
    def test_concurrent_stock_no_oversell(self):
        def attempt(_):
            try: return self.sale()['status']
            except core.Problem as e: return e.code
        with ThreadPoolExecutor(max_workers=2) as pool: result=list(pool.map(attempt,range(2)))
        self.assertCountEqual(result,['invoiced','stock_short'])
        self.assertEqual(self.read("SELECT stock FROM products WHERE company='a' AND id='p'")['stock'],1)
        self.assertEqual(self.read("SELECT count(*) AS n FROM sales_documents")['n'],1)
    def test_rejected_batch_and_tenant_scope(self):
        with self.assertRaises(core.Problem): self.sale(data={'customer':'c','lines':[{'product':'p','qty':1,'expected_unit_price':1000},{'product':'q','qty':3,'expected_unit_price':2000}]})
        with self.assertRaises(core.Problem): self.sale(company='b')
        with self.assertRaises(core.Problem): self.sale(actor='rep',data={'customer':'other','lines':[{'product':'p','qty':1,'expected_unit_price':1000}]})
        self.assertEqual(self.read('SELECT count(*) AS n FROM orders')['n'],0)
        self.assertEqual(self.read('SELECT count(*) AS n FROM commands')['n'],0)
        self.assertEqual(self.read("SELECT stock FROM products WHERE company='a' AND id='p'")['stock'],3)
    def test_independent_receipt_replay(self):
        key=str(uuid4()); data={'customer':'c','amount':700}
        f=lambda: self.tx.receive_customer(self.dsn,self.schema,'a','rep',key,data)
        self.assertEqual(f(),f()); self.assertEqual(self.read("SELECT count(*) AS n FROM receipts")['n'],1)
        self.assertEqual(self.read("SELECT debit FROM journal WHERE kind='receipt'")['debit'],'REP_CUSTODY')
    def test_posting_failure_rolls_back_entire_sale(self):
        with closing(self.pg.connect(self.dsn,self.schema)) as db, self.pg.write(db):
            db.execute("""INSERT INTO posting_period_locks(company,closed_through,cutoff_utc,revision,reason,changed_by,changed_at)
                          VALUES ('a','2099-01-01',('2099-01-02'::timestamp AT TIME ZONE 'Africa/Cairo'),1,'test','owner',now())""")
        with self.assertRaises(core.Problem) as err: self.sale()
        self.assertEqual(err.exception.code,'posting_period_closed')
        for table in ('orders','moves','journal','sales_documents','commands','outbox'):
            self.assertEqual(self.read('SELECT count(*) AS n FROM '+table)['n'],0)
        self.assertEqual(self.read("SELECT stock FROM products WHERE company='a' AND id='p'")['stock'],3)
    def test_concurrent_receipt_same_key(self):
        key=str(uuid4()); data={'customer':'c','amount':500}
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _: self.tx.receive_customer(self.dsn,self.schema,'a','owner',key,data),range(2)))
        self.assertEqual(results[0],results[1])
        self.assertEqual(self.read('SELECT count(*) AS n FROM receipts')['n'],1)
