import os
import unittest
from contextlib import closing
from uuid import uuid4
from madar import commercial, core, cutover_inventory


class SharedPriceTests(unittest.TestCase):
    def calculate(self, lines, discount=101, role='owner'):
        return commercial.calculate(role, lines, discount, tier_name='wholesale',
            limits={'rep_discount_bps':500,'rep_bonus_bps':2000},
            product_lookup=lambda p: {'id':p,'price':1000},
            settings_lookup=lambda p: {'pack_size':6,'wholesale_price':4000,'retail_price':5000} if p=='a' else {'pack_size':1})

    def test_exact_total_and_rounding(self):
        result=self.calculate([{'product':'a','qty':2,'unit':'carton','expected_pack_size':6,'expected_unit_price':4000,'discount_per_unit':100,'bonus_qty':2}, {'product':'b','qty':3,'expected_unit_price':1000}])
        self.assertEqual(sum(x['total'] for x in result),49699)
        self.assertEqual(sum(x['allocated_discount'] for x in result),101)
        self.assertEqual(result[0]['qty'],14)

    def test_price_changed_and_limits(self):
        for line,role,code in [({'product':'a','qty':1,'expected_unit_price':1000},'owner',409),
                               ({'product':'a','qty':1,'expected_unit_price':4000,'discount_per_unit':300},'rep',403)]:
            with self.assertRaises(core.Problem) as e:
                self.calculate([line],0,role)
            self.assertEqual(e.exception.status,code)

    def test_all_table_names_are_present_not_release_ready(self):
        inv=cutover_inventory.collect()
        self.assertEqual(inv['no_same_name_count'],0)
        self.assertFalse(inv['release_ready'])
        self.assertEqual(sum('033_remaining_business_tables.sql' in t['postgres_declarations'] for t in inv['tables']),13)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'), 'isolated PostgreSQL test DSN required')
class PostgreSQLRehearsal(unittest.TestCase):
    def test_schema_and_price_preview(self):
        from madar import postgres_storage as pg, postgres_commercial
        from psycopg import sql
        dsn=os.environ['MADAR_TEST_POSTGRES_DSN']; schema='madar_pilot_c03_'+uuid4().hex
        try:
            self.assertEqual(pg.initialize_business_schema(dsn,schema),33)
            with closing(pg.connect(dsn,schema)) as db:
                expected={r['table']:set(r['sqlite_columns']) for r in cutover_inventory.collect()['tables'] if '033_remaining_business_tables.sql' in r['postgres_declarations']}
                for table, columns in expected.items():
                    actual=pg.rows(db,'SELECT column_name FROM information_schema.columns WHERE table_schema=%s AND table_name=%s',schema,table)
                    self.assertEqual({r['column_name'] for r in actual},columns)
                    info=pg.one(db,'SELECT c.relrowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=%s AND c.relname=%s',schema,table)
                    self.assertTrue(info['relrowsecurity'])
                with pg.write(db):
                    db.execute("INSERT INTO companies VALUES ('a','A'),('b','B')")
                    db.execute("INSERT INTO users(id,email,password,master) VALUES ('owner','a@example.invalid','unused',0),('rep','r@example.invalid','unused',0)")
                    db.execute("INSERT INTO members VALUES ('a','owner','owner'),('a','rep','rep')")
                    db.execute("INSERT INTO customers(company,id,name,rep) VALUES ('a','c','C','rep'),('a','other','Other',NULL),('b','c','C',NULL)")
                    db.execute("INSERT INTO products(company,id,name,price,stock,reserved) VALUES ('a','p','P',1000,2,0),('b','p','P',5000,2,0)")
                    db.execute("INSERT INTO commercial_products VALUES ('a','p',6,4000,5000,1)")
                    db.execute("INSERT INTO commercial_customers VALUES ('a','c','wholesale')")
                with pg.read(db):
                    lines=[{'product':'p','qty':1,'expected_unit_price':4000}]
                    self.assertEqual(postgres_commercial.preview(db,'a','owner','c',lines)[0]['total'],4000)
                    with self.assertRaises(core.Problem): postgres_commercial.preview(db,'b','owner','c',lines)
                    with self.assertRaises(core.Problem): postgres_commercial.preview(db,'a','rep','other',lines)
        finally:
            with closing(pg.connect(dsn,schema)) as db, pg.write(db):
                db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))
