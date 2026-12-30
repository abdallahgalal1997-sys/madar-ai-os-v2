"""Owner-approved distribution-day acceptance against real HTTP APIs.

Same scenario on disposable SQLite and separately on scoped PostgreSQL staging.
Currency is integer minor units. No production or hosted mutation.
"""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import test_workflows


def distribution_day(t, request, company, foreign, owner, accountant, rep, outsider, rep_id, *, fulfill):
    def get(path, actor=owner, status=200):
        return request(company+path, actor, expected=status)[0]
    def post(path, actor, data, key=None, status=200):
        return request(company+path, actor, data, key or uuid4(), expected=status)[0]
    def replay(path, actor, data):
        key=uuid4()
        result=post(path,actor,data,key)
        t.assertEqual(result,post(path,actor,data,key))
        return result
    customer=post('/customers',owner,{'name':'Distribution day customer','rep':rep_id})['id']
    for invalid in (-1, False, 0.5, '0', 1_000_000_001):
        t.assertEqual('invalid_stock',post('/products',owner,{'name':'Invalid stock SKU','price':10000,'stock':invalid},status=400)['error'])
    product=post('/products',owner,{'name':'Distribution day SKU','price':10000,'stock':0})['id']
    supplier=post('/suppliers',owner,{'name':'Distribution day supplier'})['id']
    account='/customers/'+customer+'/statement'
    ledger='/products/'+product+'/inventory-ledger'
    def stock(location=None):
        data=get(ledger+('?location='+location if location else ''),accountant)
        t.assertEqual(0,data['stock_difference'])
        return data['current']['stock'] if location else data['closing']
    def treasury():
        return get('',accountant)['treasury']
    def rep_cash():
        return next(r for r in treasury()['balances'] if r['rep']==rep_id)
    start=treasury()['cash']
    initial=rep_cash()['custody']
    t.assertEqual(0,get(account)['balance'])
    t.assertEqual(0,stock('main'))
    purchase=replay('/purchase-orders',accountant,{'supplier':supplier,'product':product,'qty':10})['id']
    received=replay('/purchase-orders/'+purchase+'/receive',accountant,{'qty':10,'unit_cost':6000})
    replay('/supplier-receipts/'+received['id']+'/invoice',accountant,{'amount':60000,'invoice_ref':'DISTRIBUTION-DAY-1'})
    t.assertEqual(10,stock('main')); t.assertEqual(60000,int(get('/suppliers/'+supplier+'/statement')['balance']))
    transfer=replay('/stock-transfers',accountant,{'rep':rep_id,'product':product,'qty':4,'direction':'issue'})['id']
    base='/stock-transfers/'+transfer
    post(base+'/approve',rep,{},status=403)
    replay(base+'/approve',accountant,{})
    replay(base+'/receive',rep,{'qty':4})
    t.assertEqual((6,4),(stock('main'),stock(rep_id)))
    # The production web composer uses the unified document contract on both engines.
    # /orders is a legacy SQLite-only creation route; /orders/{line} is the shared lifecycle.
    document=replay('/sales-documents/orders',rep,{
        'customer':customer,'stock_source':rep_id,
        'lines':[{'product':product,'qty':3,'expected_unit_price':10000}],
    })
    t.assertEqual(30000,document['total'])
    t.assertEqual(1,len(document['lines']))
    line=document['lines'][0]
    t.assertEqual((product,3,30000),(line['product'],line['qty'],line['total']))
    sale=line['id']
    order='/orders/'+sale
    replay(order+'/approve',accountant,{})
    if fulfill:
        # Fulfillment is owner-only for ready/ship; accountant approval is distinct.
        # Check the denial at each stage and never grant roles to make the test green.
        for action in ('ready','ship','deliver'):
            post(order+'/'+action,accountant,{},status=403)
            replay(order+'/'+action,owner,{})
    t.assertEqual(30000,get(account)['balance'])
    t.assertEqual((6,1),(stock('main'),stock(rep_id)))
    receipt_path='/customers/'+customer+'/receipts'
    key=uuid4()
    with ThreadPoolExecutor(max_workers=2) as pool:
        first,second=[f.result() for f in (pool.submit(post,receipt_path,rep,{'amount':15000},key),
                                         pool.submit(post,receipt_path,rep,{'amount':15000},key))]
    t.assertEqual(first,second)
    post(receipt_path,rep,{'amount':15001},key,status=409)
    t.assertEqual(15000,get(account)['balance'])
    returned=replay(order+'/returns',rep,{'qty':1})['id']
    route='/returns/'+returned
    t.assertEqual(15000,get(account)['balance'])
    post(route+'/approve',rep,{},status=403)
    replay(route+'/approve',accountant,{})
    t.assertEqual((15000,1),(get(account)['balance'],stock(rep_id)))
    replay(route+'/receive',accountant,{'sellable_qty':1,'stock_destination':rep_id})
    t.assertEqual(5000,get(account)['balance'])
    t.assertEqual((6,2,8),(stock('main'),stock(rep_id),stock()))
    handover=replay('/handovers',rep,{'amount':15000})['id']
    post('/handovers/'+handover+'/approve',rep,{},status=403)
    replay('/handovers/'+handover+'/approve',accountant,{})
    t.assertEqual(initial,rep_cash()['custody'])
    t.assertEqual(0,rep_cash()['pending'])
    t.assertEqual(start+15000,treasury()['cash'])
    statement=get(account)
    t.assertEqual(5000,statement['balance'])
    t.assertEqual([('invoice',30000,0),('receipt',0,15000),('sale_return',0,10000)],
                  [(x['kind'],x['debit'],x['credit']) for x in statement['entries']])
    t.assertEqual(5000,get(account,rep)['balance'])
    get(account,outsider,status=404)
    request(foreign+'/customers',rep,expected=404)
    t.assertEqual(8,stock())
    return {'main':6,'rep_stock':2,'total_stock':8,'net_sales_minor':20000,
            'customer_due_minor':5000,'rep_cash_delta_minor':0,'cash_delta_minor':15000}


