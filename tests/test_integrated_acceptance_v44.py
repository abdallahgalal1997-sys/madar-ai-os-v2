"""Cross-center business transaction acceptance against actual HTTP and SQLite."""
import unittest
from contextlib import closing
from uuid import uuid4
from madar import core, storage, fieldwork
import test_workflows

class IntegratedAcceptanceV44(unittest.TestCase):
    def test_acquisition_invoice_receipt_return_and_independent_reports_reconcile(self):
        f=test_workflows.FlowTests();f.setUp();self.addCleanup(f.doCleanups)
        c,o,r,a=f.approval,f.owner_b,f.rep,f.accountant
        item=f.records(c,o,f.rep_id,stock=30)
        def post(path,body,actor=r,expected=200,key=None):
            return f.request(c+path,actor,body,key or uuid4(),expected=expected)[0]
        def get(path,actor=o):return f.request(c+path,actor)[0]
        p=post('/field-prospects',{'name':'V44 new customer','region':'طنطا'})['id']
        for stage in ('contacted','visited','negotiating','ready'):
            post('/field-prospects/'+p+'/advance',{'status':stage})
        cid=post('/field-prospects/'+p+'/advance',{'status':'converted'},o)['customer']
        customer='/customers/'+cid
        order=post('/orders',{**item,'customer':cid})['id']
        post('/orders/'+order+'/approve',{},a)
        self.assertEqual(get(customer+'/statement')['balance'],9500)
        key=uuid4();receipt=post(customer+'/receipts',{'amount':6000},key=key)
        self.assertEqual(receipt,post(customer+'/receipts',{'amount':6000},key=key))
        handover=post('/handovers',{'amount':4000})['id']
        post('/handovers/'+handover+'/approve',{},a)
        ret=post('/orders/'+order+'/returns',{'qty':1})['id']
        post('/returns/'+ret+'/approve',{},a)
        post('/returns/'+ret+'/receive',{},a)
        self.assertEqual(get(customer+'/statement')['balance'],-1250)
        state=get('');self.assertEqual(next(p['stock'] for p in state['products'] if p['id']==item['product']),29)
        f.request(c+'/daily-closing',o,expected=404)
        f.request(c+'/daily-closing',r,expected=404)
        today_date=str(fieldwork.today())
        report=get('/reports?from='+today_date+'&to='+today_date)
        self.assertEqual(report['totals']['invoice']['amount'],9500)
        self.assertEqual(report['totals']['sale_return']['amount'],4750)
        self.assertEqual(report['totals']['receipt']['amount'],6000)
        self.assertEqual(report['totals']['handover']['amount'],4000)
        self.assertEqual(next(b['custody'] for b in state['treasury']['balances'] if b['rep']==f.rep_id),2000)
        today=str(fieldwork.today());bi=get('/business-intelligence?from='+today+'&to='+today)
        self.assertEqual(bi['current']['net_sales'],4750)
        self.assertEqual(bi['current']['collections'],6000)
        self.assertEqual(next(x for x in get('/field-prospects')['prospects'] if x['id']==p)['stage'],'acquired')
        f.request(f.direct+customer+'/statement',f.owner_a,expected=404)
        with closing(core.connect(f.database)) as db:
            storage.verify_integrity(db)
            self.assertEqual(core.one(db,"SELECT COUNT(*) n FROM journal WHERE company=? AND kind='receipt'",c.rsplit('/',1)[1])['n'],1)
