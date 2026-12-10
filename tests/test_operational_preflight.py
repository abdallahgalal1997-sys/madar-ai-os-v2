import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from madar import core, operational_preflight, operations, procurement, stock_custody, supplier_accounts, treasury


class OperationalPreflightTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.live = Path(temp.name)/'live.sqlite3'
        self.snapshot = Path(temp.name)/'snapshot.sqlite3'
        core.initialize(self.live)
        with closing(core.connect(self.live)) as db, core.write(db):
            master_id = core.new_user(db,{'email':'master@example.test','password':'synthetic-fixture-only'},master=True)
            company_a, owner_a = self.company(db,master_id,'a',fulfillment=True)
            company_b, owner_b = self.company(db,master_id,'b',fulfillment=False)
            self.a,self.b = company_a,company_b
            rep = core.add_member(db,company_a,owner_a,{'email':'rep@example.test',
                                  'password':'synthetic-fixture-only','role':'rep'})['id']
            self.rep = rep
            actor = {'id':rep}
            self.customer_a = core.add_customer(db,company_a,owner_a,{'name':'customer-a-fixture','rep':rep})['id']
            self.customer_b = core.add_customer(db,company_b,owner_b,{'name':'customer-b-fixture'})['id']
            self.product_a = core.add_product(db,company_a,owner_a,{'name':'product-a-fixture','price':950,'stock':20})['id']
            self.product_b = core.add_product(db,company_b,owner_b,{'name':'product-b-fixture','price':300,'stock':20})['id']
            self.supplier = procurement.add_supplier(db,company_a,owner_a,{'name':'supplier-a-fixture'})['id']
            receipt = procurement.receive(db,company_a,owner_a,{'supplier':self.supplier,
                                           'product':self.product_a,'qty':5,'unit_cost':100})['id']
            supplier_accounts.invoice(db,company_a,owner_a,receipt,{'amount':500,'invoice_ref':'fixture'})
            transfer = stock_custody.create(db,company_a,owner_a,'owner',
                                           {'product':self.product_a,'rep':rep,'qty':4,'direction':'issue'})
            if transfer['status'] == 'pending':
                stock_custody.review(db,company_a,owner_a,'owner',transfer['id'],'approve',{})
            stock_custody.move_dispatch(db,company_a,actor,'rep',transfer['id'],'receive',{'qty':2})
            values_a = {'customer':self.customer_a,'product':self.product_a,'qty':2}
            paid_order = core.create_order(db,company_a,owner_a,'owner',values_a)['id']
            for action in ('ready','ship'):
                core.advance_order(db,company_a,owner_a,'owner',paid_order,action)
            record = core.permitted_order(db,company_a,actor,'rep',paid_order)
            core.deliver_order(db,company_a,actor,'rep',record,{'receipt_amount':600})
            core.receive(db,company_a,owner_a,'owner',self.customer_a,{'amount':1000})
            core.create_order(db,company_a,owner_a,'owner',{**values_a,'qty':3})
            handover = treasury.request_handover(db,company_a,actor,{'amount':200})['id']
            treasury.review_handover(db,company_a,owner_a,handover,'approved')
            treasury.request_handover(db,company_a,actor,{'amount':50})
            supplier_accounts.pay(db,company_a,owner_a,self.supplier,{'amount':100})
            core.create_order(db,company_b,owner_b,'owner',{'customer':self.customer_b,'product':self.product_b,'qty':1})
        operations.snapshot(self.live,self.snapshot)

    def company(self, db, master, suffix, *, fulfillment):
        email = suffix+'@example.test'
        company = core.provision(db,{'id':master,'master':1},{'name':'company-fixture-'+suffix,'email':email,
                                  'password':'synthetic-fixture-only','approval':False,'fulfillment':fulfillment})['id']
        owner = core.one(db,'SELECT id,master FROM users WHERE email=?',email)
        return company,owner

    def hash(self):
        return sha256(self.snapshot.read_bytes()).hexdigest()

    def run_cli(self):
        return subprocess.run([sys.executable,'-m','madar.operational_preflight',str(self.snapshot)],
                              env={**os.environ,'MADAR_POSTGRES_DSN':'unavailable-fixture'},
                              capture_output=True,text=True)

    def test_two_tenant_backup_matches_balances_stock_and_reservations(self):
        before = self.hash()
        run = self.run_cli()
        self.assertEqual(0,run.returncode,run.stderr)
        report = json.loads(run.stdout)
        self.assertEqual(before,self.hash())
        self.assertEqual('consistent',report['status'])
        self.assertEqual(len(core.MIGRATIONS), report['source_schema'])
        self.assertFalse(report['postgres_snapshot_schema_supported'])
        from madar import postgres_migration
        with self.assertRaisesRegex(ValueError, 'Populated tables outside the five-table pilot'):
            postgres_migration.preflight(self.snapshot)
        by_company = {company['company']:company for company in report['companies']}
        a,b = by_company[self.a],by_company[self.b]
        self.assertEqual((2,1),(a['table_counts']['orders'],b['table_counts']['orders']))
        self.assertEqual((1,1),(a['table_counts']['products'],b['table_counts']['products']))
        finance = a['metrics']['finance_minor_units']
        self.assertEqual([{'id':self.customer_a,'balance':300}],finance['customers'])
        self.assertEqual([{'id':self.supplier,'balance':400}],finance['suppliers'])
        self.assertEqual([{'rep':self.rep,'custody':400,'pending':50}],finance['rep_custody'])
        self.assertEqual(1100,finance['cash'])
        self.assertEqual({'debit':1900,'credit':1600},finance['accounts']['AR'])
        self.assertEqual([],finance['subledger_differences'])
        inventory = a['metrics']['inventory_units']
        self.assertEqual([{'id':self.product_a,'stock':23,'reserved':3,'main_stock':19,
                           'main_reserved':3,'in_transit':2}],inventory['products'])
        self.assertEqual([{'rep':self.rep,'product':self.product_a,'stock':2,'reserved':0}],inventory['rep_positions'])
        self.assertEqual([{'id':self.customer_b,'balance':300}],
                         b['metrics']['finance_minor_units']['customers'])
        self.assertEqual(19,b['metrics']['inventory_units']['products'][0]['stock'])
        for row in (a,b):
            self.assertEqual(0,row['reconciliation']['finance']['findings'])
            self.assertEqual(0,row['reconciliation']['inventory']['differences'])
        for private in ('rep@example.test','customer-a-fixture','supplier-a-fixture','product-a-fixture'):
            self.assertNotIn(private,run.stdout)
        self.assertEqual(report,operational_preflight.preflight(self.snapshot))

    def test_schema_mapping_orders_dependencies_and_marks_units(self):
        mapping = operational_preflight.preflight(self.snapshot)['mapping']
        positions = {table:i for i, table in enumerate(mapping['dependency_order'])}
        self.assertIn('expense_categories',mapping['self_references'])
        self.assertIn('main_stock',mapping['derived_views'])
        self.assertNotIn('main_stock',mapping['tables'])
        self.assertEqual([],mapping['dependency_cycle'])
        self.assertEqual([],mapping['field_issues'])
        self.assertIn('journal',mapping['rowid_dependencies'])
        for table, info in mapping['tables'].items():
            for ref in info['foreign_keys']:
                if table != ref['table']:
                    self.assertLess(positions[ref['table']],positions[table])
        journal = {column['name']:column for column in mapping['tables']['journal']['columns']}
        counts = {column['name']:column for column in mapping['tables']['inventory_counts']['columns']}
        self.assertEqual(('minor_units','BIGINT'),(journal['amount']['meaning'],journal['amount']['postgres_type_hint']))
        self.assertEqual('TIMESTAMPTZ',journal['posted_at']['postgres_type_hint'])
        self.assertEqual('integer_quantity',counts['counted']['meaning'])

    def test_financial_and_stock_drift_and_unknown_openings_are_reported(self):
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            db.execute("UPDATE journal SET amount=amount+1 WHERE company=? AND kind='invoice'",(self.a,))
            db.execute("""INSERT INTO journal(company,kind,ref,debit,credit,amount,posted_at)
                          VALUES (?,'invoice','fixture-orphan','AR','SALES',25,CURRENT_TIMESTAMP)""", (self.a,))
            db.execute('UPDATE products SET stock=stock+1 WHERE company=?',(self.a,))
            db.execute('DELETE FROM inventory_openings WHERE company=?',(self.b,))
        before = self.hash()
        run = self.run_cli()
        self.assertEqual(2,run.returncode,run.stderr)
        report = json.loads(run.stdout)
        self.assertEqual('review_required',report['status'])
        by_company = {row['company']:row['reconciliation'] for row in report['companies']}
        self.assertEqual(1,by_company[self.a]['finance']['by_kind']['mismatch'])
        self.assertEqual(1,by_company[self.a]['finance']['by_kind']['orphan'])
        self.assertGreater(by_company[self.a]['inventory']['differences'],0)
        self.assertEqual(1,by_company[self.b]['inventory']['unknown_openings'])
        self.assertEqual(0,by_company[self.b]['inventory']['differences'])
        a = next(row for row in report['companies'] if row['company']==self.a)
        self.assertEqual([{'account':'AR','ledger_debit_minus_credit':326,'subledger_debit_minus_credit':301}],
                         a['metrics']['finance_minor_units']['subledger_differences'])
        self.assertEqual(before,self.hash())

    def test_noninteger_money_and_invalid_dates_do_not_create_misleading_totals(self):
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            db.execute("UPDATE journal SET amount=950.5,posted_at='bad UTC' WHERE company=? AND kind='invoice'",(self.a,))
        report = operational_preflight.preflight(self.snapshot)
        a,b = ({row['company']:row for row in report['companies']}[name] for name in (self.a,self.b))
        self.assertIsNone(a['metrics'])
        self.assertEqual({('amount','storage_type_mismatch'),('posted_at','invalid_timestamp')},
                         {(item['column'],item['issue']) for item in a['source_issues']})
        self.assertEqual('consistent',b['status'])
        self.assertEqual(300,b['metrics']['finance_minor_units']['customers'][0]['balance'])

    def test_wallet_allocations_are_reconciled_and_isolated(self):
        from madar import financial_wallets
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            owner = dict(core.one(db,'SELECT id FROM users WHERE email=?','a@example.test'))
            w = financial_wallets.create(db,self.a,owner,'owner',{'name':'fixture-wallet','kind':'wallet'})['id']
            financial_wallets.receive(db,self.a,owner,'owner',{'customer':self.customer_a,'wallet':w,'amount':500})
            financial_wallets.transfer(db,self.a,owner,'owner',{'source':w,'destination':'main','amount':100,'reason':'fixture'})
        before = self.hash()
        report = operational_preflight.preflight(self.snapshot)
        a,b = ({r['company']:r for r in report['companies']}[name] for name in (self.a,self.b))
        self.assertEqual('consistent',a['reconciliation']['wallets']['status'])
        self.assertEqual({'main':1200,w:400},{r['id']:r['balance'] for r in a['reconciliation']['wallets']['balances']})
        self.assertEqual([{'id':'main','balance':0}],b['reconciliation']['wallets']['balances'])
        self.assertEqual(before,self.hash())
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            db.execute('UPDATE financial_allocations SET amount=amount+1 WHERE company=? AND receipt IS NOT NULL',(self.a,))
            db.execute('UPDATE financial_allocations SET destination=? WHERE company=? AND receipt IS NULL',('foreign-wallet',self.a))
        before = self.hash()
        report = operational_preflight.preflight(self.snapshot)
        a,b = ({r['company']:r for r in report['companies']}[name] for name in (self.a,self.b))
        self.assertEqual('review_required',a['status'])
        self.assertEqual({'unknown_wallet_endpoint','invalid_receipt_allocation'}, {r['kind'] for r in a['reconciliation']['wallets']['findings']})
        self.assertEqual('consistent',b['status'])
        self.assertEqual(before,self.hash())

    def test_release_gate_fails_closed_even_with_consistent_snapshot(self):
        from madar import release_acceptance
        before = self.hash()
        result = release_acceptance.inspect(self.snapshot)
        self.assertEqual('blocked',result['status'])
        self.assertFalse(result['production_approved'])
        self.assertEqual('consistent',result['gates']['financial_inventory_wallet_reconciliation'])
        self.assertEqual('not_verified',result['gates']['postgres_runtime_parity'])
        self.assertEqual(2,result['companies_checked'])
        self.assertEqual(0,result['companies_requiring_review'])
        self.assertEqual(before,self.hash())
        proc = subprocess.run([sys.executable,'-m','madar.release_acceptance',str(self.snapshot)],capture_output=True,text=True)
        self.assertEqual(2,proc.returncode)
        self.assertFalse(json.loads(proc.stdout)['production_approved'])

    def test_negative_wallet_balance_requires_review(self):
        from madar import financial_wallets
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            owner = dict(core.one(db,'SELECT id FROM users WHERE email=?','a@example.test'))
            w = financial_wallets.create(db,self.a,owner,'owner',{'name':'fixture-wallet','kind':'wallet'})['id']
            financial_wallets.transfer(db,self.a,owner,'owner',{'source':'main','destination':w,'amount':100,'reason':'fixture'})
            db.execute('UPDATE financial_allocations SET amount=1200 WHERE company=?',(self.a,))
        result = operational_preflight.preflight(self.snapshot)
        a = next(r for r in result['companies'] if r['company']==self.a)
        self.assertEqual('review_required',a['status'])
        self.assertIn({'kind':'negative_wallet_balance','wallet':'main','balance':-100},a['reconciliation']['wallets']['findings'])