class DistributionDaySQLite(unittest.TestCase):
    def test_purchase_through_custody_settlement(self):
        f=test_workflows.FlowTests()
        self.addCleanup(f.doCleanups); f.setUp()
        distribution_day(self,f.request,f.approval,f.direct,f.owner_b,f.accountant,
                         f.rep,f.owner_a,f.rep_id,fulfill=False)

    def test_purchase_through_fulfillment_and_custody_settlement(self):
        f=test_workflows.FlowTests()
        self.addCleanup(f.doCleanups); f.setUp()
        workflow='/master'+f.approval+'/workflow'
        draft=f.request(workflow+'/draft',f.master,{
            'approval':True,'fulfillment':True,'expected_version':1})[0]
        f.request(workflow+'/publish',f.master,{'draft_id':draft['draft']['id']})
        distribution_day(self,f.request,f.approval,f.direct,f.owner_b,f.accountant,
                         f.rep,f.owner_a,f.rep_id,fulfill=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and
                     os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test',
                     'independent disposable PostgreSQL staging clusters required')
class DistributionDayPostgres(unittest.TestCase):
    def test_purchase_through_custody_settlement(self):
        from test_postgres_http_staging import PostgresHTTPTests
        f=PostgresHTTPTests('test_company_bound_partial_return_and_cash_refund')
        self.addCleanup(f.doCleanups); f.setUp(procurement_staff=True); f.configure_sales_writers()
        def request(path, session, data=None, key=None, expected=200):
            return f.request(path,session,data=data,key=key,status=expected)
        distribution_day(self,request,f.company_b,f.company_a,f.login('approval'),
                         f.login('procurement-accountant'),f.login('rep'),f.login('direct'),
                         f.rep_id,fulfill=True)
