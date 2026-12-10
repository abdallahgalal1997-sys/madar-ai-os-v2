import unittest
from uuid import uuid4
from contextlib import closing
from madar import core, treasury
import test_workflows

class WalletTests(unittest.TestCase):
    def setUp(self):
        self.f=test_workflows.FlowTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        self.c=self.f.approval; self.o=self.f.owner_b; self.a=self.f.accountant
        self.path=self.c+'/financial-wallets'
        self.customer=self.f.records(self.c,self.o,self.f.rep_id)['customer']
    def req(self,suffix='',data=None,user=None,key=None,expected=200):
        return self.f.request(self.path+suffix,user or self.o,data,key or (uuid4() if data is not None else None),expected=expected)[0]
    def create(self,name='محفظة'):
        return self.req(data={'name':name,'kind':'wallet'})['id']
    def receipt(self,amount,wallet='main',key=None):
        return self.req('/receipts',{'customer':self.customer,'wallet':wallet,'amount':amount},key=key)
    def transfer(self,source,destination,amount,expected=200,key=None):
        return self.req('/transfers',{'source':source,'destination':destination,'amount':amount,'reason':'test'},expected=expected,key=key)
    def test_receipts_and_transfer_reconcile_and_replay(self):
        w=self.create(); w2=self.create('بنك'); key=uuid4()
        self.receipt(10000,w,key); self.receipt(10000,w,key)
        self.receipt(5000); key=uuid4(); self.transfer(w,w2,3000,key=key); self.transfer(w,w2,3000,key=key)
        result=self.req(); balances={x['id']:x['balance'] for x in result['wallets']}
        self.assertEqual(balances,{'main':5000,w:7000,w2:3000}); self.assertEqual(result['total'],15000)
        self.assertEqual(len(result['transfers']),2)
        with closing(core.connect(self.f.database)) as db:
            c=self.c.rsplit('/',1)[1]; self.assertEqual(treasury.cash_balance(db,c),15000); self.assertEqual(core.customer_balance(db,c,self.customer),-15000)
            self.assertEqual(core.one(db,'SELECT COUNT(*) n FROM journal WHERE company=?',c)['n'],2)
    def test_permissions_and_isolation(self):
        w=self.create(); self.req(user=self.f.rep,expected=403)
        self.req(data={'name':'x','kind':'bank'},user=self.a,expected=403)
        self.req('/receipts',{'customer':self.customer,'wallet':w,'amount':10},user=self.f.rep,expected=403)
        self.f.request(self.f.direct+'/financial-wallets/transfers',self.f.owner_a,{'source':'main','destination':w,'amount':1,'reason':'test'},uuid4(),expected=404)
        self.assertEqual(len(self.f.request(self.f.direct+'/financial-wallets',self.f.owner_a)[0]['wallets']),1)
        self.req(data={'name':'محفظة','kind':'wallet'},expected=409)
    def test_insufficient_and_cash_credit(self):
        w=self.create(); self.receipt(10000,w)
        self.transfer('main',w,1,expected=409);self.transfer(w,'main',10001,expected=409)
        self.transfer(w,w,1,expected=400)
        path=self.c+'/customers/'+self.customer+'/refunds'
        self.f.request(path,self.o,{'amount':100,'reason':'test'},uuid4(),expected=409)
        self.transfer(w,'main',1000)
        self.f.request(path,self.o,{'amount':100,'reason':'test'},uuid4())
        self.assertEqual(self.req()['total'],9900)
        self.assertEqual({x['id']:x['balance'] for x in self.req()['wallets']}['main'],900)
    def test_handover_to_wallet_and_count_guard(self):
        w=self.create()
        self.f.request(self.c+'/customers/'+self.customer+'/receipts',self.f.rep,{'amount':5000},uuid4())
        h=self.f.request(self.c+'/handovers',self.f.rep,{'amount':4000},uuid4())[0]['id']
        key=uuid4(); self.req('/handovers',{'handover':h,'wallet':w},user=self.a,key=key)
        self.req('/handovers',{'handover':h,'wallet':w},user=self.a,key=key)
        self.assertEqual(self.req()['total'],4000)
        self.assertEqual(self.req()['wallets'][1]['balance'],4000)
        pos=self.f.request(self.c+'/cash-counts',self.o)[0]['position']
        self.f.request(self.c+'/cash-counts',self.o,{'counted':0,'journal_revision':pos['journal_revision'],'note':'test'},uuid4(),expected=409)
        self.assertEqual(self.f.request(self.c,self.o)[0]['treasury']['balances'][0]['custody'],1000)
    def test_upgrade_preserves_cash(self):
        from pathlib import Path
        from madar import storage
        import tempfile
        # Build the actual v54 schema. A downgraded v57 backup still contains
        # v56 tables and v57 columns, so it cannot exercise a legacy upgrade.
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'v54.sqlite'
            migrations=tuple(Path(core.__file__).with_name(name) for name in core.MIGRATIONS)
            storage.migrate(path,migrations[:54])
            with closing(core.connect(path)) as db, core.write(db):
                master={'id':core.new_user(db,{'email':'legacy-master@example.test','password':'legacy-password-only'},master=True),'master':1}
                company=core.provision(db,master,{'name':'Legacy company','email':'legacy-owner@example.test','password':'legacy-password-only','approval':False})['id']
                owner=dict(core.one(db,'SELECT u.id,u.master FROM users u JOIN members m ON m.user_id=u.id WHERE m.company=?',company))
                customer=core.add_customer(db,company,owner,{'name':'Legacy customer'})['id']
                receipt=core.receive(db,company,owner,'owner',customer,{'amount':12345})['id']
                self.assertEqual(storage.schema_version(db),54)
                self.assertFalse(storage.has_table(db,'financial_wallets'))
                self.assertFalse(storage.has_table(db,'automation_rules'))
                before=core.customer_balance(db,company,customer)
            core.initialize(path)
            # Reopening is idempotent, not a second replay of migrations.
            core.initialize(path)
            with closing(core.connect(path)) as db:
                self.assertEqual(storage.schema_version(db),len(migrations))
                storage.verify_integrity(db)
                from madar import financial_wallets
                self.assertEqual(financial_wallets.balances(db,company)[0]['balance'],12345)
                self.assertEqual(core.customer_balance(db,company,customer),before)
                self.assertEqual(before,-12345)
                self.assertEqual(core.one(db,'SELECT amount FROM receipts WHERE company=? AND id=?',company,receipt)['amount'],12345)
                self.assertEqual(core.one(db,'SELECT COUNT(*) n FROM journal WHERE company=?',company)['n'],1)

    def test_selected_wallet_refund_atomic_reconciled_replay(self):
        wallet=self.create(); self.receipt(10000,wallet); self.receipt(2000)
        payload={'customer':self.customer,'wallet':wallet,'amount':3000,'reason':'رد فائض'}
        key=uuid4(); result=self.req('/refunds',payload,key=key,user=self.a)
        self.assertEqual(result,self.req('/refunds',payload,key=key,user=self.a))
        self.assertEqual(result['balance'],-9000)
        self.assertEqual({w['id']:w['balance'] for w in self.req()['wallets']},{'main':2000,wallet:7000})
        self.req('/refunds',dict(payload,wallet='main',amount=2001),expected=409)
        self.req('/refunds',dict(payload,amount=7001),expected=409)
        self.req('/refunds',payload,user=self.f.rep,expected=403)
        self.req('/refunds',dict(payload,customer=str(uuid4())),expected=404)
        with closing(core.connect(self.f.database)) as db:
            c=self.c.rsplit('/',1)[1]
            self.assertEqual(core.customer_balance(db,c,self.customer),-9000)
            self.assertEqual(treasury.cash_balance(db,c),9000)
            self.assertEqual(core.one(db,"SELECT COUNT(*) n FROM journal WHERE company=? AND kind='customer_refund'",c)['n'],1)
            self.assertEqual(core.one(db,'SELECT COUNT(*) n FROM financial_allocations WHERE company=?',c)['n'],2)
        self.assertEqual(self.f.request(self.c+'/reconciliation',self.o)[0]['count'],0)

    def test_selected_wallet_refund_failure_rolls_back_allocation(self):
        wallet=self.create(); self.receipt(10000,wallet)
        other=self.f.request(self.c+'/customers',self.o,{'name':'zero credit'})[0]['id']
        self.req('/refunds',{'customer':other,'wallet':wallet,'amount':1000,'reason':'invalid'},expected=409)
        self.assertEqual({w['id']:w['balance'] for w in self.req()['wallets']},{'main':0,wallet:10000})
        self.assertEqual(len(self.req()['transfers']),1)
        from madar import master_access
        self.assertEqual(master_access.required_write_groups('/financial-wallets/refunds',{}),{'finance','collections'})
