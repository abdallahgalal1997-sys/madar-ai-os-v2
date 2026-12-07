import base64
import csv
import json
import os
import struct
import zlib
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from http.client import HTTPConnection
from io import StringIO
from pathlib import Path
from time import time
from unittest.mock import patch
from urllib.parse import quote
from uuid import uuid4

from madar import core, dispatch_overdue, fieldwork, push_tests, reports, treasury, web_push
from madar.server import make_server

PASSWORD = 'test-password-only'


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.database = Path(self.temp.name) / 'test.sqlite3'
        core.initialize(self.database)
        with closing(core.connect(self.database)) as db, core.write(db):
            core.new_user(db, {'email':'master@example.test','password':PASSWORD}, master=True)
        self.run_server()
        self.addCleanup(self.stop_server)
        self.master = self.login('master')
        self.direct, self.owner_a = self.company('direct', False)
        self.approval, self.owner_b = self.company('approval', True)
        self.rep_id = self.member(self.approval, self.owner_b, 'rep', 'rep')
        self.rep = self.login('rep')
        self.member(self.approval, self.owner_b, 'accountant', 'accountant')
        self.accountant = self.login('accountant')

    def run_server(self):
        self.server = make_server(self.database, 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self, path, cookie='', data=None, key=None, expected=200, headers=None):
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=10)
        request_headers = {'Cookie':cookie, **(headers or {})}
        if key:
            request_headers['Idempotency-Key'] = str(key)
        if data is not None:
            request_headers['Content-Type'] = 'application/json'
        try:
            connection.request('GET' if data is None else 'POST', '/api/v1' + path,
                               json.dumps(data) if data is not None else None, request_headers)
            response = connection.getresponse()
            result = json.loads(response.read())
            statuses = expected if isinstance(expected, tuple) else (expected,)
            self.assertIn(response.status, statuses, result)
            return result, response.getheader('Set-Cookie', '').split(';')[0]
        finally:
            connection.close()

    def print_page(self, path, cookie, action='print'):
        connection = HTTPConnection('127.0.0.1', self.server.server_port, timeout=10)
        try:
            connection.request('GET', path + '/' + action, headers={'Cookie':cookie})
            response = connection.getresponse()
            return response.status, response.read().decode()
        finally:
            connection.close()

    def login(self, name):
        return self.request('/login', data={'email':name + '@example.test','password':PASSWORD})[1]

    def company(self, name, approval):
        result, _ = self.request('/master/companies', self.master,
                                 {'name':name,'email':name + '@example.test','password':PASSWORD,'approval':approval})
        return '/companies/' + result['id'], self.login(name)

    def member(self, company, owner, name, role):
        return self.request(company + '/members', owner,
                            {'role':role,'email':name + '@example.test','password':PASSWORD})[0]['id']

    def records(self, company, owner, rep=None, stock=8):
        customer = self.request(company + '/customers', owner, {'name':'عميل','rep':rep})[0]['id']
        product = self.request(company + '/products', owner, {'name':'صنف','price':4750,'stock':stock})[0]['id']
        return {'customer':customer,'product':product,'qty':2}

    def test_workflow_modes_and_open_order_stays_on_original_version(self):
        records = self.records(self.approval, self.owner_b, self.rep_id)
        other_records = self.records(self.direct, self.owner_a)
        direct = self.request(self.direct + '/orders', self.owner_a, other_records, uuid4())[0]
        pending = self.request(self.approval + '/orders', self.rep, records, uuid4())[0]
        self.assertEqual('invoiced', direct['status'])
        self.assertEqual('waiting', pending['status'])
        self.assertEqual(8, self.request(self.approval, self.owner_b)[0]['products'][0]['stock'])
        endpoint = '/master' + self.approval + '/workflow'
        draft, _ = self.request(endpoint + '/draft', self.master,
                                {'approval':False,'fulfillment':False,'expected_version':1})
        self.assertEqual(1, draft['active']['version'])
        self.request(endpoint + '/publish', self.master, {'draft_id':draft['draft']['id']})
        self.request(endpoint + '/draft', self.master,
                     {'approval':True,'fulfillment':False,'expected_version':1}, expected=409)
        fresh = self.request(self.approval + '/orders', self.rep, records, uuid4())[0]
        self.assertEqual(('invoiced', 2), (fresh['status'], fresh['version']))
        orders = {row['id']:row for row in self.request(self.approval, self.owner_b)[0]['orders']}
        self.assertEqual(('waiting', 1), (orders[pending['id']]['status'], orders[pending['id']]['version']))
        approval = self.approval + '/orders/' + pending['id'] + '/approve'
        self.request(approval, self.rep, {}, uuid4(), expected=403)
        self.request(approval, self.accountant, {}, uuid4())
        self.assertEqual(4, self.request(self.approval, self.owner_b)[0]['products'][0]['stock'])

    def test_isolation_and_capabilities(self):
        own = self.records(self.approval, self.owner_b, self.rep_id)
        hidden = self.records(self.approval, self.owner_b)
        outside = self.records(self.direct, self.owner_a)
        self.request(self.direct, self.rep, expected=404)
        self.request(self.direct, self.master, expected=404)
        self.request('/master/companies', self.rep, expected=403)
        self.request(self.approval + '/products', self.rep, {'name':'صنف','stock':1,'price':1}, expected=403)
        self.request(self.approval + '/orders', self.rep, hidden, uuid4(), expected=404)
        self.request(self.approval + '/orders', self.rep, {**own,'product':outside['product']}, uuid4(), expected=404)
        for customer in (hidden['customer'], outside['customer']):
            account = self.approval + '/customers/' + customer
            self.request(account + '/receipts', self.rep, {'amount':1}, uuid4(), expected=404)
            self.request(account + '/statement', self.rep, expected=404)
        self.assertEqual([own['customer']], [item['id'] for item in self.request(self.approval, self.rep)[0]['customers']])

    def test_retries_concurrency_and_restart_do_not_duplicate_receipts(self):
        data = self.records(self.direct, self.owner_a)
        self.request(self.direct + '/orders', self.owner_a, data, uuid4())
        account = self.direct + '/customers/' + data['customer']
        endpoint = account + '/receipts'
        key = uuid4()

        def receive(_):
            return self.request(endpoint, self.owner_a, {'amount':3000}, key)[0]

        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(receive, range(4)))
        self.assertTrue(all(response == responses[0] for response in responses))
        self.request(endpoint, self.owner_a, {'amount':2999}, key, expected=409)
        self.stop_server()
        self.run_server()
        self.assertEqual(responses[0], receive(None))
        self.request(endpoint, self.owner_a, {'amount':6500}, uuid4())
        self.assertEqual(0, self.request(account + '/statement', self.owner_a)[0]['balance'])
        self.assertEqual('invoiced', self.request(self.direct, self.owner_a)[0]['orders'][0]['status'])
        with closing(core.connect(self.database)) as db:
            self.assertEqual((2, 9500), tuple(db.execute('SELECT COUNT(*),SUM(amount) FROM receipts').fetchone()))
            self.assertEqual(1, db.execute('SELECT COUNT(*) FROM moves').fetchone()[0])
            entries = db.execute('SELECT debit,credit,amount FROM journal ORDER BY kind').fetchall()
            self.assertEqual(0, sum((row['debit']=='AR')*row['amount'] - (row['credit']=='AR')*row['amount']
                                    for row in entries))
            self.assertEqual(4, db.execute('SELECT COUNT(*) FROM outbox').fetchone()[0])

    def test_sales_workspace_exposes_order_and_invoice_dates_without_widening_access(self):
        company = self.approval
        visible = self.records(company,self.owner_b,self.rep_id)
        hidden = self.records(company,self.owner_b)
        billed = self.request(company+'/orders',self.rep,visible,uuid4())[0]['id']
        self.request(company+'/orders/'+billed+'/approve',self.accountant,{},uuid4())
        pending = self.request(company+'/orders',self.rep,visible,uuid4())[0]['id']
        private = self.request(company+'/orders',self.owner_b,hidden,uuid4())[0]['id']
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute("UPDATE audit SET created='2026-11-29 09:00:00' WHERE action='order.created' AND subject=?",(billed,))
            db.execute("UPDATE audit SET created='2026-11-30 22:00:00' WHERE action='order.created' AND subject=?",(pending,))
            db.execute("UPDATE audit SET created='2026-12-01 22:00:00' WHERE action='invoice.posted' AND subject=?",(billed,))
            db.execute("UPDATE journal SET posted_at='2026-12-01 21:59:59' WHERE kind='invoice' AND ref=?",(billed,))
        orders = {row['id']:row for row in self.request(company,self.rep)[0]['orders']}
        self.assertEqual({billed,pending},set(orders))
        self.assertEqual(('2026-11-29 09:00:00','2026-12-01 21:59:59'),
                         (orders[billed]['created_at'],orders[billed]['invoiced_at']))
        self.assertEqual(('2026-11-30 22:00:00',None),(orders[pending]['created_at'],orders[pending]['invoiced_at']))
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute("UPDATE journal SET posted_at=NULL WHERE kind='invoice' AND ref=?",(billed,))
        admin = {row['id']:row for row in self.request(company,self.accountant)[0]['orders']}
        self.assertIn(private,admin)
        self.assertEqual('2026-12-01 22:00:00',admin[billed]['invoiced_at'])

    def test_sales_invoice_identifies_customer_for_account_level_receipt(self):
        company = self.approval
        first = self.records(company,self.owner_b,self.rep_id)
        second = self.records(company,self.owner_b,self.rep_id)
        hidden = self.records(company,self.owner_b)
        first_order = self.request(company+'/orders',self.rep,first,uuid4())[0]['id']
        second_order = self.request(company+'/orders',self.rep,second,uuid4())[0]['id']
        for order in (first_order,second_order):
            self.request(company+'/orders/'+order+'/approve',self.accountant,{},uuid4())
        sales = {row['id']: row for row in self.request(company,self.rep)[0]['orders']}
        self.assertEqual(sales[first_order]['customer'],sales[second_order]['customer'])
        self.assertEqual(first['customer'],sales[first_order]['customer_id'])
        self.assertEqual(second['customer'],sales[second_order]['customer_id'])

        account = company+'/customers/'+sales[second_order]['customer_id']
        key = uuid4()
        receipt = self.request(account+'/receipts',self.rep,{'amount':2500},key)[0]
        self.assertEqual(receipt,self.request(account+'/receipts',self.rep,{'amount':2500},key)[0])
        cashier = self.request(account+'/receipts',self.accountant,{'amount':1000},uuid4())[0]
        self.request(account+'/receipts',self.rep,{'amount':1,'order':second_order},uuid4(),expected=400)
        self.request(company+'/customers/'+hidden['customer']+'/receipts',self.rep,{'amount':1000},uuid4(),expected=404)
        statement = self.request(account+'/statement',self.rep)[0]
        self.assertEqual([second_order,receipt['id'],cashier['id']],[row['ref'] for row in statement['entries']])
        self.assertEqual(6000,statement['balance'])
        self.assertEqual(9500,self.request(company+'/customers/'+first['customer']+'/statement',self.rep)[0]['balance'])
        company_id = company.rsplit('/',1)[-1]
        with closing(core.connect(self.database)) as db:
            self.assertCountEqual([('AR','REP_CUSTODY',2500),('AR','CASH',1000)],
                [tuple(row) for row in db.execute("SELECT credit,debit,amount FROM journal WHERE company=? AND kind='receipt'",
                                                 (company_id,))])

    def test_statement_combines_multiple_sales_and_customer_payments(self):
        data = self.records(self.direct, self.owner_a)
        account = self.direct + '/customers/' + data['customer']
        other = self.records(self.direct, self.owner_a)
        self.request(self.direct + '/orders', self.owner_a, other, uuid4())
        order = self.request(self.direct + '/orders', self.owner_a, data, uuid4())[0]
        self.request(self.direct + '/orders/' + order['id'] + '/receipts', self.owner_a, {'amount':1}, uuid4(), expected=404)
        self.request(self.direct + '/orders', self.owner_a, data, uuid4())
        self.request(account + '/receipts', self.owner_a, {'amount':12500,'order_id':order['id']}, uuid4(), expected=400)
        self.request(account + '/receipts', self.owner_a, {'amount':12500}, uuid4())
        self.request(account + '/receipts', self.owner_a, {'amount':7500}, uuid4())
        account_data, _ = self.request(account + '/statement', self.owner_a)
        self.assertEqual(-1000, account_data['balance'])
        self.assertEqual([9500,19000,6500,-1000], [e['balance'] for e in account_data['entries']])
        self.assertEqual(['invoice','invoice','receipt','receipt'], [e['kind'] for e in account_data['entries']])
        other_account = self.direct + '/customers/' + other['customer'] + '/statement'
        self.assertEqual(9500, self.request(other_account, self.owner_a)[0]['balance'])

    def test_handover_approval_reconciles_custody_cash_and_customer(self):
        data = self.records(self.approval, self.owner_b, self.rep_id)
        customer = self.approval + '/customers/' + data['customer']
        submit = self.approval + '/handovers'
        self.request(customer + '/receipts', self.rep, {'amount':20000}, uuid4())
        self.request(customer + '/receipts', self.accountant, {'amount':1000}, uuid4())
        initial, _ = self.request(customer + '/statement', self.rep)
        self.assertEqual(-21000, initial['balance'])
        self.request(submit, self.accountant, {'amount':1000}, uuid4(), expected=403)
        key = uuid4()
        pending, _ = self.request(submit, self.rep, {'amount':12000}, key)
        self.assertEqual(pending, self.request(submit, self.rep, {'amount':12000}, key)[0])
        review = submit + '/' + pending['id']
        self.request(review + '/approve', self.rep, {}, uuid4(), expected=403)
        self.request(submit, self.rep, {'amount':8001}, uuid4(), expected=409)
        before, _ = self.request(self.approval, self.accountant)
        self.assertEqual(1000, before['treasury']['cash'])
        balance, = before['treasury']['balances']
        self.assertEqual((20000,12000), (balance['custody'],balance['pending']))
        approve_key = uuid4()
        accepted, _ = self.request(review + '/approve', self.accountant, {}, approve_key)
        self.assertEqual(accepted, self.request(review + '/approve', self.accountant, {}, approve_key)[0])
        self.request(review + '/approve', self.accountant, {}, uuid4(), expected=409)
        after, _ = self.request(self.approval, self.accountant)
        self.assertEqual(13000, after['treasury']['cash'])
        balance, = after['treasury']['balances']
        self.assertEqual((8000,0), (balance['custody'],balance['pending']))
        self.assertEqual(initial, self.request(customer + '/statement', self.rep)[0])
        with closing(core.connect(self.database)) as db:
            entry, = db.execute("SELECT debit,credit,amount FROM journal WHERE kind='handover'").fetchall()
            self.assertEqual(('CASH','REP_CUSTODY',12000), tuple(entry))

    def test_pending_requests_hold_available_custody_and_rejection_releases_it(self):
        other_rep = self.member(self.approval, self.owner_b, 'another-rep', 'rep')
        other = self.login('another-rep')
        data = self.records(self.approval, self.owner_b, self.rep_id)
        self.request(self.approval + '/customers/' + data['customer'] + '/receipts',
                     self.rep, {'amount':10000}, uuid4())
        submit = self.approval + '/handovers'

        def request_cash(_):
            return self.request(submit, self.rep, {'amount':6000}, uuid4(), expected=(200,409))[0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(request_cash, range(2)))
        self.assertCountEqual(['pending','insufficient_custody'], [r.get('status',r.get('error')) for r in responses])
        handover = next(r['id'] for r in responses if 'id' in r)
        other_company = self.direct + '/handovers/' + handover + '/approve'
        self.request(other_company, self.owner_a, {}, uuid4(), expected=404)
        other_treasury = self.request(self.approval, other)[0]['treasury']
        self.assertNotIn('cash', other_treasury)
        self.assertEqual([], other_treasury['handovers'])
        self.assertEqual([other_rep], [item['rep'] for item in other_treasury['balances']])
        review = submit + '/' + handover
        self.request(review + '/reject', self.accountant, {}, uuid4())
        self.request(review + '/approve', self.accountant, {}, uuid4(), expected=409)
        full, _ = self.request(submit, self.rep, {'amount':10000}, uuid4())
        self.assertEqual('pending', full['status'])
        with closing(core.connect(self.database)) as db:
            self.assertEqual(0, db.execute("SELECT COUNT(*) FROM journal WHERE kind='handover'").fetchone()[0])

    def test_sale_return_posts_to_customer_and_stock_only_on_receipt(self):
        records = self.records(self.approval, self.owner_b, self.rep_id)
        order = self.request(self.approval + '/orders', self.rep, records, uuid4())[0]
        order_path = self.approval + '/orders/' + order['id']
        returns_path = order_path + '/returns'
        customer = self.approval + '/customers/' + records['customer']
        self.request(returns_path, self.rep, {'qty':1}, uuid4(), expected=409)
        self.request(order_path + '/approve', self.accountant, {}, uuid4())
        self.request(customer + '/receipts', self.rep, {'amount':9500}, uuid4())
        requested, _ = self.request(returns_path, self.rep, {'qty':1}, uuid4())
        self.assertEqual(4750, requested['amount'])
        path = self.approval + '/returns/' + requested['id']
        self.request(path + '/approve', self.rep, {}, uuid4(), expected=403)
        self.request(path + '/receive', self.accountant, {}, uuid4(), expected=409)
        self.request(path + '/approve', self.accountant, {}, uuid4())
        self.assertEqual(6, self.request(self.approval, self.owner_b)[0]['products'][0]['stock'])
        self.assertEqual(0, self.request(customer + '/statement', self.rep)[0]['balance'])
        key = uuid4()
        result, _ = self.request(path + '/receive', self.accountant, {}, key)
        self.assertEqual(result, self.request(path + '/receive', self.accountant, {}, key)[0])
        self.request(path + '/receive', self.accountant, {}, uuid4(), expected=409)
        self.request(path + '/reject', self.accountant, {}, uuid4(), expected=409)
        self.assertEqual(7, self.request(self.approval, self.owner_b)[0]['products'][0]['stock'])
        statement, _ = self.request(customer + '/statement', self.rep)
        self.assertEqual(-4750, statement['balance'])
        self.assertEqual(['invoice','receipt','sale_return'], [entry['kind'] for entry in statement['entries']])
        self.assertEqual(9500, self.request(self.approval, self.rep)[0]['treasury']['balances'][0]['custody'])
        with closing(core.connect(self.database)) as db:
            entry, = db.execute("SELECT debit,credit,amount FROM journal WHERE kind='sale_return'").fetchall()
            self.assertEqual(('SALES_RETURNS','AR',4750), tuple(entry))

    def test_return_requests_share_quantity_limit_and_respect_scope(self):
        records = self.records(self.direct, self.owner_a)
        order = self.request(self.direct + '/orders', self.owner_a, records, uuid4())[0]
        url = self.direct + '/orders/' + order['id'] + '/returns'

        def request_return(_):
            return self.request(url, self.owner_a, {'qty':2}, uuid4(), expected=(200,409))[0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(request_return, range(2)))
        self.assertCountEqual(['pending','return_quantity_exceeded'], [r.get('status',r.get('error')) for r in responses])
        return_id = next(response['id'] for response in responses if 'id' in response)
        self.request(self.approval + '/returns/' + return_id + '/approve',
                     self.accountant, {}, uuid4(), expected=404)
        self.request(self.direct + '/returns/' + return_id + '/reject', self.owner_a, {}, uuid4())
        self.assertEqual('pending', self.request(url, self.owner_a, {'qty':2}, uuid4())[0]['status'])

        hidden = self.records(self.approval, self.owner_b)
        hidden_order = self.request(self.approval + '/orders', self.owner_b, hidden, uuid4())[0]['id']
        path = self.approval + '/orders/' + hidden_order
        self.request(path + '/approve', self.accountant, {}, uuid4())
        self.request(path + '/returns', self.owner_b, {'qty':1}, uuid4())
        self.request(path + '/returns', self.rep, {'qty':1}, uuid4(), expected=404)
        self.assertEqual([], self.request(self.approval, self.rep)[0]['sales_returns'])

    def test_purchase_schedule_tracks_remaining_lines_through_invoice_and_payment(self):
        company = self.approval
        fixture = self.records(company,self.owner_b,self.rep_id)
        first = fixture['product']
        second = self.request(company+'/products',self.owner_b,{'name':'صنف ثان','price':2000,'stock':3})[0]['id']
        vendor = self.request(company+'/suppliers',self.owner_b,{'name':'مورد التوريد'},uuid4())[0]['id']
        route = company+'/purchase-documents'
        today = date.fromisoformat(self.request(route,self.accountant)[0]['today'])
        yesterday = (today-timedelta(days=1)).isoformat()
        tomorrow = (today+timedelta(days=1)).isoformat()
        proposal = {'supplier':vendor,'note':'توريد موسمي','expected_on':yesterday,
                    'lines':[{'product':first,'qty':10},{'product':second,'qty':5}]}
        self.request(route,self.accountant,{**proposal,'expected_on':'2026-02-30'},uuid4(),expected=400)
        document = self.request(route,self.accountant,proposal,uuid4())[0]['id']
        legacy = self.request(company+'/purchase-orders',self.owner_b,{'product':first,'supplier':vendor,'qty':1},uuid4())[0]['id']
        self.assertEqual([legacy],[item['id'] for item in self.request(route+'?schedule=unscheduled',self.owner_b)[0]['items']])
        late = self.request(route+'?schedule=late',self.accountant)[0]
        self.assertEqual({'late':1,'today':0,'upcoming':0,'unscheduled':1},late['schedule_counts'])
        entry, = late['items']
        self.assertEqual((document,yesterday),(entry['id'],entry['expected_on']))
        line_a,line_b = [company+'/purchase-orders/'+line['id'] for line in entry['lines']]
        first_receipt = self.request(line_a+'/receive',self.accountant,{'qty':4,'unit_cost':1000},uuid4())[0]['id']
        second_receipt = self.request(line_b+'/receive',self.accountant,{'qty':5,'unit_cost':1200},uuid4())[0]['id']
        waiting = self.request(route+'?schedule=late',self.accountant)[0]['items'][0]
        self.assertEqual([6,0],[line['remaining'] for line in waiting['lines']])

        schedule_url = route+'/'+document+'/schedule'
        update = {'expected_on':today.isoformat(),'revision':0}
        self.request(schedule_url,self.rep,update,uuid4(),expected=403)
        self.request(schedule_url,self.owner_a,update,uuid4(),expected=404)
        self.request(schedule_url,self.accountant,update,uuid4())
        self.assertEqual(1,self.request(route+'?schedule=today',self.accountant)[0]['count'])
        self.request(schedule_url,self.accountant,{**update,'expected_on':tomorrow},uuid4(),expected=409)
        self.request(schedule_url,self.accountant,{'expected_on':tomorrow,'revision':1},uuid4())
        self.assertEqual(1,self.request(route+'?schedule=upcoming',self.accountant)[0]['count'])

        self.request(company+'/supplier-receipts/'+first_receipt+'/unbilled-returns',self.accountant,
                     {'qty':1,'reason':'عبوة تالفة'},uuid4())
        rest = self.request(line_a+'/receive',self.accountant,{'qty':6,'unit_cost':1000},uuid4())[0]['id']
        self.assertEqual(0,self.request(route+'?schedule=upcoming',self.accountant)[0]['count'])
        closed = next(item for item in self.request(route,self.accountant)[0]['items'] if item['id']==document)
        self.assertEqual(('complete','closed',tomorrow),(closed['status'],closed['schedule'],closed['expected_on']))
        self.request(schedule_url,self.accountant,{'expected_on':None,'revision':2},uuid4(),expected=409)
        self.request(route+'/'+legacy+'/schedule',self.accountant,{'expected_on':tomorrow,'revision':0},uuid4())
        self.request(company+'/purchase-orders/'+legacy+'/cancel',self.owner_b,{'reason':'تم إلغاء المطلوب'},uuid4())
        self.assertEqual([],self.request(route+'?schedule=open',self.accountant)[0]['items'])

        supplier = company+'/suppliers/'+vendor
        pending = self.request(supplier+'/uninvoiced-receipts',self.accountant)[0]
        self.assertEqual(15000,sum(int(r['total_cost']) for r in pending['items']))
        self.request(supplier+'/invoices',self.accountant,
                     {'amount':15000,'invoice_ref':'شراء-١','receipts':[first_receipt,second_receipt,rest]},uuid4())
        self.request(company+'/customers/'+fixture['customer']+'/receipts',self.accountant,{'amount':10000},uuid4())
        self.request(supplier+'/payments',self.accountant,{'amount':4000},uuid4())
        self.assertEqual('11000',self.request(supplier+'/statement',self.accountant)[0]['balance'])
        self.assertEqual(6000,self.request(company+'/reports',self.accountant)[0]['snapshot']['cash'])
        for product, quantity in ((first,17),(second,8)):
            ledger = self.request(company+'/products/'+product+'/inventory-ledger',self.accountant)[0]
            self.assertEqual((quantity,0),(ledger['closing'],ledger['stock_difference']))
        self.assertEqual(0,self.request(company+'/reconciliation',self.accountant)[0]['count'])
        with closing(core.connect(self.database)) as db:
            history = db.execute("""SELECT o.payload FROM audit a JOIN outbox o ON o.id=a.id
                                     WHERE a.action='purchase_order.rescheduled' AND a.subject=? ORDER BY a.id""",
                                 (document,)).fetchall()
        self.assertEqual([today.isoformat(),tomorrow],[json.loads(row['payload'])['expected_on'] for row in history])

    def test_purchase_document_groups_lines_and_keeps_receipt_and_cancellation_independent(self):
        company = self.approval
        first = self.records(company,self.owner_b,self.rep_id)['product']
        second = self.request(company+'/products',self.owner_b,{'name':'صنف ثان','price':2000,'stock':3})[0]['id']
        foreign = self.records(self.direct,self.owner_a)['product']
        vendor = self.request(company+'/suppliers',self.owner_b,{'name':'مورد'},uuid4())[0]['id']
        route = company+'/purchase-documents'
        terms = {'supplier':vendor,'note':'طلب أصناف','lines':[{'product':first,'qty':10},{'product':second,'qty':5}]}
        self.request(route,self.rep,expected=403)
        self.request(route,self.owner_a,expected=404)
        self.request(route,self.rep,terms,uuid4(),expected=403)
        self.request(route,self.accountant,{**terms,'lines':[]},uuid4(),expected=400)
        self.assertEqual('duplicate_purchase_product',self.request(route,self.accountant,
                         {**terms,'lines':[terms['lines'][0]]*2},uuid4(),expected=400)[0]['error'])
        self.request(route,self.accountant,{**terms,'lines':[terms['lines'][0],{'product':foreign,'qty':2}]},uuid4(),expected=404)
        self.assertEqual([],self.request(route,self.owner_b)[0]['items'])
        self.assertEqual([],self.request(company+'/purchase-orders',self.owner_b)[0]['items'])
        legacy = self.request(company+'/purchase-orders',self.owner_b,
                              {'product':second,'supplier':vendor,'qty':1},uuid4())[0]['id']
        key = uuid4()
        created = self.request(route,self.accountant,terms,key)[0]
        self.assertEqual(created,self.request(route,self.accountant,terms,key)[0])
        self.assertEqual(2,created['line_count'])
        listing = self.request(route,self.owner_b)[0]
        self.assertEqual(2,listing['count'])
        documents = {doc['id']:doc for doc in listing['items']}
        self.assertEqual([legacy],[line['id'] for line in documents[legacy]['lines']])
        doc = documents[created['id']]
        self.assertEqual(('open','طلب أصناف',[first,second]),(doc['status'],doc['note'],[r['product'] for r in doc['lines']]))
        first_line, second_line = (r['id'] for r in doc['lines'])
        base = company+'/purchase-orders/'
        self.request(base+first_line+'/receive',self.accountant,{'qty':4,'unit_cost':500},uuid4())
        self.request(base+second_line+'/receive',self.accountant,{'qty':5,'unit_cost':600},uuid4())
        self.request(base+first_line+'/cancel',self.owner_b,{'reason':'إلغاء باقي الصنف الأول'},uuid4())
        result = next(doc for doc in self.request(route,self.accountant)[0]['items'] if doc['id']==created['id'])
        self.assertEqual('closed_partial',result['status'])
        self.assertEqual([(4,6,'cancelled'),(5,0,'complete')],
                         [(line['received'],line['remaining'],line['status']) for line in result['lines']])
        receipts = self.request(company+'/procurement',self.accountant)[0]['receipts']
        self.assertCountEqual([(first_line,created['id']),(second_line,created['id'])],
                              [(r['purchase_order'],r['purchase_document']) for r in receipts])
        self.assertEqual([],self.request(route+'?page=2',self.accountant)[0]['items'])
        products = {item['id']:item['stock'] for item in self.request(company,self.accountant)[0]['products']}
        self.assertEqual((12,8),(products[first],products[second]))

    def test_purchase_orders_support_partial_receipts_and_cancel_only_remaining_quantity(self):
        company = self.approval
        fixture = self.records(company,self.owner_b,self.rep_id)
        product = fixture['product']
        vendor = self.request(company+'/suppliers',self.owner_b,{'name':'مورد'},uuid4())[0]['id']
        route = company+'/purchase-orders'
        order_fields = {'product':product,'supplier':vendor,'qty':5,'note':'دفعات'}
        start = self.request(route,self.accountant,order_fields,uuid4())[0]
        endpoint = route+'/'+start['id']
        item_url = company+'/products/'+product+'/inventory-ledger'
        self.assertEqual(8,self.request(item_url,self.accountant)[0]['closing'])
        self.request(route,self.rep,expected=403)
        self.request(route,self.rep,order_fields,uuid4(),expected=403)
        self.request(route,self.owner_a,expected=404)
        receipt_fields = {'qty':2,'unit_cost':3210,'supplier_ref':'دفعة ١'}
        key = uuid4()
        first = self.request(endpoint+'/receive',self.accountant,receipt_fields,key)[0]
        self.assertEqual(first,self.request(endpoint+'/receive',self.accountant,receipt_fields,key)[0])
        self.assertEqual(3,first['remaining'])
        opened = self.request(route,self.owner_b)[0]['items'][0]
        self.assertEqual((2,3,'open'),(opened['received'],opened['remaining'],opened['status']))
        self.request(endpoint+'/receive',self.rep,receipt_fields,uuid4(),expected=403)
        self.request(endpoint+'/receive',self.owner_a,receipt_fields,uuid4(),expected=404)
        failure = self.request(endpoint+'/receive',self.accountant,{**receipt_fields,'qty':4},uuid4(),expected=409)[0]
        self.assertEqual('purchase_order_quantity_exceeded',failure['error'])

        def submit(_):
            return self.request(endpoint+'/receive',self.accountant,{**receipt_fields,'qty':3},uuid4(),expected=(200,409))[0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(submit,range(2)))
        self.assertEqual(1,sum('id' in result for result in outcomes))
        self.assertEqual(1,sum(result.get('error')=='purchase_order_closed' for result in outcomes))
        order = self.request(route,self.accountant)[0]['items'][0]
        self.assertEqual((5,0,'complete'),(order['received'],order['remaining'],order['status']))
        self.request(endpoint+'/cancel',self.owner_b,{'reason':'تم الاستلام'},uuid4(),expected=409)
        second = self.request(route,self.owner_b,{**order_fields,'qty':4},uuid4())[0]['id']
        second_path = route+'/'+second
        self.request(second_path+'/receive',self.owner_b,{**receipt_fields,'qty':1},uuid4())
        self.request(second_path+'/cancel',self.owner_b,{'reason':'المورد أكد عدم التوفر'},uuid4())
        cancelled = self.request(route,self.accountant)[0]['items'][0]
        self.assertEqual((1,3,'cancelled'),(cancelled['received'],cancelled['remaining'],cancelled['status']))
        self.assertEqual('المورد أكد عدم التوفر',cancelled['cancel_reason'])
        self.request(second_path+'/receive',self.accountant,{**receipt_fields,'qty':1},uuid4(),expected=409)
        receipts = self.request(company+'/procurement',self.accountant)[0]['receipts']
        self.assertCountEqual([start['id'],start['id'],second],[r['purchase_order'] for r in receipts])
        self.assertEqual(14,self.request(item_url,self.accountant)[0]['closing'])
        statement_url = company+'/suppliers/'+vendor+'/statement'
        self.assertEqual('0',self.request(statement_url,self.accountant)[0]['balance'])
        self.request(company+'/supplier-receipts/'+first['id']+'/invoice',self.accountant,
                     {'amount':6420,'invoice_ref':'INV'},uuid4())
        self.assertEqual('6420',self.request(statement_url,self.accountant)[0]['balance'])
        self.assertEqual(14,self.request(item_url,self.accountant)[0]['closing'])

    def test_supplier_overview_matches_statements_and_separates_uninvoiced_receipts(self):
        company = self.approval
        item = self.records(company,self.owner_b,self.rep_id)
        route = company+'/supplier-balances'
        suppliers = [self.request(company+'/suppliers',self.owner_b,{'name':name},uuid4())[0]['id']
                     for name in ('Alpha Trading','Beta Stock','Gamma Idle')]
        alpha,beta,gamma = suppliers
        outside = self.request(self.direct+'/suppliers',self.owner_a,{'name':'Alpha Trading'},uuid4())[0]['id']

        def receive(supplier,qty,cost,path=company,product=item['product'],actor=self.accountant):
            return self.request(path+'/supplier-receipts',actor,
                                {'supplier':supplier,'product':product,'qty':qty,'unit_cost':cost},uuid4())[0]['id']

        first = receive(alpha,5,2500)
        pending_alpha = receive(alpha,4,500)
        receive(beta,1000000000,999999999)
        receive(beta,1000000000,999999999)
        other = self.records(self.direct,self.owner_a)
        receive(outside,1,1,path=self.direct,product=other['product'],actor=self.owner_a)
        bill = company+'/supplier-receipts/'+first+'/invoice'
        self.request(bill,self.accountant,{'amount':13000,'invoice_ref':'INV1'},uuid4())
        self.request(company+'/customers/'+item['customer']+'/receipts',self.accountant,{'amount':5000},uuid4())
        self.request(company+'/suppliers/'+alpha+'/payments',self.accountant,{'amount':4000},uuid4())
        report = self.request(route,self.accountant)[0]
        self.assertEqual(report,self.request(route,self.owner_b)[0])
        self.assertEqual([alpha,beta,gamma],[row['id'] for row in report['items']])
        self.assertEqual({'invoiced':'13000','paid':'4000','due':'9000','uninvoiced_count':3,
                          'uninvoiced_value':'1999999998000002000','credits':'0','supplier_credit':'0','refunded':'0'},report['totals'])
        row = report['items'][0]
        statement = self.request(company+'/suppliers/'+alpha+'/statement',self.accountant)[0]
        self.assertEqual((statement['balance'],1,'2000'),(row['due'],row['uninvoiced_count'],row['uninvoiced_value']))
        due = self.request(route+'?state=due',self.accountant)[0]
        self.assertEqual([alpha],[row['id'] for row in due['items']])
        self.assertEqual('2000',due['totals']['uninvoiced_value'])
        pending = self.request(route+'?state=uninvoiced&search=bEtA',self.accountant)[0]
        self.assertEqual([beta],[row['id'] for row in pending['items']])
        self.assertEqual('0',pending['totals']['due'])
        self.assertEqual([],self.request(route+'?page=2',self.accountant)[0]['items'])
        self.request(route+'?state=unknown',self.accountant,expected=400)
        self.request(route,self.rep,expected=403)
        self.request(route,self.owner_a,expected=404)
        self.request(route,self.master,expected=404)
        self.assertEqual('1',self.request(self.direct+'/supplier-balances',self.owner_a)[0]['totals']['uninvoiced_value'])
        self.request(company+'/supplier-receipts/'+pending_alpha+'/invoice',self.accountant,
                     {'amount':2050,'invoice_ref':'INV2'},uuid4())
        updated = self.request(route+'?search=alpha',self.accountant)[0]['items'][0]
        self.assertEqual(('11050',0),(updated['due'],updated['uninvoiced_count']))

    def test_unbilled_supplier_return_changes_stock_and_only_remaining_units_can_be_invoiced(self):
        company = self.approval
        fixture = self.records(company,self.owner_b,self.rep_id)
        product = fixture['product']
        vendor = self.request(company+'/suppliers',self.owner_b,{'name':'مورد'},uuid4())[0]['id']
        account = company+'/suppliers/'+vendor
        receipt_url = company+'/supplier-receipts'
        first, second = [self.request(receipt_url,self.accountant,{'product':product,'supplier':vendor,
                         'unit_cost':1000,'qty':qty},uuid4())[0]['id'] for qty in (5,2)]
        first_path,second_path = (receipt_url+'/'+identifier for identifier in (first,second))
        raw = {'qty':2,'reason':'تم إرجاع العبوات للمورد'}
        route = first_path+'/unbilled-returns'
        self.request(route,self.rep,raw,uuid4(),expected=403)
        self.request(route,self.owner_a,raw,uuid4(),expected=404)
        self.assertEqual('supplier_return_quantity_exceeded',self.request(route,self.accountant,
                         {**raw,'qty':6},uuid4(),expected=409)[0]['error'])
        key = uuid4()
        returned = self.request(route,self.accountant,raw,key)[0]
        self.assertEqual(returned,self.request(route,self.accountant,raw,key)[0])
        self.request(second_path+'/unbilled-returns',self.accountant,raw,uuid4())
        item = company+'/products/'+product
        ledger = self.request(item+'/inventory-ledger',self.accountant)[0]
        self.assertEqual((11,0),(ledger['closing'],ledger['stock_difference']))
        self.assertEqual([-2,-2],[r['delta'] for r in ledger['entries'] if r['kind']=='unbilled_supplier_return'])
        self.assertEqual(4,self.request(item+'/inventory-counts',self.accountant)[0]['position']['movement_revision'])
        due = self.request(account+'/statement',self.accountant)[0]
        self.assertEqual(('0',0),(due['balance'],due['count']))
        with closing(core.connect(self.database)) as db:
            self.assertEqual(0,db.execute('SELECT COUNT(*) FROM journal').fetchone()[0])
        open_receipts = self.request(account+'/uninvoiced-receipts',self.accountant)[0]['items']
        self.assertEqual([(first,3,'3000')],[(r['id'],r['qty'],r['total_cost']) for r in open_receipts])
        summary = self.request(company+'/supplier-balances',self.accountant)[0]
        self.assertEqual((1,'3000'),(summary['totals']['uninvoiced_count'],summary['totals']['uninvoiced_value']))
        invoice = {'amount':3000,'invoice_ref':'INV'}
        self.assertEqual('supplier_receipt_fully_returned',self.request(second_path+'/invoice',
                         self.accountant,invoice,uuid4(),expected=409)[0]['error'])
        self.request(account+'/invoices',self.accountant,{**invoice,'receipts':[first,second]},uuid4(),expected=409)
        self.request(first_path+'/invoice',self.accountant,invoice,uuid4())
        self.assertEqual('supplier_return_requires_credit',self.request(route,self.accountant,
                         raw,uuid4(),expected=409)[0]['error'])
        credit = {'qty':4,'amount':1000,'credit_ref':'CN'}
        self.assertEqual('supplier_return_quantity_exceeded',self.request(first_path+'/returns',
                         self.accountant,credit,uuid4(),expected=409)[0]['error'])
        self.request(first_path+'/returns',self.accountant,{**credit,'qty':1},uuid4())
        result = self.request(account+'/statement',self.accountant)[0]
        self.assertEqual(('2000',2),(result['balance'],result['count']))
        self.assertEqual(10,self.request(item+'/inventory-ledger',self.accountant)[0]['closing'])
        self.assertEqual(0,self.request(company+'/stock-reconciliation',self.accountant)[0]['count'])

    def test_supplier_refund_settles_credit_and_restores_cash_once(self):
        company = self.approval
        records = self.records(company,self.owner_b,self.rep_id)
        product = records['product']
        vendor = self.request(company+'/suppliers',self.owner_b,{'name':'مورد'},uuid4())[0]['id']
        other = self.request(company+'/suppliers',self.owner_b,{'name':'مورد آخر'},uuid4())[0]['id']
        supplier = company+'/suppliers/'+vendor
        route = supplier+'/refunds'
        receipt = self.request(company+'/supplier-receipts',self.accountant,
                               {'product':product,'supplier':vendor,'qty':5,'unit_cost':1000},uuid4())[0]['id']
        receipt_url = company+'/supplier-receipts/'+receipt
        self.request(receipt_url+'/invoice',self.accountant,{'amount':5000,'invoice_ref':'INV'},uuid4())
        self.request(company+'/customers/'+records['customer']+'/receipts',self.accountant,{'amount':5000},uuid4())
        self.request(supplier+'/payments',self.accountant,{'amount':5000},uuid4())
        self.request(receipt_url+'/returns',self.accountant,{'amount':3000,'qty':3,'credit_ref':'CREDIT'},uuid4())
        args = {'amount':1200,'note':'استرداد جزئي'}
        self.request(route,self.rep,args,uuid4(),expected=403)
        self.request(route,self.owner_a,args,uuid4(),expected=404)
        self.assertEqual('supplier_refund_exceeds_credit',self.request(route,self.accountant,
                         {**args,'amount':3001},uuid4(),expected=409)[0]['error'])
        self.request(company+'/suppliers/'+other+'/refunds',self.accountant,args,uuid4(),expected=409)
        lock = company+'/posting-period'
        today = self.request(lock,self.accountant)[0]['today']
        self.request(lock+'/close',self.owner_b,{'through':today,'revision':0,'reason':'مراجعة'})
        key = uuid4()
        self.assertEqual('posting_period_closed',self.request(route,self.accountant,args,key,expected=409)[0]['error'])
        self.request(lock+'/reopen',self.owner_b,{'revision':1,'reason':'استكمال'})
        refund = self.request(route,self.accountant,args,key)[0]
        self.assertEqual('-1800',refund['balance'])
        self.assertEqual(refund,self.request(route,self.accountant,args,key)[0])
        statement = self.request(supplier+'/statement',self.accountant)[0]
        self.assertEqual((4,'-1800'),(statement['count'],statement['balance']))
        self.assertEqual(('supplier_refund','1200'),(statement['entries'][0]['kind'],statement['entries'][0]['signed_amount']))
        report = self.request(company+'/supplier-balances?state=credit',self.accountant)[0]
        self.assertEqual(('5000','5000','3000','1200','1800'),tuple(report['totals'][k] for k in
                         ('invoiced','paid','credits','refunded','supplier_credit')))
        snapshot = self.request(company+'/reports',self.accountant)[0]
        self.assertEqual(1200,snapshot['snapshot']['cash'])
        self.assertEqual(1200,snapshot['totals']['supplier_refund']['amount'])
        ledger = self.request(company+'/products/'+product+'/inventory-ledger',self.accountant)[0]
        self.assertEqual(10,ledger['closing'])
        check = self.request(company+'/reconciliation',self.accountant)[0]
        self.assertEqual((5,0),(check['checked_documents'],check['count']))
        final = self.request(route,self.owner_b,{**args,'amount':1800},uuid4())[0]
        self.assertEqual('0',final['balance'])
        self.request(route,self.owner_b,args,uuid4(),expected=409)

    def test_supplier_return_preserves_reserved_stock_and_credits_once(self):
        company = self.approval
        fixture = self.records(company,self.owner_b,self.rep_id)
        product = fixture['product']
        item = company+'/products/'+product
        vendor = self.request(company+'/suppliers',self.owner_b,{'name':'مورد المرتجع'},uuid4())[0]['id']
        supplier = company+'/suppliers/'+vendor
        receipts = company+'/supplier-receipts'
        ids = [self.request(receipts,self.accountant,{'product':product,'supplier':vendor,'qty':qty,
                'unit_cost':1000},uuid4())[0]['id'] for qty in (3,2)]
        first,second = (receipts+'/'+identifier+'/returns' for identifier in ids)
        change = {'qty':2,'amount':2400,'credit_ref':'CN-1'}
        self.request(first,self.rep,change,uuid4(),expected=403)
        self.request(first,self.owner_a,change,uuid4(),expected=404)
        self.assertEqual('supplier_return_requires_invoice',
                         self.request(first,self.accountant,change,uuid4(),expected=409)[0]['error'])
        self.request(supplier+'/invoices',self.accountant,{'amount':5000,'invoice_ref':'INV','receipts':ids},uuid4())
        self.request(company+'/customers/'+fixture['customer']+'/receipts',self.accountant,{'amount':5000},uuid4())
        self.request(supplier+'/payments',self.accountant,{'amount':5000},uuid4())

        workflow = '/master'+company+'/workflow'
        draft = self.request(workflow+'/draft',self.master,{'expected_version':1,'approval':True,'fulfillment':True})[0]
        self.request(workflow+'/publish',self.master,{'draft_id':draft['draft']['id']})
        reserved = self.request(company+'/orders',self.rep,{**fixture,'qty':12},uuid4())[0]['id']
        order = company+'/orders/'+reserved
        self.request(order+'/approve',self.accountant,{},uuid4())
        self.assertEqual('stock_short',self.request(first,self.accountant,change,uuid4(),expected=409)[0]['error'])
        self.request(order+'/cancel',self.owner_b,{},uuid4())
        self.assertEqual('supplier_return_quantity_exceeded',self.request(first,self.accountant,
                         {**change,'qty':4},uuid4(),expected=409)[0]['error'])

        period = company+'/posting-period'
        today = self.request(period,self.accountant)[0]['today']
        self.request(period+'/close',self.owner_b,{'through':today,'revision':0,'reason':'مراجعة'})
        key = uuid4()
        self.assertEqual('posting_period_closed',self.request(first,self.accountant,change,key,expected=409)[0]['error'])
        self.assertEqual(13,self.request(item+'/inventory-ledger',self.accountant)[0]['closing'])
        self.request(period+'/reopen',self.owner_b,{'revision':1,'reason':'استكمال'})
        returned = self.request(first,self.accountant,change,key)[0]
        self.assertEqual(returned,self.request(first,self.accountant,change,key)[0])
        self.assertEqual('supplier_return_credit_exceeded',self.request(second,self.accountant,
                         {**change,'qty':1,'amount':2601},uuid4(),expected=409)[0]['error'])
        self.request(second,self.accountant,{**change,'qty':1,'amount':1000,'credit_ref':'CN-2'},uuid4())
        ledger = self.request(item+'/inventory-ledger',self.accountant)[0]
        self.assertEqual((10,0),(ledger['closing'],ledger['stock_difference']))
        self.assertEqual([-2,-1],[row['delta'] for row in ledger['entries'] if row['kind']=='supplier_return'])
        self.assertEqual(4,self.request(item+'/inventory-counts',self.accountant)[0]['position']['movement_revision'])
        account = self.request(supplier+'/statement',self.accountant)[0]
        self.assertEqual('-3400',account['balance'])
        self.assertEqual(['supplier_return','supplier_return','supplier_payment','supplier_invoice'],
                         [row['kind'] for row in account['entries']])
        report = self.request(company+'/supplier-balances?state=credit',self.accountant)[0]
        self.assertEqual(('5000','3400','0','3400'),tuple(report['totals'][key] for key in
                         ('paid','credits','due','supplier_credit')))
        financial = self.request(company+'/reports',self.accountant)[0]
        self.assertEqual(0,financial['snapshot']['cash'])
        self.assertEqual(3400,financial['totals']['supplier_return']['amount'])
        check = self.request(company+'/reconciliation',self.accountant)[0]
        self.assertEqual((5,0),(check['checked_documents'],check['count']))

    def test_consolidated_supplier_invoice_posts_one_due_and_links_every_receipt(self):
        company = self.approval
        product = self.records(company,self.owner_b,self.rep_id)['product']
        vendor = self.request(company+'/suppliers',self.owner_b,{'name':'مورد المجموعة'},uuid4())[0]['id']
        extra = self.request(company+'/suppliers',self.owner_b,{'name':'مورد آخر'},uuid4())[0]['id']
        receipts = company+'/supplier-receipts'
        base = company+'/suppliers/'+vendor
        route = base+'/invoices'

        def receive(supplier,quantity):
            return self.request(receipts,self.accountant,{'supplier':supplier,'product':product,'qty':quantity,
                                'unit_cost':2500},uuid4())[0]['id']

        first,second,unbilled = (receive(vendor,n) for n in (1,2,3))
        different = receive(extra,1)
        data = {'receipts':[first,second],'amount':7550,'invoice_ref':'INV-GROUP'}
        self.request(route,self.rep,data,uuid4(),expected=403)
        self.request(route,self.owner_a,data,uuid4(),expected=404)
        self.request(base+'/uninvoiced-receipts',self.rep,expected=403)
        self.assertEqual(3,self.request(base+'/uninvoiced-receipts',self.accountant)[0]['count'])
        self.assertEqual('invalid_invoice_receipts',self.request(route,self.accountant,
                         {**data,'receipts':[first,first]},uuid4(),expected=400)[0]['error'])
        self.assertEqual('supplier_receipt_not_found',self.request(route,self.accountant,
                         {**data,'receipts':[first,different]},uuid4(),expected=404)[0]['error'])
        key = uuid4()
        posted = self.request(route,self.accountant,data,key)[0]
        self.assertEqual(posted,self.request(route,self.accountant,data,key)[0])
        self.assertEqual('supplier_invoice_exists',self.request(route,self.accountant,
                         {**data,'receipts':[unbilled,second]},uuid4(),expected=409)[0]['error'])
        self.request(receipts+'/'+second+'/invoice',self.accountant,
                     {'amount':100,'invoice_ref':'DUP'},uuid4(),expected=409)
        statement = self.request(base+'/statement',self.accountant)[0]
        self.assertEqual(('7550',1),(statement['balance'],statement['count']))
        self.assertEqual('INV-GROUP',statement['entries'][0]['note'])
        pending = self.request(base+'/uninvoiced-receipts',self.accountant)[0]
        self.assertEqual([unbilled],[row['id'] for row in pending['items']])
        report = self.request(company+'/supplier-balances',self.accountant)[0]
        summary = next(row for row in report['items'] if row['id']==vendor)
        self.assertEqual((1,'7500','7550'),(summary['uninvoiced_count'],summary['uninvoiced_value'],summary['due']))
        listed = {row['id']:row for row in self.request(company+'/procurement',self.accountant)[0]['receipts']}
        for receipt in (first,second):
            self.assertEqual((posted['id'],'INV-GROUP',7550),tuple(listed[receipt][field] for field in
                             ('invoice_id','invoice_ref','invoice_amount')))
        self.assertIsNone(listed[unbilled]['invoice_id'])
        check = self.request(company+'/reconciliation',self.accountant)[0]
        self.assertEqual((1,0),(check['checked_documents'],check['count']))
        with closing(core.connect(self.database)) as db:
            self.assertEqual(2,db.execute('SELECT COUNT(*) FROM supplier_invoice_receipts').fetchone()[0])
            self.assertEqual(1,db.execute("SELECT COUNT(*) FROM journal WHERE kind='supplier_invoice'").fetchone()[0])

    def test_supplier_invoice_and_account_payment_post_once_and_respect_limits(self):
        company = self.approval
        fixture = self.records(company,self.owner_b,self.rep_id)
        supplier = self.request(company+'/suppliers',self.owner_b,{'name':'مورد أول'},uuid4())[0]['id']
        other = self.request(company+'/suppliers',self.owner_b,{'name':'مورد آخر'},uuid4())[0]['id']
        route = company+'/suppliers/'+supplier
        statement_url = route+'/statement'
        receipt_id = self.request(company+'/supplier-receipts',self.accountant,
                                  {'product':fixture['product'],'supplier':supplier,'qty':5,
                                   'unit_cost':2500,'supplier_ref':'مرجع التوريد'},uuid4())[0]['id']
        invoice_url = company+'/supplier-receipts/'+receipt_id+'/invoice'
        self.assertEqual('0',self.request(statement_url,self.accountant)[0]['balance'])
        bill = {'amount':13000,'invoice_ref':'فاتورة 11'}
        self.request(invoice_url,self.rep,bill,uuid4(),expected=403)
        self.request(invoice_url,self.owner_a,bill,uuid4(),expected=404)
        self.request(statement_url,self.rep,expected=403)
        self.request(statement_url,self.owner_a,expected=404)
        key = uuid4()
        posted = self.request(invoice_url,self.accountant,bill,key)[0]
        self.assertEqual(posted,self.request(invoice_url,self.accountant,bill,key)[0])
        self.assertEqual('supplier_invoice_exists',
                         self.request(invoice_url,self.accountant,bill,uuid4(),expected=409)[0]['error'])
        item = company+'/products/'+fixture['product']+'/inventory-ledger'
        self.assertEqual(13,self.request(item,self.accountant)[0]['closing'])
        self.request(company+'/customers/'+fixture['customer']+'/receipts',self.accountant,{'amount':5000},uuid4())
        payment_url = route+'/payments'
        self.request(payment_url,self.rep,{'amount':100},uuid4(),expected=403)
        self.assertEqual('supplier_payment_exceeds_balance',
                         self.request(payment_url,self.accountant,{'amount':13001},uuid4(),expected=409)[0]['error'])
        self.assertEqual('insufficient_cash',
                         self.request(payment_url,self.accountant,{'amount':5001},uuid4(),expected=409)[0]['error'])
        period = company+'/posting-period'
        today = self.request(period,self.accountant)[0]['today']
        self.request(period+'/close',self.owner_b,{'through':today,'revision':0,'reason':'مراجعة'})
        command = uuid4()
        payment = {'amount':4000,'note':'دفعة جزئية'}
        self.assertEqual('posting_period_closed',
                         self.request(payment_url,self.accountant,payment,command,expected=409)[0]['error'])
        self.request(period+'/reopen',self.owner_b,{'revision':1,'reason':'استكمال'})
        paid = self.request(payment_url,self.accountant,payment,command)[0]
        self.assertEqual('9000',paid['balance'])
        self.assertEqual(paid,self.request(payment_url,self.accountant,payment,command)[0])
        result = self.request(statement_url,self.owner_b)[0]
        self.assertEqual('9000',result['balance'])
        self.assertEqual([('supplier_payment','-4000','9000'),('supplier_invoice','13000','13000')],
                         [(r['kind'],r['signed_amount'],r['balance']) for r in result['entries']])
        self.assertEqual([],self.request(company+'/suppliers/'+other+'/statement',self.accountant)[0]['entries'])
        financial = self.request(company+'/reports',self.accountant)[0]
        self.assertEqual(1000,financial['snapshot']['cash'])
        self.assertEqual(4000,financial['totals']['supplier_payment']['amount'])
        self.assertNotIn('supplier_payment',self.request(company+'/reports',self.rep)[0]['totals'])
        ledger = self.request(company+'/account-ledger?account=AP',self.accountant)[0]
        self.assertEqual(-9000,ledger['closing'])
        summary = self.request(company+'/reconciliation',self.accountant)[0]
        self.assertEqual((3,0),(summary['checked_documents'],summary['count']))

    def test_supplier_receipt_adds_stock_once_and_invalidates_old_inventory_count(self):
        company = self.approval
        fixture = self.records(company,self.owner_b,self.rep_id)
        product = fixture['product']
        item = company+'/products/'+product
        listing = company+'/procurement'
        receipts = company+'/supplier-receipts'
        suppliers = company+'/suppliers'
        other = self.request(self.direct+'/suppliers',self.owner_a,{'name':'شركة التوريد'},uuid4())[0]['id']
        supplier_fields = {'name':'شركة التوريد','phone':'01234567890'}
        self.request(suppliers,self.accountant,supplier_fields,uuid4(),expected=403)
        supplier = self.request(suppliers,self.owner_b,supplier_fields,uuid4())[0]['id']
        self.request(suppliers,self.owner_b,supplier_fields,uuid4(),expected=409)
        self.request(listing,self.rep,expected=403)
        self.request(listing,self.owner_a,expected=404)
        self.request(listing,self.master,expected=404)
        self.request(item+'/reference-cost',self.owner_b,{'unit_cost':999,'revision':0},uuid4())
        initial = self.request(item+'/inventory-counts',self.accountant)[0]['position']
        values = {'product':product,'supplier':supplier,'qty':5,'unit_cost':2500,'supplier_ref':'توريد ٢٢'}
        self.request(receipts,self.rep,values,uuid4(),expected=403)
        self.request(receipts,self.accountant,{**values,'supplier':other},uuid4(),expected=404)
        self.request(self.direct+'/supplier-receipts',self.owner_a,{**values,'supplier':other},uuid4(),expected=404)
        self.request(receipts,self.accountant,{**values,'qty':0},uuid4(),expected=400)
        self.request(receipts,self.accountant,{**values,'unit_cost':True},uuid4(),expected=400)
        self.request(receipts,self.accountant,values,expected=400)
        key = uuid4()
        posted = self.request(receipts,self.accountant,values,key)[0]
        self.assertEqual(posted,self.request(receipts,self.accountant,values,key)[0])
        receipt = self.request(listing,self.accountant)[0]['receipts'][0]
        self.assertEqual((posted['id'],5,2500,'12500','توريد ٢٢'),tuple(receipt[i] for i in
                         ('id','qty','unit_cost','total_cost','supplier_ref')))
        self.assertEqual([],self.request(listing+'?page=2',self.accountant)[0]['receipts'])
        self.assertEqual([],self.request(self.direct+'/procurement',self.owner_a)[0]['receipts'])
        ledger = self.request(item+'/inventory-ledger',self.accountant)[0]
        self.assertEqual((13,0),(ledger['closing'],ledger['stock_difference']))
        movement, = [row for row in ledger['entries'] if row['kind']=='supplier_receipt']
        self.assertEqual((5,13,'شركة التوريد · توريد ٢٢'),(movement['delta'],movement['balance'],movement['note']))
        self.assertEqual({'expected':13,'reserved':0,'movement_revision':1},
                         self.request(item+'/inventory-counts',self.accountant)[0]['position'])
        stale = {k:initial[k] for k in ('expected','movement_revision')}
        error = self.request(item+'/inventory-counts',self.accountant,{**stale,'counted':8,'note':''},uuid4(),expected=409)[0]
        self.assertEqual('inventory_count_changed',error['error'])
        valuation = self.request(company+'/inventory-valuation',self.accountant)[0]
        self.assertEqual((999,'12987'),(valuation['items'][0]['unit_cost'],valuation['valued_stock']))
        with closing(core.connect(self.database)) as db:
            self.assertEqual(0,db.execute('SELECT COUNT(*) FROM journal').fetchone()[0])

    def test_sales_margin_locks_reference_cost_and_accounts_for_sellable_returns(self):
        company = self.approval
        route = company+'/sales-margin'
        priced = self.records(company,self.owner_b,self.rep_id)
        unpriced = self.records(company,self.owner_b,self.rep_id)
        orders = company+'/orders'
        cost_path = company+'/products/'+priced['product']+'/reference-cost'
        unknown_cost = company+'/products/'+unpriced['product']+'/reference-cost'
        self.request(cost_path,self.owner_b,{'unit_cost':1000,'revision':0},uuid4())
        sale = self.request(orders,self.rep,priced,uuid4())[0]['id']
        unknown = self.request(orders,self.rep,unpriced,uuid4())[0]['id']
        self.request(orders+'/'+unknown+'/approve',self.accountant,{},uuid4())
        incomplete = self.request(route,self.accountant)[0]
        self.assertEqual(('9500',1,None,None),(incomplete['net_sales'],incomplete['missing'],
                         incomplete['reference_cost'],incomplete['margin']))
        self.request(unknown_cost,self.owner_b,{'unit_cost':10,'revision':0},uuid4())
        self.request(cost_path,self.owner_b,{'unit_cost':2000,'revision':1},uuid4())
        key = uuid4()
        sold = self.request(orders+'/'+sale+'/approve',self.accountant,{},key)[0]
        self.request(cost_path,self.owner_b,{'unit_cost':3000,'revision':2},uuid4())
        self.assertEqual(sold,self.request(orders+'/'+sale+'/approve',self.accountant,{},key)[0])
        returned = self.request(orders+'/'+sale+'/returns',self.rep,{'qty':2},uuid4())[0]['id']
        return_path = company+'/returns/'+returned
        self.request(return_path+'/approve',self.accountant,{},uuid4())
        self.assertEqual(2,self.request(route,self.accountant)[0]['count'])
        self.request(return_path+'/receive',self.accountant,{'sellable_qty':1},uuid4())
        result = self.request(route,self.accountant)[0]
        self.assertEqual((3,1,'9500','0','2000','-2000'),tuple(result[k] for k in
                         ('count','missing','net_sales','covered_sales','reference_cost','margin')))
        entries = {item['ref']:item for item in result['items']}
        self.assertEqual((2000,'4000','5500'),tuple(entries[sale][k] for k in ('unit_cost','cost','margin')))
        self.assertEqual((2000,'-2000','-7500',1),tuple(entries[returned][k] for k in ('unit_cost','cost','margin','damaged')))
        self.assertIsNone(entries[unknown]['unit_cost'])
        self.assertEqual(result,self.request(route,self.owner_b)[0])
        self.request(route,self.rep,expected=403)
        self.request(route,self.owner_a,expected=404)
        self.request(route,self.master,expected=404)
        self.request(route+'?page=0',self.accountant,expected=400)
        self.assertEqual([],self.request(route+'?page=2',self.accountant)[0]['items'])
        self.assertEqual(0,self.request(route+'?from=2020-01-01',self.accountant)[0]['count'])
        with closing(core.connect(self.database)) as db:
            self.assertEqual(3,db.execute('SELECT COUNT(*) FROM journal').fetchone()[0])
            self.assertEqual(1,db.execute('SELECT COUNT(*) FROM order_reference_costs').fetchone()[0])

    def test_inventory_valuation_uses_reference_costs_without_leaking_or_rounding(self):
        company = self.approval
        route = company+'/inventory-valuation'
        data = self.records(company,self.owner_b,self.rep_id)
        product = data['product']
        cost_path = company+'/products/'+product+'/reference-cost'
        big = self.request(company+'/products',self.owner_b,{'name':'عينة كبيرة','price':10,'stock':1000000000})[0]['id']
        big_path = company+'/products/'+big+'/reference-cost'
        defaults = self.request(route,self.accountant)[0]
        self.assertEqual(('0',2,1000000008),(defaults['valued_stock'],defaults['missing_products'],defaults['missing_units']))
        self.request(route,self.owner_a,expected=404)
        self.request(route,self.rep,expected=403)
        self.request(route,self.master,expected=404)
        self.request(route+'?page=0',self.accountant,expected=400)
        update = {'unit_cost':451,'revision':0}
        self.request(cost_path,self.accountant,update,uuid4(),expected=403)
        self.request(cost_path,self.owner_b,{**update,'unit_cost':True},uuid4(),expected=400)
        self.request(cost_path,self.owner_b,{**update,'unit_cost':-1},uuid4(),expected=400)
        key = uuid4()
        result = self.request(cost_path,self.owner_b,update,key)[0]
        self.assertEqual((451,1),(result['unit_cost'],result['revision']))
        self.assertEqual(result,self.request(cost_path,self.owner_b,update,key)[0])
        self.request(cost_path,self.owner_b,update,uuid4(),expected=409)
        self.request(big_path,self.owner_b,{'unit_cost':999999999,'revision':0},uuid4())
        endpoint = '/master'+company+'/workflow'
        draft = self.request(endpoint+'/draft',self.master,{'expected_version':1,'approval':True,'fulfillment':True})[0]
        self.request(endpoint+'/publish',self.master,{'draft_id':draft['draft']['id']})
        order = self.request(company+'/orders',self.rep,data,uuid4())[0]
        self.request(company+'/orders/'+order['id']+'/approve',self.accountant,{},uuid4())
        valuation = self.request(route,self.accountant)[0]
        self.assertEqual(('999999999000003608','902',0),
                         (valuation['valued_stock'],valuation['valued_reserved'],valuation['missing_products']))
        self.assertEqual('999999999000000000',self.request(route+'?search='+quote('كبيرة'),self.accountant)[0]['valued_stock'])
        self.assertEqual([],self.request(route+'?page=2',self.accountant)[0]['items'])
        listed = next(row for row in self.request(company,self.rep)[0]['products'] if row['id']==product)
        self.assertNotIn('unit_cost',listed)
        self.assertEqual(4750,listed['price'])
        cleared = self.request(cost_path,self.owner_b,{'unit_cost':None,'revision':1},uuid4())[0]
        self.assertEqual((None,2),(cleared['unit_cost'],cleared['revision']))
        missing = self.request(route,self.accountant)[0]
        self.assertEqual((1,8,'0'),(missing['missing_products'],missing['missing_units'],missing['valued_reserved']))
        self.request(cost_path,self.owner_b,{'unit_cost':0,'revision':2},uuid4())
        zero = self.request(route,self.accountant)[0]
        self.assertEqual(0,zero['missing_products'])
        row = next(item for item in zero['items'] if item['id']==product)
        self.assertEqual((0,'0'),(row['unit_cost'],row['value']))
        with closing(core.connect(self.database)) as db:
            self.assertEqual(0,db.execute('SELECT COUNT(*) FROM journal').fetchone()[0])
            changes = db.execute("SELECT COUNT(*) FROM audit WHERE action='product.reference_cost_changed'").fetchone()[0]
        self.assertEqual(4,changes)

    def test_inventory_count_review_adjusts_quantity_once_and_preserves_reservations(self):
        company = self.approval
        endpoint = '/master'+company+'/workflow'
        draft = self.request(endpoint+'/draft',self.master,{'expected_version':1,'approval':True,'fulfillment':True})[0]
        self.request(endpoint+'/publish',self.master,{'draft_id':draft['draft']['id']})
        records = self.records(company,self.owner_b,self.rep_id)
        item = company+'/products/'+records['product']
        route = item+'/inventory-counts'
        order = self.request(company+'/orders',self.rep,records,uuid4())[0]['id']
        self.request(company+'/orders/'+order+'/approve',self.accountant,{},uuid4())
        reason = {'reason':'تم إعادة العد'}

        def count(quantity):
            snap = self.request(route,self.accountant)[0]['position']
            fields = {k:snap[k] for k in ('expected','movement_revision')}
            return self.request(route,self.accountant,{**fields,'counted':quantity,'note':''},uuid4())[0]

        blocked = count(1)
        blocked_path = route+'/'+blocked['id']
        self.assertEqual('inventory_count_reserved',
                         self.request(blocked_path+'/adjust',self.owner_b,reason,uuid4(),expected=409)[0]['error'])
        self.assertEqual('inventory_count_reserved',self.request(route,self.owner_b)[0]['items'][0]['adjustment_block'])
        shrink = count(6)
        shrink_path = route+'/'+shrink['id']
        self.assertEqual('inventory_count_stale',
                         self.request(blocked_path+'/adjust',self.owner_b,reason,uuid4(),expected=409)[0]['error'])
        self.request(blocked_path+'/close',self.owner_b,reason,uuid4())
        self.request(shrink_path+'/adjust',self.accountant,reason,uuid4(),expected=403)
        self.request(shrink_path+'/adjust',self.owner_a,reason,uuid4(),expected=404)
        wrong = self.records(company,self.owner_b)
        wrong_path = company+'/products/'+wrong['product']+'/inventory-counts/'+shrink['id']
        self.request(wrong_path+'/adjust',self.owner_b,reason,uuid4(),expected=404)
        key = uuid4()
        applied = self.request(shrink_path+'/adjust',self.owner_b,reason,key)[0]
        self.assertEqual((-2,'adjust'),(applied['difference'],applied['decision']))
        self.assertEqual(applied,self.request(shrink_path+'/adjust',self.owner_b,reason,key)[0])
        self.request(shrink_path+'/adjust',self.owner_b,reason,uuid4(),expected=409)
        after = self.request(route,self.accountant)[0]
        self.assertEqual({'expected':6,'reserved':2,'movement_revision':1},after['position'])
        self.assertEqual(['adjust','close'],[entry['decision'] for entry in after['items']])
        self.assertEqual(reason['reason'],after['items'][0]['review_reason'])
        gain = count(7)
        self.request(route+'/'+gain['id']+'/adjust',self.owner_b,reason,uuid4())
        ledger = self.request(item+'/inventory-ledger',self.accountant)[0]
        movements = [entry for entry in ledger['entries'] if entry['kind']=='adjustment']
        self.assertEqual([(-2,6,reason['reason']),(1,7,reason['reason'])],
                         [(entry['delta'],entry['balance'],entry['note']) for entry in movements])
        self.assertEqual((7,0),(ledger['closing'],ledger['stock_difference']))
        self.assertEqual({'stock':7,'reserved':2,'available':5},ledger['current'])
        with closing(core.connect(self.database)) as db:
            self.assertEqual(0,db.execute('SELECT COUNT(*) FROM journal').fetchone()[0])

    def test_inventory_count_is_scoped_and_rejects_movements_even_if_stock_returns_to_same_quantity(self):
        company = self.approval
        fixture = self.records(company,self.owner_b,self.rep_id)
        item = company+'/products/'+fixture['product']
        route = item+'/inventory-counts'
        initial = self.request(route,self.accountant)[0]
        self.assertEqual({'expected':8,'movement_revision':0,'reserved':0},initial['position'])
        self.assertEqual([],initial['items'])
        self.request(route,self.rep,expected=403)
        self.request(route,self.owner_a,expected=404)
        self.request(self.direct+'/products/'+fixture['product']+'/inventory-counts',self.owner_a,expected=404)
        data = {'counted':7,'expected':8,'movement_revision':0,'note':'مراجعة الرف'}
        self.request(route,self.rep,data,uuid4(),expected=403)
        self.request(route,self.accountant,{**data,'counted':-1},uuid4(),expected=400)
        self.request(route,self.accountant,{**data,'counted':True},uuid4(),expected=400)
        self.request(route,self.accountant,data,expected=400)
        balance = self.request(item+'/inventory-ledger',self.accountant)[0]
        key = uuid4()
        saved = self.request(route,self.accountant,data,key)[0]
        self.assertEqual((8,7,-1),tuple(saved[k] for k in ('expected','counted','difference')))
        self.assertEqual(saved,self.request(route,self.accountant,data,key)[0])
        self.assertEqual(balance,self.request(item+'/inventory-ledger',self.accountant)[0])
        order = self.request(company+'/orders',self.rep,fixture,uuid4())[0]['id']
        order_url = company+'/orders/'+order
        self.request(order_url+'/approve',self.accountant,{},uuid4())
        returned = self.request(order_url+'/returns',self.rep,{'qty':2},uuid4())[0]['id']
        return_url = company+'/returns/'+returned
        self.request(return_url+'/approve',self.accountant,{},uuid4())
        self.request(return_url+'/receive',self.accountant,{},uuid4())
        current = self.request(route,self.owner_b)[0]['position']
        self.assertEqual((8,2),(current['expected'],current['movement_revision']))
        self.assertEqual('inventory_count_changed',self.request(route,self.owner_b,data,uuid4(),expected=409)[0]['error'])
        empty = self.request(route,self.owner_b,{**data,'counted':0,'movement_revision':2},uuid4())[0]
        self.assertEqual(-8,empty['difference'])
        result = self.request(route,self.accountant)[0]
        self.assertEqual([empty['id'],saved['id']],[record['id'] for record in result['items']])
        self.assertEqual(['approval@example.test','accountant@example.test'],
                         [record['email'] for record in result['items']])
        self.assertEqual('مراجعة الرف',result['items'][1]['note'])
        self.assertEqual(8,result['position']['expected'])
        self.assertEqual([],self.request(route+'?page=2',self.accountant)[0]['items'])
        self.request(route+'?page=0',self.accountant,expected=400)

    def test_inventory_ledger_tracks_opening_sales_and_sellable_returns(self):
        company = self.approval
        data = self.records(company,self.owner_b,self.rep_id)
        product = data['product']
        route = company+'/products/'+product+'/inventory-ledger'
        order = self.request(company+'/orders',self.rep,data,uuid4())[0]['id']
        order_path = company+'/orders/'+order
        self.request(order_path+'/approve',self.accountant,{},uuid4())
        return_id = self.request(order_path+'/returns',self.rep,{'qty':2},uuid4())[0]['id']
        return_path = company+'/returns/'+return_id
        self.request(return_path+'/approve',self.accountant,{},uuid4())
        before = self.request(route,self.accountant)[0]
        self.assertNotIn('return',{entry['kind'] for entry in before['entries']})
        self.request(return_path+'/receive',self.accountant,{'sellable_qty':1},uuid4())
        company_id = company.rsplit('/',1)[-1]
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute("UPDATE audit SET created='2026-01-01 21:59:59' WHERE company=? AND subject=?",(company_id,product))
            db.execute("UPDATE journal SET posted_at='2026-01-01 22:00:00' WHERE company=? AND ref IN (?,?)",
                       (company_id,order,return_id))
        route_for_day = route+'?from=2026-01-02&to=2026-01-02'
        data = self.request(route_for_day,self.accountant)[0]
        self.assertEqual((8,1,2,1,7),tuple(data[key] for key in ('opening','incoming','outgoing','damaged','closing')))
        self.assertEqual([('sale',-2,6),('return',1,7)],[(e['kind'],e['delta'],e['balance']) for e in data['entries']])
        self.assertEqual({'stock':7,'reserved':0,'available':7},data['current'])
        self.assertEqual((0,False),(data['stock_difference'],data['inferred_seed']))
        established = self.request(route+'?from=2026-01-01&to=2026-01-01',self.owner_b)[0]
        self.assertEqual((0,8,8),(established['opening'],established['incoming'],established['closing']))
        self.assertEqual('opening',established['entries'][0]['kind'])
        self.request(route_for_day,self.rep,expected=403)
        self.request(route_for_day,self.owner_a,expected=404)
        self.request(self.direct+'/products/'+product+'/inventory-ledger',self.owner_a,expected=404)
        self.request(route+'?page=0',self.owner_b,expected=400)
        self.assertEqual([],self.request(route_for_day+'&page=2',self.owner_b)[0]['entries'])
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute('UPDATE products SET stock=stock+2 WHERE company=? AND id=?',(company_id,product))
        self.assertEqual(2,self.request(route_for_day,self.owner_b)[0]['stock_difference'])
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute('UPDATE products SET stock=stock-2 WHERE company=? AND id=?',(company_id,product))
            db.execute('DELETE FROM inventory_openings WHERE company=? AND product=?',(company_id,product))
        legacy = self.request(route_for_day,self.accountant)[0]
        self.assertEqual((True,None,7),(legacy['inferred_seed'],legacy['stock_difference'],legacy['closing']))
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute("DELETE FROM audit WHERE company=? AND subject=? AND action='product.created'",(company_id,product))
        undated = self.request(route_for_day,self.owner_b)[0]
        self.assertEqual((1,None,None),(undated['undated'],undated['opening'],undated['entries'][0]['balance']))

    def test_damaged_returns_are_credited_but_excluded_from_sellable_stock(self):
        data = self.records(self.direct, self.owner_a, stock=2)
        order = self.request(self.direct + '/orders', self.owner_a, data, uuid4())[0]
        request = self.direct + '/orders/' + order['id'] + '/returns'
        result, _ = self.request(request, self.owner_a, {'qty':2}, uuid4())
        path = self.direct + '/returns/' + result['id']
        self.request(path + '/approve', self.owner_a, {}, uuid4())
        self.request(path + '/receive', self.owner_a, {'sellable_qty':3}, uuid4(), expected=400)
        key = uuid4()
        received, _ = self.request(path + '/receive', self.owner_a, {'sellable_qty':1}, key)
        self.assertEqual(received, self.request(path + '/receive', self.owner_a, {'sellable_qty':1}, key)[0])
        self.request(path + '/receive', self.owner_a, {'sellable_qty':0}, key, expected=409)
        state, _ = self.request(self.direct, self.owner_a)
        product, = state['products']
        self.assertEqual((1,1,1), (product['stock'],product['available'],product['damaged']))
        self.request(self.direct + '/orders', self.owner_a, data, uuid4(), expected=409)
        customer = self.direct + '/customers/' + data['customer']
        self.assertEqual(0, self.request(customer + '/statement', self.owner_a)[0]['balance'])

    def test_refund_is_limited_by_credit_and_cash_then_posted_exactly_once(self):
        data = self.records(self.approval, self.owner_b, self.rep_id)
        customer = self.approval + '/customers/' + data['customer']
        path = customer + '/refunds'
        fund = {'amount':4000,'reason':'رد دفعة زائدة'}
        self.request(path, self.accountant, fund, uuid4(), expected=409)
        self.request(customer + '/receipts', self.rep, {'amount':5000}, uuid4())
        self.request(path, self.rep, fund, uuid4(), expected=403)
        failed, _ = self.request(path, self.accountant, fund, uuid4(), expected=409)
        self.assertEqual('insufficient_cash', failed['error'])
        self.request(customer + '/receipts', self.accountant, {'amount':6000}, uuid4())
        self.request(path, self.accountant, {'amount':11001,'reason':'دفعة'}, uuid4(), expected=409)
        key = uuid4()

        def post(_):
            return self.request(path, self.accountant, fund, key)[0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(post, range(2)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(-7000, results[0]['balance'])
        statement, _ = self.request(customer + '/statement', self.accountant)
        self.assertEqual((-7000,4000,'customer_refund'),
                         (statement['balance'],statement['entries'][-1]['debit'],statement['entries'][-1]['kind']))
        finance = self.request(self.approval, self.accountant)[0]['treasury']
        self.assertEqual(2000, finance['cash'])
        self.assertEqual(5000, finance['balances'][0]['custody'])
        outside = self.direct + '/customers/' + data['customer'] + '/refunds'
        self.request(outside, self.owner_a, fund, uuid4(), expected=404)
        with closing(core.connect(self.database)) as db:
            entry, = db.execute("SELECT debit,credit,amount FROM journal WHERE kind='customer_refund'").fetchall()
            self.assertEqual(('AR','CASH',4000), tuple(entry))

    def test_rep_expenses_share_available_custody_with_handovers(self):
        data = self.records(self.approval, self.owner_b, self.rep_id)
        account = self.approval + '/customers/' + data['customer']
        self.request(account + '/receipts', self.rep, {'amount':10000}, uuid4())
        category_path = self.approval + '/expense-categories'
        root = self.request(category_path, self.owner_b, {'name':'تنقلات'}, uuid4())[0]['id']
        category = self.request(category_path, self.owner_b, {'name':'وقود','parent':root}, uuid4())[0]['id']
        self.request(category_path, self.owner_b, {'name':'وقود','parent':root}, uuid4(), expected=409)
        self.request(category_path, self.rep, {'name':'آخر'}, uuid4(), expected=403)
        other_id = self.member(self.approval, self.owner_b, 'new-rep', 'rep')
        other = self.login('new-rep')
        handover = self.approval + '/handovers'
        url = self.approval + '/expenses'
        record = {'category':category,'amount':6000,'note':'زيارة عميل'}
        path = url + '/' + self.request(url, self.rep, record, uuid4())[0]['id']
        view, _ = self.request(self.approval, other)
        self.assertEqual([], view['expenses']['items'])
        self.assertEqual(other_id, view['treasury']['balances'][0]['rep'])
        self.assertEqual(['تنقلات','تنقلات / وقود'], [c['path'] for c in view['expenses']['categories']])
        self.request(handover, self.rep, {'amount':4001}, uuid4(), expected=409)
        self.request(path + '/reject', self.accountant, {}, uuid4())
        free, = self.request(self.approval, self.rep)[0]['treasury']['balances']
        self.assertEqual((10000,0), (free['custody'],free['pending']))
        path = url + '/' + self.request(url, self.rep, record, uuid4())[0]['id']
        self.request(handover, self.rep, {'amount':4000}, uuid4())
        self.request(path + '/approve', self.rep, {}, uuid4(), expected=403)
        key = uuid4()
        approved, _ = self.request(path + '/approve', self.accountant, {}, key)
        self.assertEqual(approved, self.request(path + '/approve', self.accountant, {}, key)[0])
        self.request(path + '/reject', self.accountant, {}, uuid4(), expected=409)
        view, _ = self.request(self.approval, self.rep)
        balance, = view['treasury']['balances']
        self.assertEqual((4000,4000), (balance['custody'],balance['pending']))
        self.assertEqual(-10000, self.request(account + '/statement', self.rep)[0]['balance'])
        with closing(core.connect(self.database)) as db:
            entry, = db.execute("SELECT debit,credit,amount FROM journal WHERE kind='expense'").fetchall()
            self.assertEqual(('OPERATING_EXPENSE','REP_CUSTODY',6000), tuple(entry))

    def test_cash_expenses_require_existing_category_and_available_cash(self):
        data = self.records(self.direct, self.owner_a)
        account = self.direct + '/customers/' + data['customer']
        self.request(account + '/receipts', self.owner_a, {'amount':10000}, uuid4())
        category = self.request(self.direct + '/expense-categories', self.owner_a,
                                {'name':'إدارة'}, uuid4())[0]['id']
        url = self.direct + '/expenses'
        body = {'category':category,'amount':6000,'note':'مستلزمات'}
        self.request(self.approval + '/expenses', self.accountant, body, uuid4(), expected=404)
        self.request(self.approval + '/expense-categories', self.owner_b,
                     {'name':'فرع','parent':category}, uuid4(), expected=404)
        key = uuid4()
        response, _ = self.request(url, self.owner_a, body, key)
        self.assertEqual(response, self.request(url, self.owner_a, body, key)[0])
        self.assertEqual('approved', response['status'])
        self.request(url, self.owner_a, body, uuid4(), expected=409)
        self.assertEqual(4000, self.request(self.direct, self.owner_a)[0]['treasury']['cash'])
        self.assertEqual(-10000, self.request(account + '/statement', self.owner_a)[0]['balance'])

    def test_financial_report_reconciles_operations_and_limits_rep_scope(self):
        records = self.records(self.approval, self.owner_b, self.rep_id)
        account = self.approval + '/customers/' + records['customer']
        order = self.request(self.approval + '/orders', self.rep, records, uuid4())[0]
        order_path = self.approval + '/orders/' + order['id']
        self.request(order_path + '/approve', self.accountant, {}, uuid4())
        self.request(account + '/receipts', self.rep, {'amount':9500}, uuid4())
        self.request(account + '/receipts', self.accountant, {'amount':500}, uuid4())
        return_id = self.request(order_path + '/returns', self.rep, {'qty':1}, uuid4())[0]['id']
        returned = self.approval + '/returns/' + return_id
        self.request(returned + '/approve', self.accountant, {}, uuid4())
        self.request(returned + '/receive', self.accountant, {}, uuid4())
        self.request(account + '/refunds', self.accountant, {'amount':500,'reason':'دفعة زائدة'}, uuid4())
        handover = self.approval + '/handovers'
        transfer = self.request(handover, self.rep, {'amount':3000}, uuid4())[0]['id']
        self.request(handover + '/' + transfer + '/approve', self.accountant, {}, uuid4())
        category = self.request(self.approval + '/expense-categories', self.owner_b, {'name':'تنقلات'}, uuid4())[0]['id']
        expenses = self.approval + '/expenses'
        note = {'amount':1000,'category':category,'note':'مهمة'}
        pending = self.request(expenses, self.rep, note, uuid4())[0]['id']
        self.request(expenses, self.accountant, {**note,'amount':2000}, uuid4())
        self.request(expenses + '/' + pending + '/approve', self.accountant, {}, uuid4())
        self.request(expenses, self.rep, {**note,'amount':10}, uuid4())
        hidden = self.records(self.approval, self.owner_b)
        foreign = self.request(self.approval + '/orders', self.owner_b, hidden, uuid4())[0]['id']
        self.request(self.approval + '/orders/' + foreign + '/approve', self.accountant, {}, uuid4())

        url = self.approval + '/reports'
        admin, _ = self.request(url, self.accountant)
        self.assertEqual({'invoice':19000,'sale_return':4750,'receipt':10000,
                          'customer_refund':500,'expense':3000,'handover':3000,'visit':0,
                          'cash_shortage':0,'cash_surplus':0,'supplier_invoice':0,'supplier_payment':0,'supplier_return':0,'supplier_refund':0},
                         {kind: row['amount'] for kind,row in admin['totals'].items()})
        self.assertEqual(14250, admin['net_sales'])
        self.assertEqual({'due':9500,'credit':4750,'cash':1000,'custody':5500}, admin['snapshot'])
        self.assertEqual(9, admin['count'])
        rep, _ = self.request(url, self.rep)
        self.assertEqual(4750, rep['net_sales'])
        self.assertEqual({'due':0,'credit':4750,'custody':5500}, rep['snapshot'])
        self.assertEqual(5, rep['count'])
        self.assertEqual(9500, rep['totals']['receipt']['amount'])
        self.assertEqual(1000, rep['totals']['expense']['amount'])
        self.assertNotIn('customer_refund', rep['totals'])
        self.request(self.direct + '/reports', self.rep, expected=404)
        filtered, _ = self.request(url + '?kind=expense', self.accountant)
        self.assertEqual(2, filtered['count'])
        self.assertEqual({'expense'}, {item['kind'] for item in filtered['operations']})
        self.assertEqual(admin['totals'], filtered['totals'])

        reconciliation = self.request(self.approval+'/reconciliation',self.accountant)[0]
        self.assertEqual((9,0),(reconciliation['checked_documents'],reconciliation['count']))
        balance = self.request(self.approval+'/trial-balance',self.accountant)[0]
        self.assertEqual(0,balance['undated_entries'])
        rows = {row['account']:row for row in balance['accounts']}
        self.assertEqual(40250,balance['totals']['debit'])
        self.assertEqual(40250,balance['totals']['credit'])
        self.assertEqual(19000,balance['totals']['closing_debit'])
        self.assertEqual(19000,balance['totals']['closing_credit'])
        self.assertEqual(admin['snapshot']['due']-admin['snapshot']['credit'],rows['AR']['closing_debit'])
        self.assertEqual(admin['snapshot']['cash'],rows['CASH']['closing_debit'])
        self.assertEqual(admin['snapshot']['custody'],rows['REP_CUSTODY']['closing_debit'])

    def test_reconciliation_finds_document_errors_without_cross_company_access(self):
        path = self.approval
        route = path+'/reconciliation'
        fixture = self.records(path,self.owner_b,self.rep_id)
        orders = path+'/orders'
        order = self.request(orders,self.rep,fixture,uuid4())[0]['id']
        self.request(orders+'/'+order+'/approve',self.accountant,{},uuid4())
        pending = self.request(orders,self.rep,fixture,uuid4())[0]['id']
        receipt_path = path+'/customers/'+fixture['customer']+'/receipts'
        receipt = self.request(receipt_path,self.rep,{'amount':850},uuid4())[0]['id']
        self.request(receipt_path,self.accountant,{'amount':300},uuid4())
        baseline = self.request(route,self.accountant)[0]
        self.assertEqual((3,0,[]),(baseline['checked_documents'],baseline['count'],baseline['issues']))
        company_id = path.rsplit('/',1)[-1]
        other_id = self.direct.rsplit('/',1)[-1]
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute("DELETE FROM journal WHERE company=? AND kind='invoice' AND ref=?",(company_id,order))
            db.execute("UPDATE journal SET debit='SALES_RETURNS',amount=900 WHERE company=? AND ref=?",
                       (company_id,receipt))
            db.execute("""INSERT INTO journal (company,kind,ref,debit,credit,amount) VALUES
                          (?,'invoice',?,'AR','SALES',9500),
                          (?,'receipt','orphan-journal','CASH','AR',250),
                          (?,'invoice',?,'AR','SALES',9500)""",(company_id,pending,company_id,other_id,order))
        result = self.request(route,self.accountant)[0]
        self.assertEqual(result,self.request(route,self.owner_b)[0])
        self.assertEqual(3,result['checked_documents'])
        self.assertEqual(4,result['count'])
        self.assertEqual({'missing':1,'orphan':1,'premature':1,'mismatch':1},result['counts'])
        rows = {row['issue']:row for row in result['issues']}
        self.assertEqual((order,9500,None),tuple(rows['missing'][key] for key in ('ref','document_amount','journal_amount')))
        self.assertEqual((receipt,850,900,1,1),tuple(rows['mismatch'][key] for key in
                         ('ref','document_amount','journal_amount','wrong_amount','wrong_accounts')))
        self.assertEqual(pending,rows['premature']['ref'])
        self.assertEqual('orphan-journal',rows['orphan']['ref'])
        self.assertEqual(1,self.request(self.direct+'/reconciliation',self.owner_a)[0]['count'])
        self.request(route,self.rep,expected=403)
        self.request(route,self.owner_a,expected=404)
        self.request(route,self.master,expected=404)
        self.request(route+'?page=0',self.owner_b,expected=400)
        self.assertEqual([],self.request(route+'?page=2',self.owner_b)[0]['issues'])
        self.assertEqual(result,self.request(route,self.accountant)[0])

    def test_cash_count_review_posts_once_obeys_lock_and_rejects_stale_counts(self):
        company = self.approval
        route = company+'/cash-counts'
        records = self.records(company,self.owner_b,self.rep_id)
        receipts = company+'/customers/'+records['customer']+'/receipts'
        self.request(receipts,self.accountant,{'amount':10000},uuid4())

        def count(amount):
            position = self.request(route,self.accountant)[0]['position']
            return self.request(route,self.accountant,{'counted':amount,'note':'','journal_revision':position['journal_revision']},uuid4())[0]

        stale = count(9800)
        latest = count(9500)
        actions = route+'/'+latest['id']
        reason = {'reason':'إثبات فرق العد'}
        self.request(actions+'/adjust',self.accountant,reason,uuid4(),expected=403)
        self.request(actions+'/adjust',self.owner_a,reason,uuid4(),expected=404)
        stale_action = route+'/'+stale['id']
        self.assertEqual('cash_count_stale',self.request(stale_action+'/adjust',self.owner_b,reason,uuid4(),expected=409)[0]['error'])
        self.request(stale_action+'/close',self.owner_b,reason,uuid4())
        lock_url = company+'/posting-period'
        today = self.request(lock_url,self.accountant)[0]['today']
        self.request(lock_url+'/close',self.owner_b,{'through':today,'revision':0,**reason})
        key = uuid4()
        self.assertEqual('posting_period_closed',self.request(actions+'/adjust',self.owner_b,reason,key,expected=409)[0]['error'])
        self.request(lock_url+'/reopen',self.owner_b,{'revision':1,**reason})
        adjusted = self.request(actions+'/adjust',self.owner_b,reason,key)[0]
        self.assertEqual((-500,'adjust'),(adjusted['difference'],adjusted['decision']))
        self.assertEqual(adjusted,self.request(actions+'/adjust',self.owner_b,reason,key)[0])
        self.request(actions+'/close',self.owner_b,reason,uuid4(),expected=409)
        result = self.request(route,self.accountant)[0]
        self.assertEqual(9500,result['position']['expected'])
        self.assertEqual(['adjust','close'],[item['decision'] for item in result['items']])
        self.assertEqual(reason['reason'],result['items'][0]['review_reason'])
        moved = count(9900)
        self.request(receipts,self.accountant,{'amount':100},uuid4())
        self.assertEqual('cash_count_stale',self.request(route+'/'+moved['id']+'/adjust',self.owner_b,reason,uuid4(),expected=409)[0]['error'])
        surplus = count(9900)
        self.request(route+'/'+surplus['id']+'/adjust',self.owner_b,reason,uuid4())
        report = self.request(company+'/reports',self.accountant)[0]
        self.assertEqual((500,300,9900),(report['totals']['cash_shortage']['amount'],
                         report['totals']['cash_surplus']['amount'],report['snapshot']['cash']))
        self.assertNotIn('cash_shortage',self.request(company+'/reports',self.rep)[0]['totals'])
        ledger = self.request(company+'/account-ledger?account=CASH',self.accountant)[0]
        self.assertEqual(9900,ledger['closing'])
        self.assertEqual({'cash_shortage','cash_surplus'}, {e['kind'] for e in ledger['entries'] if e['ref'] in (latest['id'],surplus['id'])})
        balance = self.request(company+'/trial-balance',self.accountant)[0]
        self.assertEqual(balance['totals']['debit'],balance['totals']['credit'])
        reconciliation = self.request(company+'/reconciliation',self.accountant)[0]
        self.assertEqual((4,0),(reconciliation['checked_documents'],reconciliation['count']))

    def test_cash_count_snapshots_cash_only_and_rejects_changed_journal(self):
        path = self.approval
        route = path+'/cash-counts'
        data = self.records(path,self.owner_b,self.rep_id)
        receipts = path+'/customers/'+data['customer']+'/receipts'
        form = {'counted':0,'note':'','journal_revision':0}
        empty = self.request(route,self.accountant)[0]
        self.assertEqual({'expected':0,'journal_revision':0},empty['position'])
        self.request(route,self.rep,expected=403)
        self.request(route,self.owner_a,expected=404)
        self.request(route,self.master,expected=404)
        self.request(route,self.rep,form,uuid4(),expected=403)
        self.request(route,self.accountant,{**form,'counted':-1},uuid4(),expected=400)
        self.request(route,self.accountant,form,expected=400)
        self.request(receipts,self.rep,{'amount':800},uuid4())
        self.assertEqual(empty['position'],self.request(route,self.accountant)[0]['position'])
        handover = self.request(path+'/handovers',self.rep,{'amount':500},uuid4())[0]['id']
        self.assertEqual(empty['position'],self.request(route,self.accountant)[0]['position'])
        first = self.request(route,self.accountant,form,uuid4())[0]
        self.assertEqual((0,0),(first['expected'],first['difference']))
        self.request(path+'/handovers/'+handover+'/approve',self.accountant,{},uuid4())
        self.assertEqual('cash_count_changed',self.request(route,self.accountant,form,uuid4(),expected=409)[0]['error'])
        snapshot = self.request(route,self.accountant)[0]['position']
        self.assertEqual(500,snapshot['expected'])
        before = self.request(path+'/trial-balance',self.accountant)[0]
        report = {'counted':475,'note':'مراجعة الفكة','journal_revision':snapshot['journal_revision']}
        key = uuid4()
        count = self.request(route,self.accountant,report,key)[0]
        self.assertEqual((500,475,-25),tuple(count[field] for field in ('expected','counted','difference')))
        self.assertEqual(before,self.request(path+'/trial-balance',self.accountant)[0])
        category = self.request(path+'/expense-categories',self.owner_b,{'name':'تشغيل'},uuid4())[0]['id']
        self.request(receipts,self.accountant,{'amount':100},uuid4())
        self.request(path+'/expenses',self.accountant,{'category':category,'amount':100,'note':'تشغيل'},uuid4())
        after = self.request(route,self.owner_b)[0]
        self.assertEqual(500,after['position']['expected'])
        self.assertNotEqual(snapshot['journal_revision'],after['position']['journal_revision'])
        self.assertEqual('cash_count_changed',self.request(route,self.accountant,report,uuid4(),expected=409)[0]['error'])
        self.assertEqual(count,self.request(route,self.accountant,report,key)[0])
        surplus = self.request(route,self.owner_b,{'counted':515,'note':'','journal_revision':after['position']['journal_revision']},
                               uuid4())[0]
        self.assertEqual(15,surplus['difference'])
        results = self.request(route,self.owner_b)[0]
        self.assertEqual(3,results['count'])
        self.assertEqual(['','مراجعة الفكة',''],[item['note'] for item in results['items']])
        self.assertEqual([15,-25,0],[item['difference'] for item in results['items']])
        self.assertEqual([],self.request(self.direct+'/cash-counts',self.owner_a)[0]['items'])
        self.request(route+'?page=0',self.accountant,expected=400)
        company_id = path.rsplit('/',1)[-1]
        with closing(core.connect(self.database)) as db:
            audit_count = core.one(db,"SELECT COUNT(*) FROM audit WHERE company=? AND action='cash_count.recorded'",company_id)[0]
        self.assertEqual(3,audit_count)

    def test_period_closure_blocks_all_postings_and_preserves_pending_state(self):
        path = self.approval
        period = path+'/posting-period'
        orders = path+'/orders'
        records = self.records(path,self.owner_b,self.rep_id)
        customer = path+'/customers/'+records['customer']
        receipts = customer+'/receipts'
        invoice = self.request(orders,self.rep,records,uuid4())[0]['id']
        self.request(orders+'/'+invoice+'/approve',self.accountant,{},uuid4())
        self.request(receipts,self.rep,{'amount':12000},uuid4())
        self.request(receipts,self.accountant,{'amount':5000},uuid4())
        pending_order = self.request(orders,self.rep,records,uuid4())[0]['id']
        approval = orders+'/'+pending_order+'/approve'
        returned = self.request(orders+'/'+invoice+'/returns',self.rep,{'qty':1},uuid4())[0]['id']
        self.request(path+'/returns/'+returned+'/approve',self.accountant,{},uuid4())
        handover = self.request(path+'/handovers',self.rep,{'amount':1500},uuid4())[0]['id']
        category = self.request(path+'/expense-categories',self.owner_b,{'name':'تشغيل'},uuid4())[0]['id']
        expense = {'category':category,'amount':300,'note':'توصيل'}
        pending_expense = self.request(path+'/expenses',self.rep,expense,uuid4())[0]['id']
        opening = self.request(period,self.accountant)[0]
        self.assertIsNone(opening['closed_through'])
        request = {'through':opening['today'],'revision':0,'reason':'مطابقة اليوم'}
        self.request(period,self.rep,expected=403)
        self.request(period,self.owner_a,expected=404)
        self.request(period+'/close',self.accountant,request,expected=403)
        self.request(period+'/close',self.owner_b,{**request,'through':'9999-01-01'},expected=400)
        closed = self.request(period+'/close',self.owner_b,request)[0]
        self.assertEqual((opening['today'],1),(closed['closed_through'],closed['revision']))
        self.request(period+'/close',self.owner_b,request,expected=409)
        balance_before = self.request(path+'/trial-balance',self.accountant)[0]
        for route, actor, data in (
            (approval,self.accountant,{}),
            (receipts,self.rep,{'amount':100}),
            (customer+'/refunds',self.accountant,{'amount':100,'reason':'رد زائد'}),
            (path+'/returns/'+returned+'/receive',self.accountant,{}),
            (path+'/handovers/'+handover+'/approve',self.accountant,{}),
            (path+'/expenses/'+pending_expense+'/approve',self.accountant,{}),
            (path+'/expenses',self.accountant,expense),
        ):
            failure = self.request(route,actor,data,uuid4(),expected=409)[0]
            self.assertEqual('posting_period_closed',failure['error'],route)
        self.assertEqual(balance_before,self.request(path+'/trial-balance',self.accountant)[0])
        other = self.records(self.direct,self.owner_a)
        self.assertEqual('invoiced',self.request(self.direct+'/orders',self.owner_a,other,uuid4())[0]['status'])
        reopen = {'revision':1,'reason':'استكمال عمليات اليوم'}
        self.request(period+'/reopen',self.accountant,reopen,expected=403)
        self.request(period+'/reopen',self.owner_b,{**reopen,'revision':0},expected=409)
        opened = self.request(period+'/reopen',self.owner_b,reopen)[0]
        self.assertEqual((None,2),(opened['closed_through'],opened['revision']))
        posted = self.request(approval,self.accountant,{},uuid4())[0]
        self.assertEqual('invoiced',posted['status'])
        self.request(path+'/returns/'+returned+'/receive',self.accountant,{},uuid4())
        self.request(path+'/handovers/'+handover+'/approve',self.accountant,{},uuid4())
        self.request(path+'/expenses/'+pending_expense+'/approve',self.accountant,{},uuid4())
        company_id = path.rsplit('/',1)[-1]
        with closing(core.connect(self.database)) as db:
            history = core.rows(db,"""SELECT a.action,o.payload FROM audit a JOIN outbox o ON o.id=a.id
                                       WHERE a.company=? AND a.action LIKE 'ledger.period_%' ORDER BY a.id""",company_id)
            timestamp = core.one(db,'SELECT posted_at FROM journal WHERE company=? AND ref=?',company_id,pending_order)
        self.assertIsNotNone(timestamp['posted_at'])
        self.assertEqual(['ledger.period_closed','ledger.period_reopened'],[row['action'] for row in history])
        self.assertEqual(reopen['reason'],json.loads(history[-1]['payload'])['reason'])

    def test_company_chart_names_are_versioned_and_preserve_postings(self):
        route = self.approval+'/chart-of-accounts'
        account = route+'/AR'
        defaults = self.request(route,self.accountant)[0]['accounts']
        self.assertEqual(10,len(defaults))
        before = next(row for row in defaults if row['code']=='AR')
        self.assertEqual(('حسابات العملاء','asset','debit',0),
                         (before['name'],before['category'],before['normal_side'],before['revision']))
        self.request(route,self.rep,expected=403)
        self.request(route,self.master,expected=404)
        self.request(route,self.owner_a,expected=404)
        name = 'ذمم عملاء التوزيع'
        update = {'display_name':name,'revision':0}
        self.request(account,self.accountant,update,expected=403)
        self.request(account,self.owner_a,update,expected=404)
        self.request(route+'/UNKNOWN',self.owner_b,update,expected=404)
        self.request(account,self.owner_b,{**update,'display_name':'x'*81},expected=400)
        self.request(account,self.owner_b,{**update,'display_name':'اسم\nحساب'},expected=400)
        records = self.records(self.approval,self.owner_b,self.rep_id)
        orders = self.approval+'/orders'
        order = self.request(orders,self.rep,records,uuid4())[0]['id']
        self.request(orders+'/'+order+'/approve',self.accountant,{},uuid4())
        changed = self.request(account,self.owner_b,update)[0]
        self.assertEqual((name,1),(changed['name'],changed['revision']))
        self.request(account,self.owner_b,update,expected=409)
        same = self.request(account,self.owner_b,{**update,'revision':1})[0]
        self.assertEqual(changed,same)
        renamed = self.request(self.approval+'/trial-balance',self.accountant)[0]['accounts']
        ar = next(row for row in renamed if row['account']=='AR')
        self.assertEqual((name,9500),(ar['name'],ar['closing_debit']))
        other = self.request(self.direct+'/chart-of-accounts',self.owner_a)[0]['accounts']
        self.assertEqual(defaults,other)
        reset = self.request(account,self.owner_b,{'display_name':'','revision':1})[0]
        self.assertEqual(('حسابات العملاء',None,2),(reset['name'],reset['display_name'],reset['revision']))
        company_id = self.approval.rsplit('/',1)[-1]
        with closing(core.connect(self.database)) as db:
            posting = core.one(db,'SELECT debit,amount FROM journal WHERE company=? AND ref=?',company_id,order)
            self.assertEqual(('AR',9500),tuple(posting))
            changes = core.rows(db,"""SELECT a.actor,o.payload FROM audit a JOIN outbox o ON o.id=a.id
                                       WHERE a.company=? AND a.action='ledger.account_renamed' ORDER BY a.id""",company_id)
        self.assertEqual(2,len(changes))
        self.assertEqual([name,'حسابات العملاء'],[json.loads(row['payload'])['name'] for row in changes])

    def test_trial_balance_uses_posted_journal_only_with_cairo_periods(self):
        path = self.approval
        records = self.records(path, self.owner_b, self.rep_id)
        orders = path + '/orders'
        previous = self.request(orders, self.rep, records, uuid4())[0]['id']
        self.request(orders+'/'+previous+'/approve', self.accountant, {}, uuid4())
        pending = self.request(orders, self.rep, records, uuid4())[0]['id']
        undated = self.request(orders, self.rep, records, uuid4())[0]['id']
        self.request(orders+'/'+undated+'/approve', self.accountant, {}, uuid4())
        key = uuid4()
        receipt = path+'/customers/'+records['customer']+'/receipts'
        payment = self.request(receipt,self.rep,{'amount':3000},key)[0]
        self.assertEqual(payment,self.request(receipt,self.rep,{'amount':3000},key)[0])
        self.request(self.direct+'/orders',self.owner_a,self.records(self.direct,self.owner_a),uuid4())
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute("UPDATE audit SET created=? WHERE action='invoice.posted' AND subject=?",
                       ('2026-01-01 21:59:59',previous))
            db.execute("UPDATE audit SET created=? WHERE company=? AND action='invoice.posted'",
                       ('2026-01-01 22:00:00',self.direct))
            db.execute("UPDATE receipts SET created=? WHERE id=?",('2026-01-01 22:00:00',payment['id']))
            db.execute("DELETE FROM outbox WHERE id IN (SELECT id FROM audit WHERE subject=?)",(undated,))
            db.execute("DELETE FROM audit WHERE action='invoice.posted' AND subject=?",(undated,))
            db.execute("UPDATE journal SET posted_at=NULL WHERE ref IN (?,?,?)",(previous,payment['id'],undated))
            self.assertIsNone(core.one(db,'SELECT amount FROM journal WHERE ref=?',pending))
        route = path+'/trial-balance?from=2026-01-02&to=2026-01-02'
        result = self.request(route,self.accountant)[0]
        self.assertEqual(result,self.request(route,self.owner_b)[0])
        self.request(route,self.rep,expected=403)
        self.request(route,self.master,expected=404)
        self.request(route,self.owner_a,expected=404)
        self.request(route+'&page=1',self.accountant,expected=400)
        self.assertEqual(1,result['undated_entries'])
        rows = {row['account']:row for row in result['accounts']}
        self.assertEqual({'account':'AR','name':'حسابات العملاء','opening_debit':9500,'opening_credit':0,'debit':0,
                          'credit':3000,'closing_debit':6500,'closing_credit':0},rows['AR'])
        self.assertEqual(3000,rows['REP_CUSTODY']['closing_debit'])
        self.assertEqual({'opening_debit':9500,'opening_credit':9500,'debit':3000,'credit':3000,
                          'closing_debit':9500,'closing_credit':9500},result['totals'])
        next_day = self.request(path+'/trial-balance?from=2026-01-03',self.accountant)[0]
        self.assertEqual(0,next_day['totals']['debit'])
        self.assertEqual(9500,next_day['totals']['opening_debit'])

        ledger_url = path+'/account-ledger?account=AR&from=2026-01-02&to=2026-01-02'
        ledger = self.request(ledger_url,self.accountant)[0]
        self.assertEqual((9500,0,3000,6500,1,1),
                         tuple(ledger[field] for field in ('opening','debit','credit','closing','undated_entries','count')))
        entry, = ledger['entries']
        self.assertEqual((payment['id'],'receipt','REP_CUSTODY',0,3000,6500),
                         tuple(entry[field] for field in ('ref','kind','other_account','debit_amount','credit_amount','balance')))
        self.assertEqual('عهد المناديب',entry['other_name'])
        self.assertEqual('عميل',entry['customer'])
        self.request(ledger_url,self.rep,expected=403)
        self.request(ledger_url,self.master,expected=404)
        self.request(ledger_url,self.owner_a,expected=404)
        self.request(path+'/account-ledger?account=UNKNOWN',self.accountant,expected=404)
        self.request(path+'/account-ledger?account=AR&page=0',self.accountant,expected=400)

    def test_report_day_boundaries_and_pagination(self):
        records = self.records(self.direct, self.owner_a)
        account = self.direct + '/customers/' + records['customer'] + '/receipts'
        refs = [self.request(account, self.owner_a, {'amount':100}, uuid4())[0]['id'] for _ in range(32)]
        with closing(core.connect(self.database)) as db, core.write(db):
            db.executemany('UPDATE receipts SET created=? WHERE id=?',
                           [('2026-01-01 22:00:00', ref) for ref in refs[:31]] + [('2026-01-01 21:59:59', refs[-1])])
            db.executemany('UPDATE journal SET posted_at=(SELECT created FROM receipts WHERE id=?) WHERE ref=?',
                           [(ref,ref) for ref in refs])
        path = self.direct + '/reports?from=2026-01-02&to=2026-01-02'
        first, _ = self.request(path, self.owner_a)
        second, _ = self.request(path + '&page=2', self.owner_a)
        self.assertEqual((31,3100,30), (first['count'],first['totals']['receipt']['amount'],len(first['operations'])))
        self.assertEqual(1, len(second['operations']))
        self.assertNotIn(second['operations'][0]['ref'], {item['ref'] for item in first['operations']})
        self.assertNotIn(refs[-1], {item['ref'] for item in first['operations'] + second['operations']})
        ledger_path = self.direct+'/account-ledger?account=AR&from=2026-01-02&to=2026-01-02'
        ledger_first = self.request(ledger_path,self.owner_a)[0]
        ledger_next = self.request(ledger_path+'&page=2',self.owner_a)[0]
        self.assertEqual((31,-100,-3200),(ledger_first['count'],ledger_first['opening'],ledger_first['closing']))
        self.assertEqual((refs[0],-200),(ledger_first['entries'][0]['ref'],ledger_first['entries'][0]['balance']))
        self.assertEqual((refs[29],-3100),(ledger_first['entries'][-1]['ref'],ledger_first['entries'][-1]['balance']))
        last, = ledger_next['entries']
        self.assertEqual((refs[30],-3200),(last['ref'],last['balance']))

        invalid = self.direct + '/reports?from=2026-01-03&to=2026-01-01'
        self.request(invalid, self.owner_a, expected=400)

    def test_item_movement_preserves_team_at_order_creation(self):
        data = self.records(self.approval, self.owner_b, self.rep_id, stock=10)
        teams_path = self.approval + '/sales-teams'
        members = self.approval + '/sales-team-members'
        self.request(teams_path, self.accountant, {'name':'ممنوع'}, uuid4(), expected=403)
        first = self.request(teams_path, self.owner_b, {'name':'الفريق الأول'}, uuid4())[0]['id']
        second = self.request(teams_path, self.owner_b, {'name':'الفريق الثاني'}, uuid4())[0]['id']
        key = uuid4()
        fields = {'rep':self.rep_id,'team':first}
        assigned, _ = self.request(members, self.owner_b, fields, key)
        self.assertEqual(assigned, self.request(members, self.owner_b, fields, key)[0])
        orders = self.approval + '/orders'
        original, _ = self.request(orders, self.rep, data, uuid4())
        self.request(members, self.owner_b, {'rep':self.rep_id,'team':second}, uuid4())
        sale_path = orders + '/' + original['id']
        self.request(sale_path + '/approve', self.accountant, {}, uuid4())
        later, _ = self.request(orders, self.rep, {**data,'qty':3}, uuid4())
        self.request(orders + '/' + later['id'] + '/approve', self.accountant, {}, uuid4())
        returned, _ = self.request(sale_path + '/returns', self.rep, {'qty':2}, uuid4())
        return_path = self.approval + '/returns/' + returned['id']
        self.request(return_path + '/approve', self.accountant, {}, uuid4())
        self.request(return_path + '/receive', self.accountant, {'sellable_qty':1}, uuid4())
        current = self.request(self.approval, self.owner_b)[0]['teams']['items']
        distribution = {team['id']:(team['reps'],team['customers']) for team in current}
        self.assertEqual({first:(0,0),second:(1,1)}, distribution)
        report = self.approval + '/item-report'
        compare = report + '?first=' + first + '&second=' + second
        result, _ = self.request(compare, self.accountant)
        item, = result['products']
        self.assertEqual([first,second],[group['id'] for group in result['groups']])
        self.assertEqual([{'sold':2,'returned':2,'sellable':1,'damaged':1},
                          {'sold':3,'returned':0,'sellable':0,'damaged':0}], item['quantities'])
        self.request(compare, self.rep, expected=403)
        rep_item, = self.request(report, self.rep)[0]['products']
        self.assertEqual([{'sold':5,'returned':2,'sellable':1,'damaged':1}], rep_item['quantities'])
        self.assertEqual([], self.request(report + '?from=2025-01-01', self.accountant)[0]['products'])

    def test_item_report_includes_legacy_unassigned_but_excludes_other_scopes(self):
        hidden = self.records(self.approval, self.owner_b)
        order, _ = self.request(self.approval + '/orders', self.owner_b, hidden, uuid4())
        self.request(self.approval + '/orders/' + order['id'] + '/approve', self.accountant, {}, uuid4())
        team = self.request(self.approval + '/sales-teams',self.owner_b,{'name':'فريق'},uuid4())[0]['id']
        other = self.request(self.direct + '/sales-teams',self.owner_a,{'name':'فريق'},uuid4())[0]['id']
        path = self.approval + '/item-report'
        self.assertEqual(1, len(self.request(path, self.owner_b)[0]['products']))
        self.assertEqual([], self.request(path + '?first=' + team, self.accountant)[0]['products'])
        self.assertEqual([], self.request(path, self.rep)[0]['products'])
        self.request(path + '?first=' + other, self.accountant, expected=404)
        self.request(self.approval + '/sales-team-members', self.owner_b,
                     {'rep':self.rep_id,'team':other}, uuid4(), expected=404)

    def test_plan_review_and_visit_execution_flow(self):
        data = self.records(self.approval, self.owner_b, self.rep_id)
        today = fieldwork.today().isoformat()
        items = self.approval + '/weekly-plan-items'
        visits = self.approval + '/visits'
        workspace = self.approval + '/fieldwork'
        fields = {'customer':data['customer'],'date':today}
        item, _ = self.request(items, self.rep, fields, uuid4())
        self.request(items, self.rep, fields, uuid4(), expected=409)
        plan = self.approval + '/weekly-plans/' + item['plan']
        self.request(visits, self.rep, {'plan_item':item['id']}, uuid4(), expected=409)
        self.request(plan + '/approve', self.rep, {}, uuid4(), expected=403)
        self.request(plan + '/submit', self.rep, {}, uuid4())
        self.request(items + '/' + item['id'] + '/remove', self.rep, {}, uuid4(), expected=409)
        self.request(plan + '/revise', self.accountant, {'note':'راجع الموعد'}, uuid4())
        draft = self.request(workspace, self.rep)[0]['plans'][0]
        self.assertEqual(('draft','راجع الموعد'), (draft['status'],draft['review_note']))
        self.request(plan + '/submit', self.rep, {}, uuid4())
        self.request(plan + '/approve', self.accountant, {}, uuid4())
        key = uuid4()
        payload = {'plan_item':item['id'],'notes':'تمت المقابلة'}
        result, _ = self.request(visits, self.rep, payload, key)
        self.assertEqual(result, self.request(visits, self.rep, payload, key)[0])
        self.request(visits, self.rep, payload, uuid4(), expected=409)
        self.request(visits, self.rep, {'customer':data['customer']}, uuid4())
        actual, _ = self.request(workspace, self.accountant)
        self.assertEqual(40, actual['target'])
        self.assertEqual(1, actual['plans'][0]['completed'])
        self.assertEqual(2, len(actual['visits']))
        report, _ = self.request(self.approval + '/reports?kind=visit', self.rep)
        self.assertEqual({'count':2,'amount':0}, report['totals']['visit'])
        self.assertEqual(['visit','visit'], [row['kind'] for row in report['operations']])

    def test_plan_and_visit_scope_checks(self):
        data = self.records(self.approval, self.owner_b, self.rep_id)
        hidden = self.records(self.approval, self.owner_b)
        self.member(self.approval, self.owner_b, 'field-other-rep', 'rep')
        other = self.login('field-other-rep')
        day = fieldwork.today()
        tomorrow = (day + timedelta(days=1)).isoformat()
        items = self.approval + '/weekly-plan-items'
        visits = self.approval + '/visits'
        self.request(items, self.rep, {'customer':hidden['customer'],'date':tomorrow}, uuid4(), expected=404)
        self.request(visits, self.rep, {'customer':hidden['customer']}, uuid4(), expected=404)
        item, _ = self.request(items, self.rep, {'customer':data['customer'],'date':tomorrow}, uuid4())
        plan = self.approval + '/weekly-plans/' + item['plan']
        self.request(plan + '/submit', other, {}, uuid4(), expected=404)
        self.request(plan + '/submit', self.rep, {}, uuid4())
        self.request(plan + '/approve', self.accountant, {}, uuid4())
        self.request(visits, self.rep, {'plan_item':item['id']}, uuid4(), expected=409)
        self.request(visits, other, {'plan_item':item['id']}, uuid4(), expected=404)
        field = '/fieldwork?week=' + tomorrow
        self.assertEqual([], self.request(self.approval + field, other)[0]['plans'])
        self.assertEqual([], self.request(self.direct + field, self.owner_a)[0]['plans'])

    def test_visit_location_stores_first_site_and_rejects_outside_visits(self):
        data = self.records(self.approval, self.owner_b, self.rep_id)
        policy = '/master' + self.approval + '/visit-location'
        self.request(policy, self.owner_b, {'required':True}, expected=403)
        self.request(policy, self.master, {'required':True})
        self.assertTrue(self.request(self.approval + '/fieldwork', self.rep)[0]['location_required'])
        self.assertFalse(self.request(self.direct + '/fieldwork', self.owner_a)[0]['location_required'])
        visits = self.approval + '/visits'
        intent = {'customer':data['customer'],'notes':'مقابلة العميل'}
        site = {'latitude':30.0,'longitude':31.0,'accuracy':15,'captured_at':time()*1000}
        self.request(visits,self.rep,intent,uuid4(),expected=400)
        invalid, _ = self.request(visits,self.rep,{**intent,'location':{**site,'accuracy':51}},uuid4(),expected=400)
        self.assertEqual('visit_location_inaccurate', invalid['error'])
        expired, _ = self.request(visits,self.rep,{**intent,'location':{**site,'captured_at':0}},uuid4(),expected=400)
        self.assertEqual('visit_location_expired', expired['error'])
        key = uuid4()
        initial, _ = self.request(visits,self.rep,{**intent,'location':site},key)
        near = {**site,'latitude':30.0007,'captured_at':time()*1000}
        self.assertEqual(initial, self.request(visits,self.rep,{**intent,'location':near},key)[0])
        self.request(visits,self.rep,{**intent,'location':near},uuid4())
        far = {**site,'latitude':30.001,'captured_at':time()*1000}
        denied, _ = self.request(visits,self.rep,{**intent,'location':far},uuid4(),expected=409)
        self.assertEqual('visit_outside_radius', denied['error'])
        actual = self.request(self.approval + '/fieldwork', self.rep)[0]['visits']
        self.assertEqual(2, len(actual))
        self.assertAlmostEqual(77.8, actual[0]['location_distance'], places=1)
        self.assertNotIn('latitude', actual[0])
        self.request(policy,self.master,{'required':False})
        self.request(visits,self.rep,{**intent,'location':far},uuid4())
        with closing(core.connect(self.database)) as db:
            anchor, = db.execute('SELECT latitude,longitude,first_visit FROM customer_visit_sites').fetchall()
            self.assertEqual((30.0,31.0,initial['id']), tuple(anchor))
            self.assertEqual(2, db.execute('SELECT COUNT(*) FROM visit_location_checks').fetchone()[0])

    def test_location_policy_applies_to_planned_visits_before_posting(self):
        data = self.records(self.approval, self.owner_b, self.rep_id)
        items = self.approval + '/weekly-plan-items'
        item, _ = self.request(items, self.rep, {'customer':data['customer'],'date':fieldwork.today().isoformat()},uuid4())
        plan = self.approval + '/weekly-plans/' + item['plan']
        self.request(plan + '/submit',self.rep,{},uuid4())
        self.request(plan + '/approve',self.accountant,{},uuid4())
        self.request('/master' + self.approval + '/visit-location',self.master,{'required':True})
        visits = self.approval + '/visits'
        self.request(visits,self.rep,{'plan_item':item['id']},uuid4(),expected=400)
        self.assertEqual(0, self.request(self.approval + '/fieldwork',self.rep)[0]['plans'][0]['completed'])
        coordinates = {'latitude':30.0,'longitude':31.0,'accuracy':20,'captured_at':time()*1000}
        self.request(visits,self.rep,{'plan_item':item['id'],'location':coordinates},uuid4())
        self.assertEqual(1, self.request(self.approval + '/fieldwork',self.rep)[0]['plans'][0]['completed'])

    def test_manual_followup_is_scoped_and_tracks_reschedule_and_outcome(self):
        data = self.records(self.approval, self.owner_b, self.rep_id)
        hidden = self.records(self.approval, self.owner_b)
        url = self.approval + '/followups'
        today = fieldwork.today()
        payload = {'customer':data['customer'],'date':today.isoformat(),'reason':'collection','note':'مراجعة التحصيل'}
        self.request(url,self.rep,{**payload,'customer':hidden['customer']},uuid4(),expected=404)
        owner_task, _ = self.request(url,self.owner_b,{**payload,'customer':hidden['customer']},uuid4())
        self.request(url + '/' + owner_task['id'] + '/complete',self.rep,{'outcome':'تم'},uuid4(),expected=404)
        key = uuid4()
        result, _ = self.request(url,self.rep,payload,key)
        self.assertEqual(result, self.request(url,self.rep,payload,key)[0])
        self.assertEqual([result['id']], [item['id'] for item in self.request(url,self.rep)[0]['items']])
        self.assertEqual([], self.request(self.direct + '/followups',self.owner_a)[0]['items'])
        endpoint = url + '/' + result['id']
        new_date = (today + timedelta(days=2)).isoformat()
        self.request(endpoint + '/reschedule',self.rep,{'date':new_date},uuid4())
        self.assertEqual(new_date, self.request(url,self.rep)[0]['items'][0]['due_date'])
        self.request(endpoint + '/complete',self.rep,{'outcome':'تم التواصل'},uuid4())
        self.request(endpoint + '/reschedule',self.rep,{'date':new_date},uuid4(),expected=409)
        self.assertEqual([], self.request(url,self.rep)[0]['items'])
        done, = self.request(url + '?status=completed',self.rep)[0]['items']
        self.assertEqual(('manual','تم التواصل'), (done['source'],done['outcome']))

    def test_missed_visits_show_only_in_followups_and_close_once(self):
        data = self.records(self.approval, self.owner_b, self.rep_id)
        past = (fieldwork.today() - timedelta(days=1)).isoformat()
        items = self.approval + '/weekly-plan-items'
        plan_item, _ = self.request(items,self.rep,
            {'customer':data['customer'],'date':fieldwork.today().isoformat()},uuid4())
        plan = self.approval + '/weekly-plans/' + plan_item['plan']
        self.request(plan + '/submit',self.rep,{},uuid4())
        self.request(plan + '/approve',self.accountant,{},uuid4())
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute('UPDATE plan_items SET visit_date=? WHERE id=?',(past,plan_item['id']))
        url = self.approval + '/followups'
        self.assertEqual([], self.request(url,self.rep)[0]['items'])
        policy = '/master' + self.approval + '/automatic-followups'
        self.request(policy,self.accountant,{'enabled':True},expected=403)
        self.request(policy,self.master,{'enabled':True})
        missed, = self.request(url,self.rep)[0]['items']
        self.assertEqual((plan_item['id'],'missed_visit',fieldwork.today().isoformat()),
                         (missed['id'],missed['source'],missed['due_date']))
        report = self.request(self.approval + '/reports',self.rep)[0]
        self.assertEqual([], report['operations'])
        endpoint = self.approval + '/missed-visit-followups/' + missed['id'] + '/complete'
        key = uuid4()
        output, _ = self.request(endpoint,self.rep,{'outcome':'تم التنسيق'},key)
        self.assertEqual(output, self.request(endpoint,self.rep,{'outcome':'تم التنسيق'},key)[0])
        self.request(endpoint,self.rep,{'outcome':'تم التنسيق'},uuid4(),expected=404)
        self.assertEqual([], self.request(url,self.rep)[0]['items'])
        history, = self.request(url + '?status=completed',self.accountant)[0]['items']
        self.assertEqual('تم التنسيق', history['outcome'])
        self.request(policy,self.master,{'enabled':False})
        self.assertEqual(1, len(self.request(url + '?status=completed',self.rep)[0]['items']))

    def test_actual_visit_for_same_customer_day_suppresses_missed_reminder(self):
        data = self.records(self.approval,self.owner_b,self.rep_id)
        customer = data['customer']
        today = fieldwork.today()
        item, _ = self.request(self.approval + '/weekly-plan-items',self.rep,
                               {'customer':customer,'date':today.isoformat()},uuid4())
        plan = self.approval + '/weekly-plans/' + item['plan']
        self.request(plan + '/submit',self.rep,{},uuid4())
        self.request(plan + '/approve',self.accountant,{},uuid4())
        visit, _ = self.request(self.approval + '/visits',self.rep,{'customer':customer},uuid4())
        past = (today - timedelta(days=1)).isoformat()
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute('UPDATE plan_items SET visit_date=? WHERE id=?',(past,item['id']))
            db.execute('UPDATE visits SET visit_date=? WHERE id=?',(past,visit['id']))
        self.request('/master' + self.approval + '/automatic-followups',self.master,{'enabled':True})
        self.assertEqual([], self.request(self.approval + '/followups',self.rep)[0]['items'])

    def test_receivables_reconcile_customer_balances_without_netting(self):
        company = self.approval
        create_customer = lambda name, rep=None: self.request(company + '/customers', self.owner_b,
                                                               {'name':name,'rep':rep})[0]['id']
        debtor = create_customer('عميل مستحق', self.rep_id)
        creditor = create_customer('عميل دائن')
        zero = create_customer('عميل جديد', self.rep_id)
        product = self.request(company + '/products', self.owner_b,
                               {'name':'صنف','price':9500,'stock':5})[0]['id']
        order = self.request(company + '/orders', self.rep,
                             {'customer':debtor,'product':product,'qty':1},uuid4())[0]['id']
        self.request(company + '/orders/' + order + '/approve',self.accountant,{},uuid4())
        customer_url = company + '/customers/' + debtor
        self.request(customer_url + '/receipts',self.rep,{'amount':500},uuid4())
        self.request(customer_url + '/receipts',self.accountant,{'amount':500},uuid4())
        self.request(company + '/customers/' + creditor + '/receipts',self.accountant,{'amount':3000},uuid4())
        day = fieldwork.today() + timedelta(days=2)
        followup = self.request(company + '/followups',self.rep,
            {'customer':debtor,'date':day.isoformat(),'reason':'collection','note':'مراجعة الدفعة'},uuid4())[0]['id']

        url = company + '/receivables'
        data, _ = self.request(url,self.accountant)
        self.assertEqual({'due':8500,'credit':3000,'due_count':1,'credit_count':1,'zero_count':1,'all_count':3},
                         data['summary'])
        item, = data['items']
        self.assertEqual((debtor,8500,500,day.isoformat()),
                         (item['id'],item['balance'],item['last_receipt_amount'],item['next_followup']))
        self.assertEqual(item['balance'], self.request(customer_url + '/statement',self.rep)[0]['balance'])
        self.request(company + '/followups/' + followup + '/complete',self.rep,{'outcome':'تم التواصل'},uuid4())
        self.assertIsNone(self.request(url,self.accountant)[0]['items'][0]['next_followup'])
        credit, = self.request(url + '?status=credit',self.accountant)[0]['items']
        self.assertEqual((creditor,-3000), (credit['id'],credit['balance']))
        no_balance, = self.request(url + '?status=zero',self.accountant)[0]['items']
        self.assertEqual(zero, no_balance['id'])

    def test_receivables_enforces_rep_and_company_scope_and_filters(self):
        company = self.approval
        debtor = self.request(company + '/customers',self.owner_b,
                              {'name':'شركة الدلتا','rep':self.rep_id})[0]['id']
        peer = self.member(company,self.owner_b,'receivables-peer','rep')
        other = self.request(company + '/customers',self.owner_b,
                             {'name':'شركة أخرى','rep':peer})[0]['id']
        for customer in (debtor,other):
            self.request(company + '/customers/' + customer + '/receipts',self.accountant,{'amount':1000},uuid4())
        url = company + '/receivables'
        view, _ = self.request(url + '?status=all',self.rep)
        self.assertEqual([debtor], [item['id'] for item in view['items']])
        self.assertEqual(1000, view['summary']['credit'])
        self.assertEqual([], view['reps'])
        self.request(url + '?status=all&rep=' + peer,self.rep,expected=403)
        self.request(self.direct + '/receivables?status=all',self.rep,expected=404)
        self.request(self.direct + '/receivables?rep=' + peer,self.owner_a,expected=404)
        by_rep, _ = self.request(url + '?status=credit&rep=' + peer,self.accountant)
        self.assertEqual([other], [item['id'] for item in by_rep['items']])
        by_name, _ = self.request(url + '?status=all&search=%D8%A7%D9%84%D8%AF%D9%84%D8%AA%D8%A7',self.accountant)
        self.assertEqual([debtor], [item['id'] for item in by_name['items']])
        self.assertEqual(1, by_name['summary']['all_count'])

    def test_receivables_directory_search_and_contact_filter_are_scoped(self):
        company=self.approval
        c=self.request(company+'/customers',self.owner_b,{'name':'عميل دليل','rep':self.rep_id})[0]['id']
        peer=self.member(company,self.owner_b,'directory-peer','rep')
        other=self.request(company+'/customers',self.owner_b,{'name':'عميل آخر','rep':peer})[0]['id']
        self.request(company+'/customers/'+c+'/profile',self.owner_b,{'phone':'01012345678','address':'طنطا','revision':0},uuid4())
        self.request(company+'/visits',self.rep,{'customer':c,'notes':'زيارة'},uuid4())
        url=company+'/receivables?status=all'
        row,=self.request(url+'&search='+quote('٠١٠١٢٣'),self.rep)[0]['items']
        self.assertEqual((c,'01012345678','طنطا',fieldwork.today().isoformat()),(row['id'],row['phone'],row['address'],row['last_visit']))
        self.assertEqual([c],[i['id'] for i in self.request(url+'&contact=complete',self.owner_b)[0]['items']])
        self.assertEqual([other],[i['id'] for i in self.request(url+'&contact=missing',self.owner_b)[0]['items']])
        self.assertEqual([],self.request(url+'&contact=missing',self.rep)[0]['items'])
        self.assertEqual([c],[i['id'] for i in self.request(url+'&search='+quote('طنطا'),self.rep)[0]['items']])
        self.request(url+'&contact=bad',self.owner_b,expected=400)

    def test_customer_profile_combines_account_orders_visits_and_followups(self):
        company = self.approval
        data = self.records(company,self.owner_b,self.rep_id)
        other = self.records(company,self.owner_b)
        customer = data['customer']
        prefix = company + '/customers/' + customer
        order = self.request(company + '/orders',self.rep,data,uuid4())[0]['id']
        self.request(company + '/orders/' + order + '/approve',self.accountant,{},uuid4())
        collection = self.request(prefix + '/receipts',self.accountant,{'amount':2500},uuid4())[0]['id']
        self.request(company + '/visits',self.rep,{'customer':customer,'notes':'تمت الزيارة'},uuid4())
        today = fieldwork.today().isoformat()
        for target in (customer,other['customer']):
            self.request(company + '/followups',self.owner_b,
                         {'customer':target,'date':today,'reason':'collection','note':'اتصال'},uuid4())
        profile, _ = self.request(prefix + '/profile',self.rep)
        self.assertEqual(self.request(prefix + '/statement',self.rep)[0],profile['account'])
        self.assertEqual(7000,profile['account']['balance'])
        self.assertEqual(collection,profile['latest_receipt']['ref'])
        self.assertEqual([order],[line['id'] for line in profile['orders']])
        self.assertEqual(['تمت الزيارة'],[visit['notes'] for visit in profile['visits']])
        self.assertEqual(1,profile['open_followup_count'])
        self.assertEqual([customer],[task['customer'] for task in profile['followups']])
        self.request(company + '/customers/' + other['customer'] + '/profile',self.rep,expected=404)
        self.request(self.direct + '/customers/' + customer + '/profile',self.owner_a,expected=404)

    def test_profile_contact_updates_are_scoped_versioned_and_retryable(self):
        data = self.records(self.approval,self.owner_b,self.rep_id)
        path = self.approval + '/customers/' + data['customer'] + '/profile'
        fields = {'phone':'+٢٠ ١٢٣-٤٥٦٧٨٩٠','address':' الإسكندرية ','revision':0}
        self.request(path,self.rep,fields,uuid4(),expected=403)
        self.request(path,self.owner_b,{**fields,'phone':'حروف'},uuid4(),expected=400)
        key = uuid4()
        saved, _ = self.request(path,self.accountant,fields,key)
        self.assertEqual({'revision':1},saved)
        self.assertEqual(saved,self.request(path,self.accountant,fields,key)[0])
        self.request(path,self.owner_b,{**fields,'address':'القاهرة'},uuid4(),expected=409)
        contact = self.request(path,self.rep)[0]['contact']
        self.assertEqual(('+201234567890','الإسكندرية',1),(contact['phone'],contact['address'],contact['revision']))
        self.request(path,self.owner_b,{'phone':'','address':'', 'revision':1},uuid4())
        self.assertEqual('',self.request(path,self.rep)[0]['contact']['phone'])
        self.assertEqual([], self.request(path,self.rep)[0]['account']['entries'])

    def test_quotation_preserves_price_and_converts_once_through_company_workflow(self):
        company = self.approval
        records = self.records(company,self.owner_b,self.rep_id)
        url = company + '/quotations'
        key = uuid4()
        quote, _ = self.request(url,self.rep,records,key)
        self.assertEqual(quote,self.request(url,self.rep,records,key)[0])
        self.assertEqual(9500,quote['total'])
        state = self.request(company,self.owner_b)[0]
        self.assertEqual(([],8), (state['orders'],state['products'][0]['stock']))
        account = company + '/customers/' + records['customer']
        self.assertEqual([],self.request(account + '/statement',self.rep)[0]['entries'])
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute('UPDATE products SET price=9900 WHERE id=?',(records['product'],))
        action = url + '/' + quote['id'] + '/convert'
        conversion_key = uuid4()
        converted, _ = self.request(action,self.rep,{},conversion_key)
        self.assertEqual(converted,self.request(action,self.rep,{},conversion_key)[0])
        self.request(action,self.rep,{},uuid4(),expected=409)
        orders = self.request(company,self.rep)[0]['orders']
        self.assertEqual([(9500,'waiting')],[(row['total'],row['status']) for row in orders])
        self.request(company + '/orders/' + converted['order_id'] + '/approve',self.accountant,{},uuid4())
        self.assertEqual(9500,self.request(account + '/statement',self.rep)[0]['balance'])
        profile = self.request(account + '/profile',self.rep)[0]
        self.assertEqual([('converted',converted['order_id'])], [(q['status'],q['order_id']) for q in profile['quotations']])

    def test_quote_scope_print_expiry_and_stock_failure(self):
        company = self.direct
        customer = self.request(company + '/customers',self.owner_a,{'name':'عميل <خاص>'})[0]['id']
        product = self.request(company + '/products',self.owner_a,{'name':'صنف','price':5000,'stock':1})[0]['id']
        url = company + '/quotations'
        records = {'customer':customer,'product':product,'qty':2}
        yesterday = (fieldwork.today()-timedelta(days=1)).isoformat()
        self.request(url,self.owner_a,{**records,'valid_until':yesterday},uuid4(),expected=400)
        quote, _ = self.request(url,self.owner_a,records,uuid4())
        action = url + '/' + quote['id']
        self.request(action + '/convert',self.owner_a,{},uuid4(),expected=409)
        state = self.request(company,self.owner_a)[0]
        self.assertEqual([],state['orders'])
        self.assertEqual('issued',state['quotations'][0]['status'])
        self.request(self.approval + '/quotations/' + quote['id'] + '/void',self.accountant,{},uuid4(),expected=404)

        def render(cookie):
            connection = HTTPConnection('127.0.0.1',self.server.server_port,timeout=10)
            try:
                connection.request('GET',action + '/print',headers={'Cookie':cookie})
                response = connection.getresponse()
                return response.status,response.read().decode()
            finally:
                connection.close()

        status, html = render(self.owner_a)
        self.assertEqual(200,status)
        self.assertIn('عرض سعر رقم 1',html)
        self.assertIn('عميل &lt;خاص&gt;',html)
        self.assertNotIn('عميل <خاص>',html)
        self.assertEqual(404,render(self.accountant)[0])
        self.assertEqual(401,render('')[0])
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute('UPDATE quotations SET valid_until=? WHERE id=?',(yesterday,quote['id']))
        self.assertEqual('expired',self.request(company,self.owner_a)[0]['quotations'][0]['status'])
        self.request(action + '/convert',self.owner_a,{},uuid4(),expected=409)
        self.request(action + '/void',self.owner_a,{},uuid4())
        self.assertEqual('void',self.request(company,self.owner_a)[0]['quotations'][0]['status'])

    def test_printed_documents_keep_historical_balances_and_show_current_statement(self):
        company = self.approval
        data = self.records(company,self.owner_b,self.rep_id)
        account = company + '/customers/' + data['customer']
        self.request(account + '/receipts',self.rep,{'amount':2000},uuid4())
        order = self.request(company + '/orders',self.rep,data,uuid4())[0]['id']
        invoice_path = company + '/orders/' + order
        self.assertEqual(404,self.print_page(invoice_path,self.rep)[0])
        self.request(invoice_path + '/approve',self.accountant,{},uuid4())
        status, initial = self.print_page(invoice_path,self.rep)
        self.assertEqual(200,status)
        self.assertIn('<dt>إجمالي الفاتورة</dt><dd>95.00 ج.م.</dd>',initial)
        self.assertIn('<dt>رصيد العميل قبل الفاتورة</dt><dd>20.00 ج.م. لصالح العميل</dd>',initial)
        self.assertIn('<dt>رصيد العميل بعد الفاتورة وقت الإصدار</dt><dd>75.00 ج.م. على العميل</dd>',initial)
        self.request(account + '/receipts',self.rep,{'amount':1000},uuid4())

        return_id = self.request(invoice_path + '/returns',self.rep,{'qty':1},uuid4())[0]['id']
        return_path = company + '/returns/' + return_id
        self.request(return_path + '/approve',self.accountant,{},uuid4())
        self.assertEqual(404,self.print_page(return_path,self.rep)[0])
        self.request(return_path + '/receive',self.accountant,{'sellable_qty':0},uuid4())
        status, printed_return = self.print_page(return_path,self.rep)
        self.assertEqual(200,status)
        self.assertIn('<dt>تالف</dt><dd>1</dd>',printed_return)
        self.assertIn('<dt>قيمة المرتجع</dt><dd>47.50 ج.م.</dd>',printed_return)
        self.assertIn('<dt>رصيد العميل بعد استلام المرتجع</dt><dd>17.50 ج.م. على العميل</dd>',printed_return)
        self.request(account + '/receipts',self.rep,{'amount':1750},uuid4())
        self.assertEqual(initial,self.print_page(invoice_path,self.rep)[1])
        self.assertEqual(printed_return,self.print_page(return_path,self.rep)[1])
        status, statement = self.print_page(account,self.rep)
        self.assertEqual(200,status)
        self.assertEqual(3,statement.count('<td>تحصيل</td>'))
        self.assertIn('<dt>إجمالي المدين</dt><dd>95.00 ج.م.</dd>',statement)
        self.assertIn('<dt>إجمالي الدائن</dt><dd>95.00 ج.م.</dd>',statement)
        self.assertIn('<dt>رصيد العميل الحالي</dt><dd>0.00 ج.م.</dd>',statement)

    def test_customer_statement_period_carries_balances_and_matches_print(self):
        company = self.approval
        records = self.records(company,self.owner_b,self.rep_id)
        account = company+'/customers/'+records['customer']
        self.member(company,self.owner_b,'other-statement-rep','rep')
        other = self.login('other-statement-rep')

        def receipt(amount):
            return self.request(account+'/receipts',self.rep,{'amount':amount},uuid4())[0]['id']

        opening = receipt(2000)
        order = self.request(company+'/orders',self.rep,records,uuid4())[0]['id']
        order_path = company+'/orders/'+order
        self.request(order_path+'/approve',self.accountant,{},uuid4())
        received = receipt(1000)
        returned = self.request(order_path+'/returns',self.rep,{'qty':1},uuid4())[0]['id']
        return_path = company+'/returns/'+returned
        self.request(return_path+'/approve',self.accountant,{},uuid4())
        self.request(return_path+'/receive',self.accountant,{'sellable_qty':1},uuid4())
        tomorrow = receipt(1200)
        with closing(core.connect(self.database)) as db, core.write(db):
            db.executemany('UPDATE journal SET posted_at=? WHERE ref=?',[
                ('2026-11-30 21:59:59',opening),('2026-12-01 12:00:00',order),
                ('2026-11-30 22:00:00',received),('2026-12-01 21:59:59',returned),
                ('2026-12-01 22:00:00',tomorrow)
            ])
        query = '?from=2026-12-01&to=2026-12-01'
        path = account+'/statement'
        filtered = self.request(path+query,self.rep)[0]
        self.assertEqual({'from':'2026-12-01','to':'2026-12-01','opening':-2000,'undated':0},filtered['period'])
        self.assertEqual([received,order,returned],[entry['ref'] for entry in filtered['entries']])
        self.assertEqual([-3000,6500,1750],[entry['balance'] for entry in filtered['entries']])
        self.assertEqual(1750,filtered['balance'])
        self.assertEqual(550,self.request(path,self.rep)[0]['balance'])
        empty = self.request(path+'?from=2026-12-03',self.accountant)[0]
        self.assertEqual(([],550,550),(empty['entries'],empty['period']['opening'],empty['balance']))
        status,html = self.print_page(account,self.rep,'print'+query)
        self.assertEqual(200,status)
        for fragment in ('<dt>من تاريخ</dt><dd>2026-12-01</dd>',
                         '<dt>رصيد أول الفترة</dt><dd>20.00 ج.م. لصالح العميل</dd>',
                         '<dt>رصيد آخر الفترة</dt><dd>17.50 ج.م. على العميل</dd>'):
            self.assertIn(fragment,html)
        self.assertNotIn(tomorrow,html)
        self.request(path+query,other,expected=404)
        self.request(path+query,self.owner_a,expected=404)
        self.assertEqual(404,self.print_page(account,other,'print'+query)[0])
        self.request(path+'?from=2026-12-03&to=2026-12-02',self.rep,expected=400)
        self.assertEqual(400,self.print_page(account,self.rep,'print?from=unknown')[0])

        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute('UPDATE journal SET posted_at=NULL WHERE ref=?',(order,))
            db.execute("UPDATE audit SET action='fixture.undated_invoice' WHERE action='invoice.posted' AND subject=?",(order,))
        incomplete = self.request(path+query,self.rep)[0]
        self.assertEqual((1,None,None),(incomplete['period']['undated'],incomplete['period']['opening'],incomplete['balance']))
        self.assertEqual([None,None],[entry['balance'] for entry in incomplete['entries']])

    def test_invoice_with_receipts_shows_account_activity_for_cairo_issue_day(self):
        company = self.approval
        records = self.records(company,self.owner_b,self.rep_id)
        account = company+'/customers/'+records['customer']
        other = self.records(company,self.owner_b,self.rep_id)
        other_account = company+'/customers/'+other['customer']

        def receipt(path, amount):
            return self.request(path+'/receipts',self.rep,{'amount':amount},uuid4())[0]['id']

        def invoice():
            order = self.request(company+'/orders',self.rep,records,uuid4())[0]['id']
            self.request(company+'/orders/'+order+'/approve',self.accountant,{},uuid4())
            return order

        previous = receipt(account,2000)
        early = receipt(account,1000)
        first = invoice()
        second = invoice()
        late = receipt(account,1500)
        unrelated = receipt(other_account,9000)
        first_path = company+'/orders/'+first
        case = self.request(first_path+'/returns',self.rep,{'qty':1},uuid4())[0]['id']
        self.request(company+'/returns/'+case+'/approve',self.accountant,{},uuid4())
        self.request(company+'/returns/'+case+'/receive',self.accountant,{'sellable_qty':1},uuid4())
        following = receipt(account,6000)
        with closing(core.connect(self.database)) as db, core.write(db):
            db.executemany('UPDATE journal SET posted_at=? WHERE ref=?',[
                ('2026-11-30 21:59:59',previous),('2026-11-30 22:00:00',early),
                ('2026-12-01 10:00:00',first),('2026-12-01 11:00:00',second),
                ('2026-12-01 12:00:00',late),('2026-12-01 13:00:00',unrelated),
                ('2026-12-01 21:59:59',case),('2026-12-01 22:00:00',following)
            ])

        for order in (first,second):
            path = company+'/orders/'+order
            code, document = self.print_page(path,self.rep,'print-with-receipts')
            self.assertEqual(200,code)
            self.assertIn('<dt>إجمالي الفاتورة</dt><dd>95.00 ج.م.</dd>',document)
            self.assertIn('<dt>تحصيلات العميل في يوم الفاتورة</dt><dd>25.00 ج.م.</dd>',document)
            self.assertIn('<dt>رصيد حساب العميل حتى آخر حركة في يوم الفاتورة</dt><dd>97.50 ج.م. على العميل</dd>',document)
        self.assertNotIn('تحصيلات العميل في يوم الفاتورة',self.print_page(first_path,self.rep)[1])
        self.assertEqual(404,self.print_page(first_path,self.owner_a,'print-with-receipts')[0])
        self.assertEqual(401,self.print_page(first_path,'','print-with-receipts')[0])
        statement = self.request(account+'/statement',self.rep)[0]
        self.assertEqual(3750,statement['balance'])
        self.assertEqual(4,sum(entry['kind']=='receipt' for entry in statement['entries']))

    def test_print_documents_do_not_bypass_customer_scope(self):
        hidden = self.records(self.approval,self.owner_b)
        order = self.request(self.approval + '/orders',self.owner_b,hidden,uuid4())[0]['id']
        invoice = self.approval + '/orders/' + order
        account = self.approval + '/customers/' + hidden['customer']
        self.request(invoice + '/approve',self.accountant,{},uuid4())
        for path in (invoice,account):
            self.assertEqual(404,self.print_page(path,self.rep)[0])
            self.assertEqual(404,self.print_page(path,self.owner_a)[0])
            self.assertEqual(401,self.print_page(path,'')[0])
            self.assertEqual(200,self.print_page(path,self.accountant)[0])

    def test_master_branding_is_scoped_and_applies_to_print_and_workspace(self):
        company = self.direct
        endpoint = '/master' + company + '/branding'
        original = self.request(endpoint,self.master)[0]
        self.assertEqual(('direct',0,None), (original['public_name'],original['revision'],original['logo_url']))

        def chunk(kind, value):
            return struct.pack('>I',len(value)) + kind + value + struct.pack('>I',zlib.crc32(kind+value))

        image = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,2,0,0,0))
                 + chunk(b'tEXt',b'Brand\0' + b'a'*18000) + chunk(b'IDAT',zlib.compress(b'\0\x18\x34\x56'))
                 + chunk(b'IEND',b''))
        settings = {'display_name':'شركة & الهوية','footer':'معلومات <التواصل>',
                    'accent':'blue','revision':0,'logo':base64.b64encode(image).decode()}
        self.request(endpoint,self.owner_a,expected=403)
        self.request(endpoint,self.owner_a,{**settings,'logo':None},expected=403)
        changed, _ = self.request(endpoint,self.master,settings)
        self.assertEqual((1,'image/png'),(changed['revision'],changed['logo_type']))
        self.request(endpoint,self.master,settings,expected=409)
        view = self.request(company,self.owner_a)[0]
        self.assertEqual('direct',view['company']['name'])
        self.assertEqual(changed,view['branding'])
        self.assertEqual('approval',self.request(self.approval,self.owner_b)[0]['branding']['public_name'])

        def logo_response(cookie, path):
            connection = HTTPConnection('127.0.0.1',self.server.server_port,timeout=10)
            try:
                connection.request('GET',path,headers={'Cookie':cookie})
                response = connection.getresponse()
                return response.status,response.getheader('Content-Type'),response.read()
            finally:
                connection.close()

        self.assertEqual((200,'image/png',image),logo_response(self.owner_a,changed['logo_url']))
        self.assertEqual(404,logo_response(self.accountant,changed['logo_url'])[0])
        self.assertEqual(401,logo_response('',changed['logo_url'])[0])
        data = self.records(company,self.owner_a)
        status, printout = self.print_page(company + '/customers/' + data['customer'],self.owner_a)
        self.assertEqual(200,status)
        self.assertIn('شركة &amp; الهوية',printout)
        self.assertIn('معلومات &lt;التواصل&gt;',printout)
        self.assertIn(changed['logo_url'],printout)
        self.assertIn('data-accent="blue"',printout)

        fields = {'display_name':'اسم معدل','footer':'','accent':'slate','revision':1}
        keep, _ = self.request(endpoint,self.master,fields)
        self.assertEqual(200,logo_response(self.owner_a,keep['logo_url'])[0])
        self.request(endpoint,self.master,{**fields,'revision':2,'logo':'PHN2Zz4='},expected=400)
        cleared, _ = self.request(endpoint,self.master,{**fields,'revision':2,'logo':None})
        self.assertIsNone(cleared['logo_url'])
        self.assertEqual(404,logo_response(self.owner_a,keep['logo_url'])[0])

    def test_appearance_remembers_both_themes_per_account(self):
        path = '/me/appearance'
        defaults = self.request('/me',self.rep)[0]['appearance']
        self.assertEqual(('light','classic','navy','normal',0),
                         tuple(defaults[key] for key in ('mode','light_theme','dark_theme','font_size','revision')))
        saved, _ = self.request(path,self.rep,{**defaults,'light_theme':'cloud','dark_theme':'graphite','font_size':'large'})
        dark, _ = self.request(path,self.rep,{**saved,'mode':'dark'})
        light, _ = self.request(path,self.rep,{**dark,'mode':'light'})
        self.assertEqual(('light','cloud','graphite','large',3),
                         tuple(light[key] for key in ('mode','light_theme','dark_theme','font_size','revision')))
        self.assertEqual(light,self.request('/me',self.login('rep'))[0]['appearance'])
        self.assertEqual(defaults,self.request('/me',self.accountant)[0]['appearance'])
        self.assertEqual(defaults,self.request('/me',self.owner_a)[0]['appearance'])
        self.assertEqual(defaults,self.request('/me',self.master)[0]['appearance'])

    def test_appearance_rejects_invalid_or_stale_updates(self):
        path = '/me/appearance'
        defaults = self.request('/me',self.owner_a)[0]['appearance']
        self.request(path,self.owner_a,{**defaults,'dark_theme':'classic'},expected=400)
        self.request(path,self.owner_a,{**defaults,'font_size':'giant'},expected=400)
        self.request(path,self.owner_a,{**defaults,'user':'other'},expected=400)
        self.request(path,'',{**defaults,'mode':'dark'},expected=401)
        request = {**defaults,'mode':'dark'}
        changed, _ = self.request(path,self.owner_a,request)
        self.assertEqual(changed,self.request(path,self.owner_a,request)[0])
        self.request(path,self.owner_a,{**defaults,'light_theme':'cloud'},expected=409)
        self.assertEqual(changed,self.request('/me',self.owner_a)[0]['appearance'])

    def test_today_shows_rep_progress_without_counting_other_users(self):
        company = self.approval
        personal = self.records(company,self.owner_b,self.rep_id)
        peer_id = self.member(company,self.owner_b,'today-peer','rep')
        peer = self.login('today-peer')
        other_client = self.records(company,self.owner_b,peer_id)
        day = fieldwork.today()
        visits = company + '/visits'
        plan_items = company + '/weekly-plan-items'
        payload = {'customer':personal['customer'],'date':day.isoformat()}
        plan = self.request(plan_items,self.rep,payload,uuid4())[0]
        plan_url = company + '/weekly-plans/' + plan['plan']
        self.request(plan_url + '/submit',self.rep,{},uuid4())
        self.request(plan_url + '/approve',self.accountant,{},uuid4())
        self.request(visits,peer,{'customer':other_client['customer']},uuid4())
        followup = {'customer':personal['customer'],'date':day.isoformat(),'reason':'collection','note':'مراجعة تحصيل'}
        self.request(company + '/followups',self.rep,followup,uuid4())
        self.request(company + '/followups',self.rep,{**followup,'date':(day+timedelta(days=1)).isoformat()},uuid4())
        self.request(company + '/followups',peer,{**followup,'customer':other_client['customer']},uuid4())
        self.request(company + '/customers/' + personal['customer'] + '/receipts',self.rep,{'amount':9500},uuid4())
        self.request(company + '/customers/' + personal['customer'] + '/receipts',self.accountant,{'amount':4500},uuid4())
        self.request(company + '/handovers',self.rep,{'amount':3000},uuid4())
        url = company + '/today'
        before, _ = self.request(url,self.rep)
        self.assertEqual((0,1,0,1,9500,9500,6500),
                         tuple(before[key] for key in ('visits','planned_count','completed_planned','followups_due',
                                                       'collected','custody','available_custody')))
        self.assertEqual(plan['id'], before['pending_planned'][0]['id'])
        self.assertEqual(personal['customer'], before['followup_preview'][0]['customer'])
        self.request(visits,self.rep,{'plan_item':plan['id']},uuid4())
        after, _ = self.request(url,self.rep)
        self.assertEqual((1,1,[]),(after['visits'],after['completed_planned'],after['pending_planned']))
        self.assertEqual(0,self.request(url,peer)[0]['collected'])
        self.request(url,self.accountant,expected=403)
        self.request(self.direct + '/today',self.rep,expected=404)

    def test_order_notifications_follow_current_stage_and_are_read_per_user(self):
        company = self.approval
        record = self.records(company,self.owner_b,self.rep_id)
        url = company + '/notifications'
        order = self.request(company+'/orders',self.rep,record,uuid4())[0]['id']
        office = self.request(url,self.accountant)[0]
        self.assertEqual((1,'order.created'),(office['unread'],office['items'][0]['kind']))
        waiting = office['items'][0]['id']
        self.assertEqual([],self.request(url,self.rep)[0]['items'])
        self.request(url+'/'+str(waiting)+'/read',self.rep,{},expected=404)
        for _ in range(2):
            self.request(url+'/'+str(waiting)+'/read',self.accountant,{})
        self.assertEqual(0,self.request(url+'?status=unread',self.accountant)[0]['count'])
        self.assertEqual(1,self.request(url,self.owner_b)[0]['unread'])
        self.request(company + '/orders/' + order + '/approve',self.accountant,{},uuid4())
        self.assertEqual([],self.request(url,self.owner_b)[0]['items'])
        personal = self.request(url,self.rep)[0]
        self.assertEqual((1,'invoice.posted'),(personal['unread'],personal['items'][0]['kind']))
        self.request(url+'/all/read',self.rep,{})
        self.assertEqual(0,self.request(url,self.rep)[0]['unread'])

    def test_today_prioritizes_due_shipments_for_the_assigned_rep(self):
        company = self.approval
        flow = '/master'+company+'/workflow'
        draft = self.request(flow+'/draft',self.master,{'expected_version':1,'approval':True,'fulfillment':True})[0]
        self.request(flow+'/publish',self.master,{'draft_id':draft['draft']['id']})
        customer = self.records(company,self.owner_b,self.rep_id,stock=40)
        peer_id = self.member(company,self.owner_b,'deliveries-peer','rep')
        peer = self.login('deliveries-peer')
        peer_customer = self.records(company,self.owner_b,peer_id)
        day = fieldwork.today()
        older = (day-timedelta(days=2)).isoformat()
        late = (day-timedelta(days=1)).isoformat()
        due = day.isoformat()
        future = (day+timedelta(days=1)).isoformat()
        url = company+'/today'

        def create_order(record, expected, shipped=True):
            order = self.request(company+'/orders',self.owner_b,
                                 {**record,'expected_delivery_on':expected},uuid4())[0]['id']
            if shipped:
                for step in ('approve','ready','ship'):
                    self.request(company+'/orders/'+order+'/'+step,self.owner_b,{},uuid4())
            return order

        self.assertEqual([],self.request(url,self.rep)[0]['deliveries_due'])
        due_id = create_order(customer,due)
        late_id = create_order(customer,late)
        oldest_id = create_order(customer,older)
        next_late_id = create_order(customer,late)
        create_order(customer,future)
        create_order(customer,None)
        pending_id = create_order(customer,late,shipped=False)
        peer_order_id = create_order(peer_customer,older)
        unassigned_customer = self.records(company,self.owner_b)
        unassigned_order = create_order(unassigned_customer,due)
        overview = company+'/delivery-overview'
        office = self.request(overview,self.accountant)[0]
        self.assertEqual(office,self.request(overview,self.owner_b)[0])
        self.assertEqual(due,office['date'])
        self.assertEqual({self.rep_id,peer_id},{rep['id'] for rep in office['reps']})
        self.assertEqual({
            oldest_id:('overdue',self.rep_id), late_id:('overdue',self.rep_id),
            next_late_id:('overdue',self.rep_id), due_id:('due',self.rep_id),
            peer_order_id:('overdue',peer_id), unassigned_order:('due',None),
        },{item['id']:(item['delivery_status'],item['rep']) for item in office['items']})
        self.request(overview,self.rep,expected=403)
        self.request(overview,self.owner_a,expected=404)
        self.assertEqual([],self.request(self.direct+'/delivery-overview',self.owner_a)[0]['items'])

        def listed(cookie):
            return self.request(url,cookie)[0]['deliveries_due']

        items = listed(self.rep)
        self.assertEqual([(oldest_id,older,1),(late_id,late,1),(next_late_id,late,1),(due_id,due,0)],
                         [(item['id'],item['expected_delivery_on'],item['overdue']) for item in items])
        self.assertEqual(('عميل','صنف',2),(items[0]['customer'],items[0]['product'],items[0]['qty']))
        self.assertEqual([peer_order_id],[item['id'] for item in listed(peer)])
        self.assertEqual([],self.request(url,self.rep)[0]['delivered_today'])
        self.request(url,self.accountant,expected=403)
        self.request(self.direct+'/today',self.rep,expected=404)

        self.request(company+'/orders/'+pending_id+'/cancel',self.owner_b,{},uuid4())
        delivery = company+'/orders/'+oldest_id+'/deliver'
        payment = {'receipt_amount':2500,'recipient':'عمرو','delivery_note':'تم الاستلام'}
        self.request(delivery,peer,payment,uuid4(),expected=404)
        key = uuid4()
        saved = self.request(delivery,self.rep,payment,key)[0]
        self.assertEqual(saved,self.request(delivery,self.rep,payment,key)[0])
        self.assertEqual(('invoiced','delivered',7000),
                         (saved['status'],saved['stage'],saved['receipt']['balance']))
        self.assertEqual({'recipient':'عمرو','note':'تم الاستلام'},saved['delivery'])
        after = self.request(url,self.rep)[0]
        self.assertEqual((2500,2500,2500),
                         (after['collected'],after['custody'],after['available_custody']))
        self.assertEqual([(oldest_id,'عميل')],
                         [(item['id'],item['customer']) for item in after['delivered_today']])
        self.assertEqual(0,self.request(url,peer)[0]['collected'])
        account = company+'/customers/'+customer['customer']+'/statement'
        entries = self.request(account,self.rep)[0]['entries']
        self.assertEqual(['invoice','receipt'],[entry['kind'] for entry in entries])
        self.request(company+'/orders/'+late_id+'/delivery-schedule',self.accountant,
                     {'expected_delivery_on':future,'revision':0},uuid4())
        self.assertEqual([next_late_id,due_id],[item['id'] for item in listed(self.rep)])
        without_payment = self.request(company+'/orders/'+due_id+'/deliver',self.rep,{},uuid4())[0]
        self.assertNotIn('receipt',without_payment)
        after = self.request(url,self.rep)[0]
        self.assertEqual(2500,after['collected'])
        self.assertEqual([next_late_id],[item['id'] for item in after['deliveries_due']])
        self.assertEqual([due_id,oldest_id],[item['id'] for item in after['delivered_today']])

        invoice = company+'/orders/'+due_id
        status, html = self.print_page(invoice,self.rep)
        self.assertEqual(200,status)
        self.assertIn(due_id,html)
        self.assertEqual(404,self.print_page(invoice,peer)[0])

        self.request(company+'/orders/'+next_late_id+'/deliver',self.owner_b,{},uuid4())
        self.request(company+'/orders/'+peer_order_id+'/deliver',peer,{},uuid4())
        self.assertEqual([due_id,oldest_id],
                         [item['id'] for item in self.request(url,self.rep)[0]['delivered_today']])
        self.assertEqual([peer_order_id],
                         [item['id'] for item in self.request(url,peer)[0]['delivered_today']])
        self.assertEqual({
            oldest_id:'delivered',due_id:'delivered',next_late_id:'delivered',
            peer_order_id:'delivered',unassigned_order:'due',
        },{item['id']:item['delivery_status'] for item in self.request(overview,self.accountant)[0]['items']})

        _,_,begin,end = reports.cairo_period({'from':due})
        previous = (datetime.fromisoformat(begin)-timedelta(seconds=1)).isoformat(' ')
        company_id = company.rsplit('/',1)[1]
        with closing(core.connect(self.database)) as db, core.write(db):
            updated = db.executemany("UPDATE audit SET created=? WHERE company=? AND action='order.delivered' AND subject=?",
                                     [(begin,company_id,oldest_id),(previous,company_id,due_id)])
            self.assertEqual(2,updated.rowcount)
        completed = self.request(url,self.rep)[0]['delivered_today']
        self.assertEqual([(oldest_id,begin)],[(item['id'],item['delivered_at']) for item in completed])
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute("UPDATE audit SET created=? WHERE company=? AND action='order.delivered' AND subject=?",
                       (end,company_id,oldest_id))
        self.assertEqual([],self.request(url,self.rep)[0]['delivered_today'])
        self.assertEqual({next_late_id,peer_order_id},
                         {item['id'] for item in self.request(overview,self.accountant)[0]['items']
                          if item['delivery_status'] == 'delivered'})

    def test_delivery_performance_counts_completed_orders_by_assigned_rep_and_cairo_day(self):
        company = self.approval
        flow = '/master'+company+'/workflow'
        draft = self.request(flow+'/draft',self.master,{'expected_version':1,'approval':True,'fulfillment':True})[0]
        self.request(flow+'/publish',self.master,{'draft_id':draft['draft']['id']})
        first_rep = self.records(company,self.owner_b,self.rep_id,stock=20)
        peer = self.member(company,self.owner_b,'performance-peer','rep')
        second_rep = self.records(company,self.owner_b,peer)
        unassigned = self.records(company,self.owner_b)

        def order(record, expected, delivered_at=None):
            created = self.request(company+'/orders',self.owner_b,{**record,'expected_delivery_on':expected},uuid4())[0]['id']
            path = company+'/orders/'+created
            for step in ('approve','ready','ship'):
                self.request(path+'/'+step,self.owner_b,{},uuid4())
            if delivered_at is not None:
                self.request(path+'/deliver',self.owner_b,{},uuid4())
                with closing(core.connect(self.database)) as db, core.write(db):
                    updated = db.execute(
                        "UPDATE audit SET created=? WHERE company=? AND subject=? AND action='order.delivered'",
                        (delivered_at,company.rsplit('/',1)[1],created))
                    self.assertEqual(1,updated.rowcount)
            return created

        on_day = order(first_rep,'2026-11-15','2026-11-15 21:59:59')
        late = order(first_rep,'2026-11-15','2026-11-15 22:00:00')
        early = order(first_rep,'2026-11-18','2026-11-15 22:01:00')
        unscheduled = order(first_rep,None,'2026-11-16 07:00:00')
        order(first_rep,'2026-11-15')  # Still shipped.
        order(second_rep,'2026-11-16','2026-11-16 21:59:59')
        order(second_rep,'2026-11-16','2026-11-16 22:00:00')
        without_rep = order(unassigned,None,'2026-11-16 07:00:00')
        endpoint = company+'/delivery-performance'
        period = '?from=2026-11-15&to=2026-11-16'
        report = self.request(endpoint+period,self.accountant)[0]
        self.assertEqual(('2026-11-15','2026-11-16'),(report['from'],report['to']))
        self.assertEqual(report,self.request(endpoint+period,self.owner_b)[0])
        self.assertEqual({
            self.rep_id:(2,1,1),peer:(1,0,0),None:(0,0,1),
        },{item['rep']:(item['on_time'],item['late'],item['unscheduled']) for item in report['items']})
        self.assertEqual([],self.request(endpoint+'?from=2026-11-14',self.owner_b)[0]['items'])
        final_day = self.request(endpoint+'?from=2026-11-17',self.owner_b)[0]['items']
        self.assertEqual([(peer,0,1)],[(item['rep'],item['on_time'],item['late']) for item in final_day])
        self.request(endpoint+period,self.rep,expected=403)
        self.request(endpoint+period,self.owner_a,expected=404)
        self.assertEqual([],self.request(self.direct+'/delivery-performance'+period,self.owner_a)[0]['items'])
        self.request(endpoint+'?from=2026-11-16&to=2026-11-15',self.owner_b,expected=400)
        self.request(endpoint+'?from=2026-02-30',self.owner_b,expected=400)
        detail = endpoint+'/orders'+period
        own_detail = detail+'&rep='+self.rep_id+'&kind='
        on_time = own_detail+'on_time'
        with patch('madar.reports.PAGE_SIZE',1):
            first = self.request(on_time,self.owner_b)[0]
            second = self.request(on_time+'&page=2',self.accountant)[0]
            self.assertEqual((2,1,1),(first['count'],first['page'],first['page_size']))
            self.assertEqual([early,on_day],[first['items'][0]['id'],second['items'][0]['id']])
        delayed = self.request(own_detail+'late',self.accountant)[0]
        self.assertEqual([{'id':late,'customer':'عميل','expected_delivery_on':'2026-11-15',
                           'delivered_at':'2026-11-15 22:00:00'}],delayed['items'])
        self.assertEqual([unscheduled],[item['id'] for item in self.request(own_detail+'unscheduled',self.owner_b)[0]['items']])
        self.assertEqual([without_rep],[item['id'] for item in self.request(
            detail+'&rep=unassigned&kind=unscheduled',self.owner_b)[0]['items']])
        self.assertEqual(0,self.request(detail+'&rep='+peer+'&kind=late',self.owner_b)[0]['count'])
        self.request(on_time,self.rep,expected=403)
        self.request(on_time,self.owner_a,expected=404)
        self.request(on_time+'&page=0',self.owner_b,expected=400)
        self.request(detail+'&rep=invalid&kind=late',self.owner_b,expected=400)
        self.request(own_detail+'other',self.owner_b,expected=400)

    def test_notifications_for_workflows_are_scoped_to_members_and_company(self):
        company = self.approval
        record = self.records(company,self.owner_b,self.rep_id)
        peer_id = self.member(company,self.owner_b,'inbox-peer','rep')
        peer = self.login('inbox-peer')
        self.records(company,self.owner_b,peer_id)
        account = company + '/customers/' + record['customer']
        self.request(account + '/receipts',self.rep,{'amount':10000},uuid4())
        key = uuid4()
        handover = self.request(company + '/handovers',self.rep,{'amount':3000},key)[0]
        self.assertEqual(handover,self.request(company + '/handovers',self.rep,{'amount':3000},key)[0])
        planned = {'customer':record['customer'],'date':fieldwork.today().isoformat()}
        item = self.request(company+'/weekly-plan-items',self.rep,planned,uuid4())[0]
        plan = company + '/weekly-plans/' + item['plan']
        self.request(plan + '/submit',self.rep,{},uuid4())
        self.request(plan + '/revise',self.accountant,{'note':'راجع'},uuid4())
        self.request(plan + '/submit',self.rep,{},uuid4())
        url = company + '/notifications'
        pending = self.request(url,self.accountant)[0]
        self.assertCountEqual(['handover.requested','plan.submit'],[item['kind'] for item in pending['items']])
        self.request(company+'/handovers/'+handover['id']+'/approve',self.accountant,{},uuid4())
        personal = self.request(url,self.rep)[0]
        self.assertCountEqual(['handover.approved','plan.revise'],[item['kind'] for item in personal['items']])
        self.assertEqual([],self.request(url,peer)[0]['items'])
        self.assertEqual([],self.request(self.direct + '/notifications',self.owner_a)[0]['items'])
        reference = str(personal['items'][0]['id'])
        self.request(url+'/'+reference+'/read',peer,{},expected=404)
        self.request(self.direct+'/notifications/'+reference+'/read',self.owner_a,{},expected=404)

    def test_catalog_archiving_preserves_existing_orders_and_quoted_prices(self):
        company = self.approval
        record = self.records(company,self.owner_b,self.rep_id)
        item = company+'/products/'+record['product']+'/settings'
        product = self.request(company,self.owner_b)[0]['products'][0]
        self.assertEqual((1,0), (product['active'],product['revision']))
        quote = self.request(company+'/quotations',self.rep,record,uuid4())[0]
        waiting = self.request(company+'/orders',self.rep,record,uuid4())[0]['id']
        url = company+'/orders/'+waiting
        archive = {'price':7000,'category':None,'revision':0,'active':False}
        key = uuid4()
        saved = self.request(item,self.owner_b,archive,key)[0]
        self.assertEqual(saved,self.request(item,self.owner_b,archive,key)[0])
        self.request(item,self.accountant,archive,uuid4(),expected=403)
        self.request(item,self.owner_b,archive,uuid4(),expected=409)
        for route in ('/orders','/quotations'):
            with self.subTest(route=route):
                response = self.request(company+route,self.rep,record,uuid4(),expected=409)[0]
                self.assertEqual('product_archived',response['error'])
        convert = company+'/quotations/'+quote['id']+'/convert'
        self.request(convert,self.rep,{},uuid4(),expected=409)
        self.request(url+'/approve',self.accountant,{},uuid4())
        printed = self.print_page(url,self.rep)
        self.assertEqual(200,printed[0])
        self.assertIn('<dt>إجمالي الفاتورة</dt><dd>95.00 ج.م.</dd>',printed[1])
        return_id = self.request(url+'/returns',self.rep,{'qty':1},uuid4())[0]['id']
        return_url = company+'/returns/'+return_id
        self.request(return_url+'/approve',self.accountant,{},uuid4())
        self.request(return_url+'/receive',self.accountant,{},uuid4())
        self.assertEqual(7,self.request(company,self.owner_b)[0]['products'][0]['stock'])
        self.request(item,self.owner_b,{**archive,'revision':1,'active':True},uuid4())
        linked = self.request(convert,self.rep,{},uuid4())[0]['order_id']
        new = self.request(company+'/orders',self.rep,record,uuid4())[0]['id']
        orders = {row['id']:row for row in self.request(company,self.rep)[0]['orders']}
        self.assertEqual((9500,14000),(orders[linked]['total'],orders[new]['total']))

    def test_product_category_creation_and_assignment_are_company_scoped(self):
        company = self.direct
        payload = {'name':'مستلزمات'}
        path = company+'/product-categories'
        category = self.request(path,self.owner_a,payload,uuid4())[0]['id']
        self.request(path,self.owner_a,payload,uuid4(),expected=409)
        self.request(self.approval+'/product-categories',self.rep,payload,uuid4(),expected=403)
        data = {'name':'صنف مصنف','price':1250,'stock':12,'category':category}
        self.request(self.approval+'/products',self.owner_b,data,expected=404)
        product = self.request(company+'/products',self.owner_a,data)[0]['id']
        view = self.request(company,self.owner_a)[0]
        self.assertEqual([{'id':category,'name':'مستلزمات'}],view['product_categories'])
        row, = view['products']
        self.assertEqual((product,category,1,12),(row['id'],row['category'],row['revision'],row['available']))
        self.assertEqual([],self.request(self.approval,self.owner_b)[0]['product_categories'])

    def test_web_push_scopes_events_deduplicates_and_revokes_on_logout(self):
        company = self.approval
        self.server.secure_cookies = True
        key = web_push.b64(b'\x04'+b'x'*64)
        device = {'endpoint':'https://fcm.googleapis.com/fcm/send/test-field',
                  'keys':{'p256dh':key,'auth':web_push.b64(b'x'*16)}}
        product = self.records(company,self.owner_b,self.rep_id)
        peer_id = self.member(company,self.owner_b,'push-peer','rep')
        peer = self.login('push-peer')
        other = self.records(company,self.owner_b,peer_id)
        with patch.dict(os.environ,{'MADAR_WEB_PUSH_PUBLIC_KEY':key}):
            self.assertEqual({'key':key,'enabled':False},self.request(company+'/push',self.rep)[0])
            bad = {**device,'endpoint':'https://fcm.googleapis.com.example.test/fcm/send/test'}
            self.request(company+'/push',self.rep,bad,expected=400)
            self.request(company+'/push',self.rep,device)
            self.request(company+'/push',peer,{**device,'endpoint':'https://fcm.googleapis.com/fcm/send/test-peer'})
            self.assertTrue(self.request(company+'/push',self.rep)[0]['enabled'])
            for item, actor in ((product,self.rep),(other,peer)):
                order = self.request(company+'/orders',actor,item,uuid4())[0]['id']
                self.request(company+'/orders/'+order+'/approve',self.accountant,{},uuid4())
            recipients = []
            def send(subscriber,event):
                recipients.append((subscriber['user_id'],event))
                return 201
            with closing(core.connect(self.database)) as db:
                self.assertEqual(2,web_push.deliver(db,send))
                self.assertEqual(0,web_push.deliver(db,send))
            mine = self.request(company+'/notifications',self.rep)[0]['items'][0]['id']
            theirs = self.request(company+'/notifications',peer)[0]['items'][0]['id']
            self.assertCountEqual([(self.rep_id,mine),(peer_id,theirs)],recipients)
            self.request('/logout',self.rep,{'push_endpoint':device['endpoint']})
            with closing(core.connect(self.database)) as db:
                self.assertEqual([peer_id],[row['user_id'] for row in db.execute('SELECT user_id FROM web_push_subscriptions')])
                self.assertEqual(1,db.execute('SELECT COUNT(*) FROM web_push_deliveries').fetchone()[0])

    def test_web_push_diagnostic_waits_for_browser_confirmation(self):
        path = self.approval+'/push'
        self.server.secure_cookies = True
        key = web_push.b64(b'\x04'+b'x'*64)
        endpoint = 'https://fcm.googleapis.com/fcm/send/diagnostics'
        device = {'endpoint':endpoint,'keys':{'p256dh':key,'auth':web_push.b64(b'x'*16)}}
        requested = {'endpoint':endpoint}
        with patch.dict(os.environ,{'MADAR_WEB_PUSH_PUBLIC_KEY':key}):
            self.request(path,self.rep,device)
            result = self.request(path+'/test',self.rep,requested,expected=503)[0]
            self.assertEqual('push_worker_unavailable',result['error'])
            with closing(core.connect(self.database)) as db:
                web_push.record_heartbeat(db,core.digest(key))
            self.request(path+'/test',self.accountant,requested,expected=409)
            test = self.request(path+'/test',self.rep,requested)[0]
            self.request(path+'/test',self.rep,requested,expected=429)
        self.assertEqual('queued',test['status'])
        self.assertEqual(15,test['delay'])
        status_url = path+'/test/'+test['id']
        ack_url = '/push-tests/'+test['id']+'/ack'
        self.request(status_url,self.accountant,expected=404)
        self.request(status_url,self.login('rep'),expected=404)
        calls = []

        def send(subscriber,event,*,test,ttl):
            self.assertEqual(endpoint,subscriber['endpoint'])
            self.assertEqual(event,test['id'])
            self.assertGreater(ttl,0)
            calls.append(test)
            return 503 if len(calls) == 1 else 201

        with closing(core.connect(self.database)) as db:
            created = db.execute('SELECT created FROM web_push_tests').fetchone()[0]
            push_tests.deliver(db,send,clock=lambda:created+14)
            self.assertEqual([],calls)
            push_tests.deliver(db,send,clock=lambda:created+15)
            push_tests.deliver(db,send,clock=lambda:created+44)
            self.assertEqual(1,len(calls))
            self.assertEqual('queued',self.request(status_url,self.rep)[0]['status'])
            push_tests.deliver(db,send,clock=lambda:created+45)
            push_tests.deliver(db,send,clock=lambda:created+46)
            self.assertEqual(2,len(calls))
        self.assertEqual('accepted',self.request(status_url,self.rep)[0]['status'])
        self.request(ack_url,data={'token':'a'*43},expected=404)
        confirmation = {'token':calls[1]['token']}
        self.request(ack_url,data=confirmation,headers={'Origin':'https://another.example.test'},expected=403)
        self.request(ack_url,data=confirmation)
        self.request(ack_url,data=confirmation)
        self.assertEqual('shown',self.request(status_url,self.rep)[0]['status'])
        self.assertEqual([],self.request(self.approval+'/notifications',self.rep)[0]['items'])
        self.request('/logout',self.rep,{})
        self.request(ack_url,data=confirmation,expected=404)

    def test_web_push_retries_temporary_failures_and_prunes_expired_subscription(self):
        company = self.approval
        self.server.secure_cookies = True
        key = web_push.b64(b'\x04'+b'x'*64)
        device = {'endpoint':'https://fcm.googleapis.com/fcm/send/test-retry',
                  'keys':{'p256dh':key,'auth':web_push.b64(b'x'*16)}}
        record = self.records(company,self.owner_b,self.rep_id)
        old = self.request(company+'/orders',self.rep,record,uuid4())[0]['id']
        self.request(company+'/orders/'+old+'/approve',self.accountant,{},uuid4())
        with patch.dict(os.environ,{'MADAR_WEB_PUSH_PUBLIC_KEY':key}):
            self.request(company+'/push',self.rep,device)
        order = self.request(company+'/orders',self.rep,record,uuid4())[0]['id']
        self.request(company+'/orders/'+order+'/approve',self.accountant,{},uuid4())
        at = time()
        results = iter([503,410])
        called = []
        def send(_,event):
            called.append(event)
            return next(results)
        with closing(core.connect(self.database)) as db:
            self.assertEqual(0,web_push.deliver(db,send,clock=lambda:at))
            self.assertEqual(0,web_push.deliver(db,send,clock=lambda:at+30))
            self.assertEqual(1,len(called))
            self.assertEqual(0,web_push.deliver(db,send,clock=lambda:at+61))
            self.assertEqual([called[0],called[0]], called)
            self.assertEqual(0,db.execute('SELECT COUNT(*) FROM web_push_subscriptions').fetchone()[0])

    def test_storage_rolls_back_finance_and_stock_when_command_record_fails(self):
        company = self.approval
        record = self.records(company,self.owner_b,self.rep_id,stock=40)
        product = record['product']
        account = company+'/customers/'+record['customer']
        direct = self.records(self.direct,self.owner_a)
        order = self.request(company+'/orders',self.rep,record,uuid4())[0]['id']
        path = company+'/orders/'+order
        self.request(path+'/approve',self.accountant,{},uuid4())
        returned = self.request(path+'/returns',self.rep,{'qty':1},uuid4())[0]['id']
        sale_return = company+'/returns/'+returned
        self.request(sale_return+'/approve',self.accountant,{},uuid4())
        self.request(account+'/receipts',self.rep,{'amount':5000},uuid4())
        self.request(account+'/receipts',self.accountant,{'amount':6000},uuid4())
        handover = self.request(company+'/handovers',self.rep,{'amount':1000},uuid4())[0]['id']
        expense = self.request(company+'/expense-categories',self.owner_b,{'name':'إدارة'},uuid4())[0]['id']
        vendor = self.request(company+'/suppliers',self.owner_b,{'name':'مورد'},uuid4())[0]['id']
        transfer = self.request(company+'/stock-transfers',self.accountant,
                                {'product':product,'rep':self.rep_id,'direction':'issue','qty':2},uuid4())[0]['id']
        flow = '/master'+company+'/workflow'
        draft = self.request(flow+'/draft',self.master,{'expected_version':1,'approval':True,'fulfillment':True})[0]
        self.request(flow+'/publish',self.master,{'draft_id':draft['draft']['id']})
        pending = self.request(company+'/orders',self.rep,record,uuid4())[0]['id']
        shipped = self.request(company+'/orders',self.rep,record,uuid4())[0]['id']
        shipped_path = company+'/orders/'+shipped
        for action, actor in [('approve',self.accountant),('ready',self.owner_b),('ship',self.owner_b)]:
            self.request(shipped_path+'/'+action,actor,{},uuid4())

        commands = [
            ('invoice',self.direct+'/orders',self.owner_a,direct),
            ('receipt',account+'/receipts',self.rep,{'amount':250}),
            ('return receipt',sale_return+'/receive',self.accountant,{}),
            ('handover',company+'/handovers/'+handover+'/approve',self.accountant,{}),
            ('cash expense',company+'/expenses',self.accountant,{'category':expense,'amount':150,'note':'تشغيل'}),
            ('purchase receipt',company+'/supplier-receipts',self.accountant,
             {'product':product,'supplier':vendor,'qty':3,'unit_cost':100}),
            ('stock transfer',company+'/stock-transfers/'+transfer+'/approve',self.accountant,{}),
            ('stock reservation',company+'/orders/'+pending+'/approve',self.accountant,{}),
            ('delivery and receipt',shipped_path+'/deliver',self.rep,{'receipt_amount':500,'recipient':'مستلم'}),
        ]
        keys = [uuid4() for _ in commands]

        def snapshot():
            with closing(core.connect(self.database)) as db:
                return list(db.iterdump())

        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute("""CREATE TRIGGER fail_final_command BEFORE INSERT ON commands BEGIN
                          SELECT RAISE(ABORT, 'test failure after domain writes'); END""")
        before = snapshot()
        for (label, route, actor, data), key in zip(commands,keys):
            with self.subTest(operation=label), self.assertLogs(level='ERROR') as logged:
                result = self.request(route,actor,data,key,expected=500)[0]
                self.assertEqual({'error':'internal_error'},result)
                self.assertEqual(before,snapshot())
            self.assertIn('Database request failed (constraint)',logged.output[0])

        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute('DROP TRIGGER fail_final_command')
        for (label, route, actor, data), key in zip(commands,keys):
            with self.subTest(retry=label):
                saved = self.request(route,actor,data,key)[0]
                after = snapshot()
                self.assertEqual(saved,self.request(route,actor,data,key)[0])
                self.assertEqual(after,snapshot())
        with closing(core.connect(self.database)) as db:
            self.assertEqual([], db.execute('PRAGMA foreign_key_check').fetchall())

    def test_stock_race_rolls_back_failed_order(self):
        data = self.records(self.direct, self.owner_a, stock=2)

        def submit(_):
            return self.request(self.direct + '/orders', self.owner_a, data, uuid4(), expected=(200,409))[0]

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, range(2)))
        self.assertCountEqual(['stock_short', 'invoiced'], [row.get('error', row.get('status')) for row in results])
        result, _ = self.request(self.direct, self.owner_a)
        self.assertEqual(1, len(result['orders']))
        self.assertEqual(0, result['products'][0]['stock'])

    def test_custody_count_is_scoped_and_adjusts_only_the_counted_location(self):
        company = self.approval
        product = self.records(company, self.owner_b, self.rep_id, stock=30)['product']
        transfers = company + '/stock-transfers'
        item = company + '/products/' + product
        counts = company + '/stock-custody/' + self.rep_id + '/products/' + product + '/counts'
        pending = company + '/stock-custody-counts'
        self.request(company + '/stock-transfer-settings', self.owner_b, {'approval':False}, uuid4())
        dispatched = self.request(transfers, self.accountant,
                                  {'rep':self.rep_id,'product':product,'qty':12,'direction':'issue'}, uuid4())[0]
        self.request(transfers+'/'+dispatched['id']+'/receive',self.rep,{'qty':12},uuid4())
        snapshot = self.request(counts,self.rep)[0]['position']
        self.assertEqual(12, snapshot['expected'])
        fields = {'counted':11,'expected':12,'movement_revision':snapshot['movement_revision'],'note':'تم العد'}
        key = uuid4()
        result = self.request(counts,self.rep,fields,key)[0]
        self.assertEqual(result,self.request(counts,self.rep,fields,key)[0])
        self.assertEqual(-1,result['difference'])
        self.assertEqual(1,self.request(counts,self.rep)[0]['count'])
        other = self.member(company,self.owner_b,'other-rep','rep')
        other_cookie = self.login('other-rep')
        self.request(counts,other_cookie,expected=404)
        self.request(counts,other_cookie,fields,uuid4(),expected=404)
        self.request(counts,self.owner_a,expected=404)
        self.request(pending,self.rep,expected=403)
        work = self.request(pending,self.accountant)[0]
        self.assertEqual([(self.rep_id,product,-1)],[(r['stock_rep'],r['product'],r['difference']) for r in work['items']])
        self.assertEqual([],self.request(item+'/inventory-counts',self.accountant)[0]['items'])
        approval = counts+'/'+result['id']+'/adjust'
        reason = {'reason':'تمت مراجعة النقص'}
        self.request(approval,self.rep,reason,uuid4(),expected=403)
        self.request(approval,self.accountant,reason,uuid4(),expected=403)
        self.request(item+'/inventory-counts/'+result['id']+'/adjust',self.owner_b,reason,uuid4(),expected=404)
        self.request(approval,self.owner_b,{'reason':''},uuid4(),expected=400)
        key = uuid4()
        adjusted = self.request(approval,self.owner_b,reason,key)[0]
        self.assertEqual(adjusted,self.request(approval,self.owner_b,reason,key)[0])
        self.request(approval,self.owner_b,reason,uuid4(),expected=409)
        self.assertEqual([],self.request(pending,self.accountant)[0]['items'])
        self.assertEqual('adjust',self.request(counts,self.rep)[0]['items'][0]['decision'])
        ledger = item + '/inventory-ledger'
        custody = self.request(ledger+'?location='+self.rep_id,self.rep)[0]
        self.assertEqual((11,0),(custody['closing'],custody['stock_difference']))
        self.assertEqual(('adjustment',-1,11,reason['reason']),
                         tuple(custody['entries'][-1][field] for field in ('kind','delta','balance','note')))
        self.assertEqual(18,self.request(ledger+'?location=main',self.accountant)[0]['closing'])
        self.assertEqual(29,self.request(ledger,self.accountant)[0]['closing'])

    def test_custody_count_blocks_intervening_movements_and_protects_reserved_units(self):
        company = self.approval
        fixture = self.records(company,self.owner_b,self.rep_id,stock=30)
        product = fixture['product']
        counts = company + '/stock-custody/' + self.rep_id + '/products/' + product + '/counts'
        transfers = company + '/stock-transfers'
        self.request(company+'/stock-transfer-settings',self.owner_b,{'approval':False},uuid4())
        transfer = {'product':product,'rep':self.rep_id,'direction':'issue','qty':12}
        dispatched = self.request(transfers,self.accountant,transfer,uuid4())[0]
        self.request(transfers+'/'+dispatched['id']+'/receive',self.rep,{'qty':12},uuid4())

        def capture():
            position = self.request(counts,self.rep)[0]['position']
            return {key:position[key] for key in ('expected','movement_revision')}

        def adjust(count_id, error):
            approval = counts+'/'+count_id+'/adjust'
            result = self.request(approval,self.owner_b,{'reason':'مراجعة العد'},uuid4(),expected=409)[0]
            self.assertEqual(error,result['error'])

        first = {**capture(),'counted':11,'note':''}
        count = self.request(counts,self.rep,first,uuid4())[0]['id']
        dispatched = self.request(transfers,self.accountant,{**transfer,'qty':1},uuid4())[0]
        self.request(transfers+'/'+dispatched['id']+'/receive',self.rep,{'qty':1},uuid4())
        self.request(transfers,self.accountant,{**transfer,'direction':'return','qty':1},uuid4())
        self.assertEqual(12,capture()['expected'])
        self.assertEqual('inventory_count_changed',self.request(counts,self.rep,first,uuid4(),expected=409)[0]['error'])
        adjust(count,'inventory_count_stale')
        self.assertEqual('inventory_count_stale',self.request(counts,self.accountant)[0]['items'][0]['adjustment_block'])

        workflow = '/master'+company+'/workflow'
        draft = self.request(workflow+'/draft',self.master,{'expected_version':1,'approval':True,'fulfillment':True})[0]
        self.request(workflow+'/publish',self.master,{'draft_id':draft['draft']['id']})
        counted = self.request(counts,self.rep,{**capture(),'counted':11,'note':'إعادة العد'},uuid4())[0]
        order = self.request(company+'/orders',self.rep,{**fixture,'qty':12,'stock_source':self.rep_id},uuid4())[0]['id']
        sale = company+'/orders/'+order
        self.request(sale+'/approve',self.accountant,{},uuid4())
        adjust(counted['id'],'inventory_count_reserved')
        self.request(sale+'/cancel',self.owner_b,{},uuid4())
        self.request(counts+'/'+counted['id']+'/close',self.owner_b,{'reason':'تم تأكيد العد'},uuid4())
        updated = self.request(counts,self.rep,{**capture(),'counted':13,'note':'زيادة'},uuid4())[0]
        self.request(counts+'/'+updated['id']+'/adjust',self.owner_b,{'reason':'مراجعة الزيادة'},uuid4())
        self.assertEqual(13,capture()['expected'])

    def test_stock_reconciliation_detects_drift_and_is_read_only(self):
        company = self.approval
        route = company+'/stock-reconciliation'
        records = self.records(company,self.owner_b,self.rep_id,stock=30)
        product = records['product']
        transfers = company+'/stock-transfers'
        transfer = self.request(transfers,self.accountant,{'product':product,'rep':self.rep_id,
                                'direction':'issue','qty':20},uuid4())[0]['id']
        self.request(transfers+'/'+transfer+'/approve',self.accountant,{},uuid4())
        self.request(transfers+'/'+transfer+'/receive',self.rep,{'qty':14},uuid4())
        order = self.request(company+'/orders',self.rep,{**records,'stock_source':self.rep_id},uuid4())[0]['id']
        self.request(company+'/orders/'+order+'/approve',self.accountant,{},uuid4())
        baseline = self.request(route,self.accountant)[0]
        self.assertEqual((1,0,0),(baseline['checked_products'],baseline['difference_count'],baseline['unknown_openings']))
        self.assertEqual(baseline,self.request(route,self.owner_b)[0])
        self.request(route,self.rep,expected=403)
        self.request(route,self.owner_a,expected=404)
        self.request(route,self.master,expected=404)
        self.request(route+'?page=0',self.owner_b,expected=400)
        self.request(route+'?page=1&page=2',self.owner_b,expected=400)
        cid = company.rsplit('/',1)[-1]
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute('UPDATE products SET stock=stock+3,reserved=1 WHERE company=? AND id=?',(cid,product))
            db.execute('UPDATE stock_custody SET stock=stock+1 WHERE company=? AND product=?',(cid,product))
            db.execute('DELETE FROM moves WHERE company=? AND order_id=?',(cid,order))
        found = self.request(route,self.accountant)[0]
        self.assertEqual({'total_stock':1,'location_stock':2,'reservation':1,'sale_movement':1},found['counts'])
        self.assertEqual(5,found['difference_count'])
        self.assertEqual(0,self.request(self.direct+'/stock-reconciliation',self.owner_a)[0]['count'])
        self.assertEqual(found,self.request(route,self.accountant)[0])
        with closing(core.connect(self.database)) as db:
            self.assertEqual((31,1),tuple(db.execute('SELECT stock,reserved FROM products WHERE company=? AND id=?',(cid,product)).fetchone()))
            self.assertIsNone(db.execute('SELECT qty FROM moves WHERE company=? AND order_id=?',(cid,order)).fetchone())
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute('DELETE FROM inventory_openings WHERE company=? AND product=?',(cid,product))
        legacy = self.request(route,self.accountant)[0]
        self.assertEqual(1,legacy['unknown_openings'])
        self.assertNotIn('total_stock',legacy['counts'])
        self.assertIn('sale_movement',legacy['counts'])

    def test_stock_reconciliation_paginates_and_reports_overdraw(self):
        company = self.approval
        records = self.records(company,self.owner_b,self.rep_id,stock=10)
        product = records['product']
        transfers = company+'/stock-transfers'
        transfer = self.request(transfers,self.accountant,{'product':product,'rep':self.rep_id,
                                'direction':'issue','qty':5},uuid4())[0]['id']
        self.request(transfers+'/'+transfer+'/approve',self.accountant,{},uuid4())
        cid = company.rsplit('/',1)[-1]
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute("INSERT INTO stock_dispatch_movements(company,id,transfer,kind,qty,actor,note) VALUES(?,?,?,'receive',6,?,'test')",(cid,str(uuid4()),transfer,self.rep_id))
            for n in range(32):
                db.execute('INSERT INTO products(company,id,name,price,stock) VALUES(?,?,?,?,?)',(cid,str(uuid4()),str(n),100,0))
        route = company+'/stock-reconciliation'
        first = self.request(route,self.accountant)[0]
        second = self.request(route+'?page=2',self.accountant)[0]
        self.assertEqual(32,first['unknown_openings'])
        self.assertEqual(1,first['counts']['dispatch_overdraw'])
        self.assertEqual(first['count'],second['count'])
        self.assertEqual(first['count'],len(first['issues'])+len(second['issues']))
        self.assertTrue(any(row['kind']=='dispatch_overdraw' and row['ref']==transfer for row in first['issues']))

    def test_stock_custody_issue_sale_and_return_reconcile_each_location(self):
        company = self.approval
        records = self.records(company, self.owner_b, self.rep_id, stock=30)
        product = records['product']
        route = company + '/stock-transfers'
        ledger = company + '/products/' + product + '/inventory-ledger'
        other = self.member(company, self.owner_b, 'other-rep', 'rep')
        other_cookie = self.login('other-rep')
        issue = {'product':product, 'rep':self.rep_id, 'direction':'issue', 'qty':20}

        def stock(location, cookie=self.accountant):
            return self.request(ledger + '?location=' + location, cookie)[0]['current']

        key = uuid4()
        transfer = self.request(route, self.accountant, issue, key)[0]
        self.assertEqual('pending', transfer['status'])
        self.assertEqual(transfer, self.request(route, self.accountant, issue, key)[0])
        self.request(route, self.accountant, {**issue,'qty':19}, key, expected=409)
        self.assertEqual(30, stock('main')['stock'])
        self.assertEqual(0, stock(self.rep_id)['stock'])
        approve = route + '/' + transfer['id'] + '/approve'
        self.request(approve, self.rep, {}, uuid4(), expected=403)
        key = uuid4()
        with ThreadPoolExecutor(max_workers=2) as pool:
            approvals = list(pool.map(lambda _: self.request(approve, self.accountant, {}, key)[0], range(2)))
        self.assertEqual([{'id':transfer['id'],'status':'in_transit'}]*2, approvals)
        self.request(approve, self.accountant, {}, uuid4(), expected=409)
        self.assertEqual(10, stock('main')['stock'])
        self.assertEqual(0, stock(self.rep_id,self.rep)['stock'])
        confirmed = self.request(route+'/'+transfer['id']+'/receive',self.rep,{'qty':20},uuid4())[0]
        self.assertEqual('posted',confirmed['status'])
        self.assertEqual(20, stock(self.rep_id,self.rep)['stock'])
        self.request(ledger + '?location=main', self.rep, expected=404)
        self.request(ledger + '?location=' + other, self.rep, expected=404)
        self.request(route, self.rep, {**issue,'direction':'return','rep':other,'qty':1}, uuid4(), expected=404)
        self.assertEqual([], self.request(route, other_cookie)[0]['items'])
        other_state = self.request(company, other_cookie)[0]
        self.assertEqual(([],0), (other_state['stock_custody']['positions'],other_state['products'][0]['stock']))

        order = self.request(company + '/orders', self.rep,
                             {**records,'qty':5,'stock_source':self.rep_id}, uuid4())[0]['id']
        sale = company + '/orders/' + order
        self.request(sale + '/approve', self.accountant, {}, uuid4())
        self.assertEqual(15, stock(self.rep_id)['stock'])
        self.assertEqual(10, stock('main')['stock'])
        transfer_back = self.request(route, self.rep, {**issue,'direction':'return','qty':3}, uuid4())[0]
        self.assertEqual('pending', transfer_back['status'])
        self.request(route + '/' + transfer_back['id'] + '/approve', self.accountant, {}, uuid4())
        self.assertEqual(12, stock(self.rep_id)['stock'])
        self.assertEqual(13, stock('main')['stock'])
        self.assertEqual(25, self.request(company, self.accountant)[0]['products'][0]['stock'])
        rep_report = self.request(ledger + '?location=' + self.rep_id, self.rep)[0]
        self.assertEqual([('transfer_receive',20,20),('sale',-5,15),('transfer_return',-3,12)],
                         [(item['kind'],item['delta'],item['balance']) for item in rep_report['entries']])
        main_report = self.request(ledger + '?location=main', self.accountant)[0]
        self.assertEqual([('opening',30),('transfer_issue',10),('transfer_return',13)],
                         [(item['kind'],item['balance']) for item in main_report['entries']])
        self.assertEqual((0,0), (rep_report['stock_difference'],main_report['stock_difference']))

        # A customer return can be taken in by the main warehouse after an order sold from custody.
        customer_return = self.request(sale + '/returns', self.rep, {'qty':2}, uuid4())[0]['id']
        receive = company + '/returns/' + customer_return
        self.request(receive + '/approve', self.accountant, {}, uuid4())
        self.request(receive + '/receive', self.accountant, {'stock_destination':'main','sellable_qty':1}, uuid4())
        self.assertEqual(12, stock(self.rep_id)['stock'])
        self.assertEqual(14, stock('main')['stock'])
        self.assertEqual(1, self.request(ledger + '?location=main', self.accountant)[0]['damaged'])
        self.assertEqual([('opening',30),('sale',-5),('return',1)],
                         [(item['kind'],item['delta']) for item in self.request(ledger, self.accountant)[0]['entries']])
        company_id = company.rsplit('/',1)[-1]
        with closing(core.connect(self.database)) as db:
            self.assertCountEqual(['invoice','sale_return'], [row['kind'] for row in
                                  db.execute('SELECT kind FROM journal WHERE company=?', (company_id,))])

    def test_overdue_dispatch_alert_is_scoped_and_tracks_current_remaining_quantity(self):
        company = self.approval
        item = self.records(company,self.owner_b,self.rep_id,stock=40)
        transfers = company+'/stock-transfers'
        inbox = company+'/notifications'
        fields = {'product':item['product'],'rep':self.rep_id,'direction':'issue','qty':8,'expected_on':'2030-12-01'}
        transfer = self.request(transfers,self.accountant,fields,uuid4())[0]['id']
        endpoint = transfers+'/'+transfer
        self.request(transfers,self.accountant,fields,uuid4())  # still waiting for dispatch
        self.request(endpoint+'/approve',self.accountant,{},uuid4())
        unscheduled = self.request(transfers,self.accountant,{**fields,'expected_on':None},uuid4())[0]['id']
        self.request(transfers+'/'+unscheduled+'/approve',self.accountant,{},uuid4())
        self.request(endpoint+'/receive',self.rep,{'qty':3},uuid4())

        def collect(now):
            with closing(core.connect(self.database)) as db:
                return dispatch_overdue.collect(db,now=now)

        before = datetime(2030,12,1,21,59,tzinfo=timezone.utc)
        midnight = datetime(2030,12,1,22,0,tzinfo=timezone.utc)
        self.assertEqual(0,collect(before))
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual([1,0],list(pool.map(collect,[midnight,midnight])))
        self.assertEqual(0,collect(midnight))
        owner_event, = self.request(inbox,self.owner_b)[0]['items']
        accountant_event, = self.request(inbox,self.accountant)[0]['items']
        self.assertEqual(owner_event,accountant_event)
        self.assertEqual(('stock_dispatch.overdue',transfer),(owner_event['kind'],owner_event['transfer']))
        self.assertTrue(owner_event['detail'].endswith('5'))
        self.request(inbox,self.owner_a,expected=404)
        self.request(inbox+'/'+str(owner_event['id']),self.rep,expected=404)
        self.request(inbox+'/'+str(owner_event['id']),self.owner_a,expected=404)
        self.assertNotIn('stock_dispatch.overdue',[e['kind'] for e in self.request(inbox,self.rep)[0]['items']])
        self.request(inbox+'/'+str(owner_event['id'])+'/read',self.owner_b,{})
        self.assertEqual(0,self.request(inbox+'?status=unread',self.owner_b)[0]['count'])
        self.assertEqual(1,self.request(inbox+'?status=unread',self.accountant)[0]['count'])

        self.request(endpoint+'/receive',self.rep,{'qty':2},uuid4())
        current, = self.request(inbox,self.accountant)[0]['items']
        self.assertEqual(owner_event['id'],current['id'])
        self.assertTrue(current['detail'].endswith('3'))
        self.request(endpoint+'/schedule',self.accountant,{'expected_on':'2030-12-03','revision':0},uuid4())
        self.assertEqual([],self.request(inbox,self.accountant)[0]['items'])
        self.assertEqual(0,collect(midnight))
        old = self.request(inbox+'/'+str(owner_event['id']),self.accountant)[0]
        self.assertEqual(transfer,old['transfer'])

        self.assertEqual(1,collect(datetime(2030,12,3,22,0,tzinfo=timezone.utc)))
        later, = self.request(inbox+'?status=unread',self.owner_b)[0]['items']
        self.assertNotEqual(owner_event['id'],later['id'])
        self.request(endpoint+'/receive',self.rep,{'qty':3},uuid4())
        self.assertEqual([],self.request(inbox,self.owner_b)[0]['items'])
        self.assertEqual(transfer,self.request(inbox+'/'+str(later['id']),self.owner_b)[0]['transfer'])

    def test_overdue_dispatch_worker_runs_with_no_inbox_requests(self):
        company = self.approval
        item = self.records(company,self.owner_b,self.rep_id)
        transfers = company+'/stock-transfers'
        self.server.secure_cookies = True
        key = web_push.b64(b'\x04'+b'x'*64)
        with patch.dict(os.environ,{'MADAR_WEB_PUSH_PUBLIC_KEY':key}):
            for name,user in (('rep',self.rep),('office',self.accountant)):
                self.request(company+'/push',user,{
                    'endpoint':'https://fcm.googleapis.com/fcm/send/overdue-'+name,
                    'keys':{'p256dh':key,'auth':web_push.b64(b'x'*16)}
                })
        shipment = self.request(transfers,self.accountant,{
            'product':item['product'],'rep':self.rep_id,'direction':'issue','qty':2,'expected_on':'2030-12-01'
        },uuid4())[0]['id']
        self.request(transfers+'/'+shipment+'/approve',self.accountant,{},uuid4())
        worker_finished = threading.Event()
        original = dispatch_overdue.collect

        def check(db):
            count = original(db,now=datetime(2030,12,1,22,0,tzinfo=timezone.utc))
            if count:
                worker_finished.set()
            return count

        with patch('madar.dispatch_overdue.collect',side_effect=check):
            with make_server(self.database,0) as second:
                thread = threading.Thread(target=second.serve_forever,daemon=True)
                thread.start()
                try:
                    self.assertTrue(worker_finished.wait(5),'the server did not schedule an overdue dispatch alert')
                finally:
                    second.shutdown()
                    thread.join()
        alert, = self.request(company+'/notifications',self.accountant)[0]['items']
        self.assertEqual(('stock_dispatch.overdue',shipment),(alert['kind'],alert['transfer']))
        sent = []
        def send(device,event):
            sent.append((device['endpoint'],event))
            return 201

        with closing(core.connect(self.database)) as db:
            self.assertEqual(2,web_push.deliver(db,send))
            self.assertEqual(0,web_push.deliver(db,send))
        self.assertEqual([('https://fcm.googleapis.com/fcm/send/overdue-office',alert['id'])],
                         [entry for entry in sent if entry[1]==alert['id']])

    def test_dispatch_notifications_target_the_transfer_and_respect_inbox_and_push_scope(self):
        company = self.approval
        product = self.records(company,self.owner_b,self.rep_id,stock=30)['product']
        peer_id = self.member(company,self.owner_b,'shipping-peer','rep')
        peer = self.login('shipping-peer')
        transfers = company+'/stock-transfers'
        inbox = company+'/notifications'
        self.server.secure_cookies = True
        key = web_push.b64(b'\x04'+b'x'*64)
        with patch.dict(os.environ,{'MADAR_WEB_PUSH_PUBLIC_KEY':key}):
            for index, user in enumerate((self.rep,peer,self.owner_b,self.accountant)):
                self.request(company+'/push',user,{
                    'endpoint':'https://fcm.googleapis.com/fcm/send/shipping-'+str(index),
                    'keys':{'p256dh':key,'auth':web_push.b64(b'x'*16)}
                })

        issue = {'product':product,'rep':self.rep_id,'direction':'issue','qty':10}
        shipment = self.request(transfers,self.accountant,issue,uuid4())[0]['id']
        endpoint = transfers+'/'+shipment
        for user in (self.rep,self.owner_b,self.accountant,peer):
            self.assertEqual([],self.request(inbox,user)[0]['items'])
        key = uuid4()
        self.request(endpoint+'/approve',self.accountant,{},key)
        self.request(endpoint+'/approve',self.accountant,{},key)
        shipped, = self.request(inbox,self.rep)[0]['items']
        self.assertEqual(('stock_dispatch.sent',shipment),(shipped['kind'],shipped['transfer']))
        self.assertEqual(shipped,self.request(inbox+'/'+str(shipped['id']),self.rep)[0])
        self.assertEqual(shipment,self.request(endpoint,self.rep)[0]['id'])
        for user in (peer,self.owner_b,self.accountant):
            self.request(inbox+'/'+str(shipped['id']),user,expected=404)
        self.request(endpoint,peer,expected=404)
        self.request(self.direct+'/notifications/'+str(shipped['id']),self.owner_a,expected=404)
        self.request(endpoint+'/receive',self.rep,{'qty':7},uuid4())
        key = uuid4()
        fields = {'qty':3,'reason':'الجزء الباقي لم يصل'}
        incident = self.request(endpoint+'/incidents',self.rep,fields,key)[0]['id']
        self.assertEqual(incident,self.request(endpoint+'/incidents',self.rep,fields,key)[0]['id'])
        reported, = self.request(inbox,self.owner_b)[0]['items']
        self.assertEqual(('stock_dispatch.incident_reported',shipment),(reported['kind'],reported['transfer']))
        self.assertEqual(incident,self.request(endpoint+'/incidents',self.owner_b)[0]['items'][0]['id'])
        self.assertEqual([],self.request(inbox,self.accountant)[0]['items'])
        self.assertEqual([],self.request(inbox,peer)[0]['items'])
        self.request(inbox+'/'+str(reported['id'])+'/read',self.rep,{},expected=404)

        recipients = []
        def send(device,event):
            recipients.append((device['endpoint'],event))
            return 201

        with closing(core.connect(self.database)) as db:
            self.assertEqual(2,web_push.deliver(db,send))
            self.assertEqual(0,web_push.deliver(db,send))
        self.assertCountEqual([
            ('https://fcm.googleapis.com/fcm/send/shipping-0',shipped['id']),
            ('https://fcm.googleapis.com/fcm/send/shipping-2',reported['id'])
        ],recipients)
        self.request(inbox+'/'+str(shipped['id'])+'/read',self.rep,{})
        self.assertEqual(0,self.request(inbox,self.rep)[0]['unread'])
        self.assertEqual(1,self.request(inbox,self.owner_b)[0]['unread'])
        self.request(endpoint+'/incidents/'+incident+'/approve',self.owner_b,{'qty':3,'reason':'تم التحقق'},uuid4())
        self.assertEqual('closed',self.request(endpoint,self.rep)[0]['status'])
        self.assertEqual(shipment,self.request(inbox+'/'+str(reported['id']),self.owner_b)[0]['transfer'])

    def test_dispatch_incident_report_filters_totals_and_cairo_dates(self):
        company = self.approval
        product = self.records(company,self.owner_b,self.rep_id,stock=40)['product']
        other_product = self.records(company,self.owner_b,self.rep_id,stock=40)['product']
        outside_product = self.records(self.direct,self.owner_a)['product']
        peer_id = self.member(company,self.owner_b,'report-peer','rep')
        transfers = company+'/stock-transfers'
        route = company+'/stock-dispatch-incident-report'
        self.request(company+'/stock-transfer-settings',self.owner_b,{'approval':False},uuid4())

        def incident(rep, item, qty):
            transfer = self.request(transfers,self.accountant,{
                'product':item,'rep':rep,'direction':'issue','qty':qty
            },uuid4())[0]['id']
            base = transfers+'/'+transfer+'/incidents'
            case = self.request(base,self.accountant,{'qty':qty,'reason':'فرق تم تسجيله'},uuid4())[0]['id']
            return transfer,case,base+'/'+case

        settled_transfer,settled,settled_path = incident(self.rep_id,product,5)
        self.request(settled_path+'/approve',self.owner_b,{'qty':2,'reason':'تم تأكيد قطعتين'},uuid4())
        _,pending,_ = incident(self.rep_id,product,4)
        _,dismissed,dismissed_path = incident(peer_id,product,3)
        self.request(dismissed_path+'/dismiss',self.owner_b,{'reason':'وصلت البضاعة'},uuid4())
        _,different,_ = incident(self.rep_id,other_product,6)
        _,outside,_ = incident(self.rep_id,product,2)
        with closing(core.connect(self.database)) as db, core.write(db):
            db.executemany('UPDATE stock_dispatch_incidents SET created=? WHERE id=?',[
                ('2026-11-30 22:00:00',settled),
                ('2026-12-01 00:10:00',pending),
                ('2026-12-01 12:00:00',dismissed),
                ('2026-12-01 21:59:59',different),
                ('2026-12-01 22:00:00',outside),
            ])
        day = route+'?from=2026-12-01&to=2026-12-01'
        self.request(day,self.rep,expected=403)
        self.request(day,self.owner_a,expected=404)
        self.request(day+'&product='+outside_product,self.accountant,expected=404)
        self.request(day+'&rep=missing-user',self.accountant,expected=404)
        self.request(day+'&status=other',self.accountant,expected=400)
        self.request(route+'?from=2026-12-02&to=2026-12-01',self.accountant,expected=400)

        with patch('madar.reports.PAGE_SIZE',2):
            report = self.request(day,self.accountant)[0]
            page2 = self.request(day+'&page=2',self.owner_b)[0]
        self.assertEqual([different,dismissed],[row['id'] for row in report['items']])
        self.assertEqual([pending,settled],[row['id'] for row in page2['items']])
        self.assertEqual(report['totals'],page2['totals'])
        self.assertEqual({'cases':4,'pending_cases':2,'approved_cases':1,'dismissed_cases':1,
                          'reported_qty':18,'settled_qty':2,'pending_qty':10},report['totals'])
        report_row = page2['items'][1]
        self.assertEqual((settled_transfer,'تم تأكيد قطعتين'),(report_row['transfer'],report_row['review_reason']))
        filtered = self.request(day+'&rep='+self.rep_id+'&product='+product,self.owner_b)[0]
        self.assertEqual([pending,settled],[row['id'] for row in filtered['items']])
        self.assertEqual((2,9,2,4),tuple(filtered['totals'][key] for key in
                                        ('cases','reported_qty','settled_qty','pending_qty')))
        pending_only = self.request(day+'&rep='+self.rep_id+'&product='+product+'&status=pending',self.accountant)[0]
        self.assertEqual([pending],[row['id'] for row in pending_only['items']])
        self.assertEqual((1,4,0,4),tuple(pending_only['totals'][key] for key in
                                        ('pending_cases','reported_qty','settled_qty','pending_qty')))
        tomorrow = self.request(route+'?from=2026-12-02',self.accountant)[0]
        self.assertEqual([outside],[row['id'] for row in tomorrow['items']])

    def test_dispatch_incident_csv_exports_all_filtered_rows_with_shared_permissions(self):
        company = self.approval
        item = self.records(company,self.owner_b,self.rep_id,stock=20)['product']
        other = self.records(company,self.owner_b,self.rep_id,stock=20)['product']
        base = company+'/stock-dispatch-incident-report'
        self.request(company+'/stock-transfer-settings',self.owner_b,{'approval':False},uuid4())

        def incident(product, reason):
            shipment = self.request(company+'/stock-transfers',self.owner_b,{
                'product':product, 'rep':self.rep_id, 'direction':'issue', 'qty':3
            },uuid4())[0]['id']
            created = self.request(company+'/stock-transfers/'+shipment+'/incidents',self.rep,
                                   {'qty':3,'reason':reason},uuid4())[0]['id']
            return shipment,created

        reason = 'ملاحظة, "عربي"\nسطر ثانٍ'
        shipment_a,first = incident(item,reason)
        shipment_b,second = incident(item,'=1+2')
        _,excluded = incident(other,'صنف آخر')
        self.request(company+'/stock-transfers/'+shipment_a+'/incidents/'+first+'/approve',
                     self.owner_b,{'qty':2,'reason':'تم التأكيد'},uuid4())
        with closing(core.connect(self.database)) as db, core.write(db):
            db.executemany('UPDATE stock_dispatch_incidents SET created=? WHERE id=?',[
                ('2026-11-30 22:00:00',first),('2026-12-01 00:00:00',second),('2026-12-01 20:00:00',excluded)
            ])
        filters = '?from=2026-12-01&to=2026-12-01&product='+item+'&rep='+self.rep_id
        path = base+'.csv'
        self.request(path+filters,self.rep,expected=403)
        self.request(path+filters,self.owner_a,expected=404)
        self.request(path+'?status=invalid',self.accountant,expected=400)
        self.request(path,expected=401)

        def download(suffix):
            connection = HTTPConnection('127.0.0.1',self.server.server_port,timeout=10)
            try:
                connection.request('GET','/api/v1'+path+suffix,headers={'Cookie':self.accountant})
                response = connection.getresponse()
                body = response.read()
                self.assertEqual(200,response.status,body)
                self.assertEqual('text/csv; charset=utf-8',response.getheader('Content-Type'))
                self.assertEqual('attachment; filename="stock-dispatch-incidents-2026-12-01-to-2026-12-01.csv"',
                                 response.getheader('Content-Disposition'))
                self.assertTrue(body.startswith(b'\xef\xbb\xbf'))
                return list(csv.DictReader(StringIO(body.decode('utf-8-sig'))))
            finally:
                connection.close()

        with patch('madar.reports.PAGE_SIZE',1):
            report = self.request(base+filters,self.accountant)[0]
            self.assertEqual(1,len(report['items']))
            self.assertEqual(2,report['count'])
            rows = download(filters+'&page=2')
        self.assertEqual([second,first],[row['مرجع البلاغ'] for row in rows])
        self.assertEqual([shipment_b,shipment_a],[row['مرجع التحويل'] for row in rows])
        self.assertEqual(["'=1+2",reason],[row['سبب البلاغ'] for row in rows])
        self.assertEqual('2026-12-01 00:00:00',rows[1]['تاريخ البلاغ بتوقيت القاهرة'])
        self.assertEqual('2',rows[1]['الكمية المسوّاة'])
        self.assertEqual('تم التأكيد',rows[1]['سبب القرار'])
        self.assertEqual([first],[row['مرجع البلاغ'] for row in download(filters+'&status=approved')])
        self.assertEqual([],download(filters+'&status=dismissed'))

    def test_dispatch_decision_alerts_open_the_exact_incident_for_the_assigned_rep(self):
        company = self.approval
        product = self.records(company,self.owner_b,self.rep_id,stock=30)['product']
        peer_id = self.member(company,self.owner_b,'decision-peer','rep')
        peer = self.login('decision-peer')
        inbox = company+'/notifications'
        transfers = company+'/stock-transfers'
        self.request(company+'/stock-transfer-settings',self.owner_b,{'approval':False},uuid4())
        self.server.secure_cookies = True
        key = web_push.b64(b'\x04'+b'x'*64)
        with patch.dict(os.environ,{'MADAR_WEB_PUSH_PUBLIC_KEY':key}):
            for name,user in (('assigned',self.rep),('peer',peer),('office',self.accountant)):
                self.request(company+'/push',user,{
                    'endpoint':'https://fcm.googleapis.com/fcm/send/decision-'+name,
                    'keys':{'p256dh':key,'auth':web_push.b64(b'x'*16)}
                })
        issue = {'product':product,'rep':self.rep_id,'direction':'issue','qty':10}
        shipment = self.request(transfers,self.accountant,issue,uuid4())[0]['id']
        base = transfers+'/'+shipment+'/incidents'
        first = self.request(base,self.accountant,{'qty':3,'reason':'ثلاث قطع ماوصلتش'},uuid4())[0]['id']
        reported, = self.request(inbox,self.owner_b)[0]['items']
        self.assertEqual((shipment,first),(reported['transfer'],reported['incident']))
        approval = {'qty':2,'reason':'تم التحقق من فقد قطعتين'}
        key = uuid4()
        result = self.request(base+'/'+first+'/approve',self.owner_b,approval,key)[0]
        self.assertEqual(result,self.request(base+'/'+first+'/approve',self.owner_b,approval,key)[0])

        second = self.request(base,self.rep,{'qty':1,'reason':'قطعة تحت المراجعة'},uuid4())[0]['id']
        self.request(base+'/'+second+'/dismiss',self.owner_b,{'reason':'وصلت القطعة'},uuid4())
        events = [event for event in self.request(inbox,self.rep)[0]['items'] if event['incident']]
        self.assertEqual([second,first],[event['incident'] for event in events])
        self.assertEqual(['stock_dispatch.incident_dismissed','stock_dispatch.incident_approved'],
                         [event['kind'] for event in events])
        self.assertTrue(events[1]['detail'].endswith('2'))
        for event,expected in zip(events,[(0,'وصلت القطعة'),(2,approval['reason'])]):
            self.assertEqual(shipment,event['transfer'])
            notice = inbox+'/'+str(event['id'])
            self.assertEqual(event,self.request(notice,self.rep)[0])
            self.request(notice,peer,expected=404)
            self.request(notice,self.accountant,expected=404)
            self.request(notice,self.owner_a,expected=404)
            url = base+'/'+event['incident']
            self.request(url,peer,expected=404)
            self.request(url,self.owner_a,expected=404)
            detail = self.request(url,self.rep)[0]['item']
            self.assertEqual(event['incident'],detail['id'])
            self.assertEqual(expected,(detail['settled_qty'],detail['review_reason']))

        wrong_transfer = self.request(transfers,self.accountant,{**issue,'qty':1},uuid4())[0]['id']
        self.request(transfers+'/'+wrong_transfer+'/incidents/'+first,self.rep,expected=404)
        self.assertEqual([],self.request(inbox,peer)[0]['items'])
        self.assertEqual([],self.request(inbox,self.accountant)[0]['items'])
        sent = []
        def send(device,event):
            sent.append((device['endpoint'],event))
            return 201
        with closing(core.connect(self.database)) as db:
            self.assertEqual(4,web_push.deliver(db,send))
            self.assertEqual(0,web_push.deliver(db,send))
        outcome_ids = {event['id'] for event in events}
        self.assertCountEqual([('https://fcm.googleapis.com/fcm/send/decision-assigned',eid) for eid in outcome_ids],
                              [entry for entry in sent if entry[1] in outcome_ids])

    def test_dispatch_incident_settles_only_remaining_stock_and_preserves_location_balances(self):
        company = self.approval
        product = self.records(company,self.owner_b,self.rep_id,stock=30)['product']
        transfers = company+'/stock-transfers'
        ledger = company+'/products/'+product+'/inventory-ledger'
        other = self.member(company,self.owner_b,'other-rep','rep')
        other_cookie = self.login('other-rep')
        self.request(company+'/stock-transfer-settings',self.owner_b,{'approval':False},uuid4())
        fields = {'product':product,'rep':self.rep_id,'direction':'issue','qty':10,'expected_on':'2026-01-01'}
        issued = self.request(transfers,self.accountant,fields,uuid4())[0]['id']
        endpoint = transfers+'/'+issued
        incident_path = endpoint+'/incidents'
        self.request(endpoint+'/receive',self.rep,{'qty':6},uuid4())

        details = {'qty':4,'reason':'الباقي لم يصل'}
        self.request(incident_path,other_cookie,expected=404)
        self.request(incident_path,other_cookie,details,uuid4(),expected=404)
        self.request(incident_path,self.owner_a,details,uuid4(),expected=404)
        self.request(incident_path,self.rep,{**details,'qty':5},uuid4(),expected=409)
        self.request(incident_path,self.rep,{**details,'reason':''},uuid4(),expected=400)
        key = uuid4()
        incident = self.request(incident_path,self.rep,details,key)[0]['id']
        self.assertEqual(incident,self.request(incident_path,self.rep,details,key)[0]['id'])
        self.assertEqual('stock_incident_pending',
                         self.request(incident_path,self.accountant,details,uuid4(),expected=409)[0]['error'])
        case_table = self.request(transfers+'?incident=pending',self.accountant)[0]
        self.assertEqual([issued],[item['id'] for item in case_table['items']])
        self.assertEqual([],self.request(transfers+'?incident=pending',other_cookie)[0]['items'])
        report = self.request(ledger,self.accountant)[0]
        self.assertEqual((30,4),(report['current']['stock'],report['in_transit']))

        approve = incident_path+'/'+incident+'/approve'
        for callback in (self.rep,self.accountant):
            self.request(approve,callback,details,uuid4(),expected=403)
        self.request(endpoint+'/receive',self.rep,{'qty':1},uuid4())
        self.request(endpoint+'/recover',self.accountant,{'qty':1,'note':'رجعت فعليًا'},uuid4())
        exceeded = self.request(approve,self.owner_b,{**details,'qty':3},uuid4(),expected=409)[0]
        self.assertEqual('stock_incident_quantity_exceeded',exceeded['error'])
        key = uuid4()
        reason = {'qty':2,'reason':'تم تأكيد فقد قطعتين'}
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: self.request(approve,self.owner_b,reason,key)[0],range(2)))
        self.assertEqual([{'id':incident,'status':'approved','settled_qty':2,'remaining':0}]*2,outcomes)
        self.request(approve,self.owner_b,reason,uuid4(),expected=409)

        visible = self.request(incident_path,self.rep)[0]['items'][0]
        self.assertEqual((4,2,reason['reason']),
                         tuple(visible[name] for name in ('qty','settled_qty','review_reason')))
        shipment = self.request(transfers+'?status=closed',self.accountant)[0]['items'][0]
        self.assertEqual((7,1,2,0,None),tuple(shipment[key] for key in ('received','recovered','lost','remaining','schedule')))
        self.assertEqual(0,self.request(transfers+'?incident=pending',self.accountant)[0]['count'])
        report = self.request(ledger,self.accountant)[0]
        self.assertEqual((28,0,28,0),(report['closing'],report['stock_difference'],report['current']['available'],report['in_transit']))
        loss = report['entries'][-1]
        self.assertEqual(('dispatch_loss',-2,reason['reason']),
                         tuple(loss[name] for name in ('kind','delta','note')))
        for location, balance in (('main',21),(self.rep_id,7)):
            position = self.request(ledger+'?location='+location,self.accountant)[0]
            self.assertEqual((balance,0),(position['closing'],position['stock_difference']))
            self.assertNotIn('dispatch_loss',[entry['kind'] for entry in position['entries']])

        next_issue = self.request(transfers,self.accountant,{**fields,'qty':3},uuid4())[0]['id']
        next_path = transfers+'/'+next_issue
        opened = self.request(next_path+'/incidents',self.accountant,
                              {'qty':3,'reason':'لم يظهر الشحن مؤقتًا'},uuid4())[0]['id']
        self.request(next_path+'/receive',self.rep,{'qty':3},uuid4())
        self.request(next_path+'/incidents/'+opened+'/dismiss',self.owner_b,
                     {'reason':'وصلت الكمية كلها'},uuid4())
        self.assertEqual('dismissed',self.request(next_path+'/incidents',self.rep)[0]['items'][0]['status'])
        self.assertEqual(28,self.request(ledger,self.accountant)[0]['closing'])
        self.assertEqual(0,self.request(company+'/stock-reconciliation',self.accountant)[0]['count'])

    def test_dispatch_schedule_tracks_quantity_until_closed_and_respects_cairo_day(self):
        company = self.approval
        product = self.records(company,self.owner_b,self.rep_id,stock=40)['product']
        transfers = company+'/stock-transfers'
        other = self.member(company,self.owner_b,'other-rep','rep')
        other_cookie = self.login('other-rep')
        issue = {'product':product,'rep':self.rep_id,'direction':'issue','qty':8}
        self.request(transfers,self.accountant,{**issue,'expected_on':'2026-02-30'},uuid4(),expected=400)

        def create(when=None, rep=self.rep_id):
            return self.request(transfers,self.accountant,{**issue,'rep':rep,'expected_on':when},uuid4())[0]['id']

        def approve(transfer):
            self.request(transfers+'/'+transfer+'/approve',self.accountant,{},uuid4())

        late = create('2026-11-30')
        today = create('2026-12-01')
        next_day = create('2026-12-02')
        no_date = create(rep=other)
        draft = create('2026-11-28')
        for transfer in (late,today,next_day,no_date):
            approve(transfer)

        after_midnight = datetime(2026,11,30,22,1,tzinfo=timezone.utc)
        with patch('madar.stock_custody.datetime') as clock:
            clock.now.side_effect = lambda tz: after_midnight.astimezone(tz)
            report = self.request(transfers+'?schedule=open',self.accountant)[0]
            self.assertEqual('2026-12-01',report['as_of'])
            self.assertEqual(4,report['count'])
            self.assertEqual({late:'late',today:'today',next_day:'upcoming',no_date:'unscheduled'},
                             {row['id']:row['schedule'] for row in report['items']})
            self.assertEqual({state:{'shipments':1,'qty':8} for state in ('late','today','upcoming','unscheduled')},
                             report['summary'])
            visible = self.request(transfers+'?schedule=open',self.rep)[0]
            self.assertEqual({late,today,next_day},{row['id'] for row in visible['items']})
            self.assertEqual([no_date],[row['id'] for row in self.request(transfers+'?schedule=open',other_cookie)[0]['items']])
            self.request(transfers+'?schedule=unknown',self.rep,expected=400)

            path = transfers+'/'+late
            plan = path+'/schedule'
            fields = {'expected_on':'2026-12-03','revision':0}
            self.request(plan,self.rep,fields,uuid4(),expected=403)
            self.request(plan,self.owner_a,fields,uuid4(),expected=404)
            self.request(transfers+'/'+draft+'/schedule',self.accountant,fields,uuid4())
            self.request(path+'/receive',self.rep,{'qty':3},uuid4())
            current = self.request(transfers+'?schedule=late&status=partial',self.accountant)[0]
            self.assertEqual([(late,3,5)],[(row['id'],row['received'],row['remaining']) for row in current['items']])
            self.assertEqual({'shipments':1,'qty':5},current['summary']['late'])
            self.assertEqual(0,self.request(transfers+'?schedule=late&status=in_transit',self.accountant)[0]['count'])

            key = uuid4()
            rescheduled = self.request(plan,self.accountant,fields,key)[0]
            self.assertEqual({'id':late,'expected_on':'2026-12-03','revision':1},rescheduled)
            self.assertEqual(rescheduled,self.request(plan,self.accountant,fields,key)[0])
            conflict = self.request(plan,self.owner_b,{'expected_on':None,'revision':0},uuid4(),expected=409)[0]
            self.assertEqual('stock_schedule_changed',conflict['error'])
            self.assertEqual([],self.request(transfers+'?schedule=late',self.accountant)[0]['items'])
            self.assertEqual(2,self.request(transfers+'?schedule=upcoming',self.accountant)[0]['count'])
            self.request(plan,self.owner_b,{'expected_on':'2026-11-30','revision':1},uuid4())
            self.request(path+'/recover',self.accountant,{'qty':5,'note':'رجع للمخزن'},uuid4())
            self.assertEqual(0,self.request(transfers+'?schedule=late',self.accountant)[0]['count'])
            closed = self.request(transfers+'?status=closed',self.accountant)[0]['items'][0]
            self.assertEqual((late,'2026-11-30',None,0),
                             tuple(closed[k] for k in ('id','expected_on','schedule','remaining')))
            self.assertEqual('stock_dispatch_closed',
                             self.request(plan,self.accountant,{**fields,'revision':2},uuid4(),expected=409)[0]['error'])

        before_midnight = datetime(2026,11,30,21,59,tzinfo=timezone.utc)
        with patch('madar.stock_custody.datetime') as clock:
            clock.now.side_effect = lambda tz: before_midnight.astimezone(tz)
            self.assertEqual('2026-11-30',self.request(transfers,self.rep)[0]['as_of'])
            self.assertCountEqual([today,next_day],
                                  [row['id'] for row in self.request(transfers+'?schedule=upcoming',self.rep)[0]['items']])

    def test_dispatch_confirms_partial_receipt_and_returns_unreceived_stock_to_main(self):
        company = self.approval
        order = self.records(company,self.owner_b,self.rep_id,stock=28)
        product = order['product']
        transfers = company+'/stock-transfers'
        route = company+'/products/'+product+'/inventory-ledger'
        other = self.member(company,self.owner_b,'other-rep','rep')
        other_cookie = self.login('other-rep')
        self.request(company+'/stock-transfer-settings',self.owner_b,{'approval':False},uuid4())
        issued = self.request(transfers,self.accountant,
                              {'product':product,'rep':self.rep_id,'direction':'issue','qty':20},uuid4())[0]
        self.assertEqual('in_transit',issued['status'])
        endpoint = transfers+'/'+issued['id']
        def balance(location, cookie=self.accountant):
            path = route if location == 'all' else route+'?location='+location
            return self.request(path,cookie)[0]['current']

        self.assertEqual({'stock':28,'reserved':0,'available':8},balance('all'))
        self.assertEqual(8,balance('main')['stock'])
        self.assertEqual(0,balance(self.rep_id,self.rep)['stock'])
        self.assertEqual([],self.request(transfers,other_cookie)[0]['items'])
        self.request(endpoint+'/receive',other_cookie,{'qty':1},uuid4(),expected=404)
        self.request(endpoint+'/receive',self.accountant,{'qty':1},uuid4(),expected=403)
        self.request(endpoint+'/recover',self.rep,{'qty':1,'note':'رد'},uuid4(),expected=403)
        main_order = self.request(company+'/orders',self.rep,{**order,'qty':9},uuid4())[0]['id']
        rep_order = self.request(company+'/orders',self.rep,{**order,'qty':6,'stock_source':self.rep_id},uuid4())[0]['id']
        for order_id in (main_order,rep_order):
            blocked = self.request(company+'/orders/'+order_id+'/approve',self.accountant,{},uuid4(),expected=409)[0]
            self.assertEqual('stock_short',blocked['error'])

        key = uuid4()
        receipt = {'qty':14,'note':'الباقي لسه في الطريق'}
        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts = list(pool.map(lambda _: self.request(endpoint+'/receive',self.rep,receipt,key)[0],range(2)))
        self.assertEqual([{'id':issued['id'],'status':'partial','received':14,'recovered':0,'remaining':6}]*2,receipts)
        self.assertEqual(14,balance(self.rep_id,self.rep)['stock'])
        self.assertEqual(22,balance('all')['available'])
        self.request(endpoint+'/receive',self.rep,{'qty':7},uuid4(),expected=409)
        self.request(endpoint+'/recover',self.accountant,{'qty':2},uuid4(),expected=400)
        self.assertEqual(6,self.request(transfers+'?status=partial',self.rep)[0]['items'][0]['remaining'])
        self.request(endpoint+'/receive',self.rep,{'qty':4},uuid4())
        closed = self.request(endpoint+'/recover',self.accountant,{'qty':2,'note':'رجعت للمخزن'},uuid4())[0]
        self.assertEqual(('closed',18,2,0),tuple(closed[k] for k in ('status','received','recovered','remaining')))
        self.request(endpoint+'/receive',self.rep,{'qty':1},uuid4(),expected=409)
        self.assertEqual(18,balance(self.rep_id,self.rep)['stock'])
        self.assertEqual(10,balance('main')['stock'])
        self.assertEqual({'stock':28,'reserved':0,'available':28},balance('all'))
        self.assertEqual([],self.request(company,self.rep)[0]['stock_custody']['transit'])
        main = self.request(route+'?location=main',self.accountant)[0]
        custody = self.request(route+'?location='+self.rep_id,self.rep)[0]
        self.assertEqual([('opening',28),('transfer_issue',-20),('transfer_recover',2)],
                         [(item['kind'],item['delta']) for item in main['entries']])
        self.assertEqual([('transfer_receive',14),('transfer_receive',4)],
                         [(item['kind'],item['delta']) for item in custody['entries']])
        self.assertEqual((0,0),(main['stock_difference'],custody['stock_difference']))
        self.assertEqual(0,self.request(company+'/stock-reconciliation',self.accountant)[0]['count'])

    def test_stock_custody_reservation_survives_transfer_and_main_count(self):
        company = self.approval
        records = self.records(company, self.owner_b, self.rep_id, stock=12)
        product = records['product']
        transfers = company + '/stock-transfers'
        settings = company + '/stock-transfer-settings'
        ledger = company + '/products/' + product + '/inventory-ledger'
        self.request(settings, self.accountant, {'approval':False}, uuid4(), expected=403)
        self.request(settings, self.owner_b, {'approval':False}, uuid4())
        issue = {'product':product,'rep':self.rep_id,'direction':'issue','qty':8}
        issued = self.request(transfers, self.accountant, issue, uuid4())[0]
        self.assertEqual('in_transit',issued['status'])
        self.request(transfers+'/'+issued['id']+'/receive',self.rep,{'qty':8},uuid4())
        self.assertEqual('stock_short', self.request(transfers, self.accountant, issue, uuid4(), expected=409)[0]['error'])
        queued = self.request(transfers, self.rep, {**issue,'direction':'return','qty':7}, uuid4())[0]
        self.assertEqual('pending', queued['status'])

        workflow = '/master' + company + '/workflow'
        draft = self.request(workflow + '/draft', self.master,
                             {'expected_version':1,'approval':True,'fulfillment':True})[0]
        self.request(workflow + '/publish', self.master, {'draft_id':draft['draft']['id']})
        quote = self.request(company + '/quotations', self.rep, records, uuid4())[0]['id']
        order = self.request(company + '/quotations/' + quote + '/convert', self.rep,
                             {'stock_source':self.rep_id}, uuid4())[0]['order_id']
        sale = company + '/orders/' + order
        self.request(sale + '/approve', self.accountant, {}, uuid4())
        rep_ledger = ledger + '?location=' + self.rep_id
        self.assertEqual({'stock':8,'reserved':2,'available':6},self.request(rep_ledger,self.rep)[0]['current'])
        self.assertEqual(0,self.request(company+'/stock-reconciliation',self.accountant)[0]['count'])
        queued_path = transfers + '/' + queued['id']
        self.assertEqual('stock_short', self.request(queued_path + '/approve', self.accountant, {}, uuid4(),
                                                      expected=409)[0]['error'])
        self.assertEqual('rejected',self.request(queued_path + '/reject', self.accountant, {}, uuid4())[0]['status'])

        counts = company + '/products/' + product + '/inventory-counts'
        snapshot = self.request(counts,self.accountant)[0]['position']
        self.assertEqual((4,0),(snapshot.pop('expected'),snapshot.pop('reserved')))
        count = self.request(counts,self.accountant,{**snapshot,'expected':4,'counted':3,'note':''},uuid4())[0]['id']
        self.request(counts + '/' + count + '/adjust',self.owner_b,{'reason':'فرق عد'},uuid4())
        self.assertEqual(3,self.request(ledger+'?location=main',self.accountant)[0]['closing'])
        self.assertEqual(8,self.request(rep_ledger,self.rep)[0]['current']['stock'])
        self.request(sale + '/cancel', self.owner_b, {}, uuid4())
        self.assertEqual({'stock':8,'reserved':0,'available':8},self.request(rep_ledger,self.rep)[0]['current'])
        self.assertEqual(0,self.request(company+'/stock-reconciliation',self.accountant)[0]['count'])

    def test_delivery_posts_optional_customer_receipt_once_and_rolls_back_on_failure(self):
        company = self.approval
        flow = '/master'+company+'/workflow'
        draft = self.request(flow+'/draft',self.master,{'expected_version':1,'approval':True,'fulfillment':True})[0]
        self.request(flow+'/publish',self.master,{'draft_id':draft['draft']['id']})
        records = self.records(company,self.owner_b,self.rep_id,stock=8)
        account = company+'/customers/'+records['customer']+'/statement'

        def shipped():
            order = self.request(company+'/orders',self.rep,records,uuid4())[0]['id']
            path = company+'/orders/'+order
            self.request(path+'/approve',self.accountant,{},uuid4())
            self.request(path+'/ready',self.owner_b,{},uuid4())
            self.request(path+'/ship',self.owner_b,{},uuid4())
            return order,path+'/deliver'

        order,path = shipped()
        self.request(path,self.accountant,{'receipt_amount':2500},uuid4(),expected=403)
        self.request(path,self.owner_a,{'receipt_amount':2500},uuid4(),expected=404)
        invalid = self.request(path,self.rep,{'receipt_amount':0,'recipient':'شخص'},uuid4(),expected=400)[0]
        self.assertEqual('invalid_amount',invalid['error'])
        self.request(path,self.rep,{'receipt_amount':2500,'customer':records['customer']},uuid4(),expected=400)
        self.request(path,self.rep,{'recipient':None},uuid4(),expected=400)
        self.request(path,self.rep,{'delivery_note':'ن'*251},uuid4(),expected=400)
        state = self.request(company,self.owner_b)[0]
        self.assertEqual(('shipped',8,2),(state['orders'][0]['stage'],state['products'][0]['stock'],state['products'][0]['reserved']))
        self.assertIsNone(state['orders'][0]['delivery_recipient'])
        self.assertEqual([],self.request(account,self.rep)[0]['entries'])
        history = path.removesuffix('/deliver')+'/history'
        self.assertEqual(['order.created','order.approved','order.preparing','order.ready','order.shipped'],
                         [event['action'] for event in self.request(history,self.rep)[0]['events']])

        key = uuid4()
        payment = {'receipt_amount':2500,'recipient':'  عمرو حسن  ','delivery_note':'  الاستلام عند الباب  '}
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.request(path,self.rep,payment,key)[0],range(2)))
        self.assertEqual(results[0],results[1])
        self.assertEqual('delivered',results[0]['stage'])
        self.assertEqual({'recipient':'عمرو حسن','note':'الاستلام عند الباب'},results[0]['delivery'])
        for viewer in (self.rep,self.accountant):
            row = self.request(company,viewer)[0]['orders'][0]
            self.assertEqual(('عمرو حسن','الاستلام عند الباب'),(row['delivery_recipient'],row['delivery_note']))
        self.assertFalse(self.request(self.direct,self.owner_a)[0]['orders'])
        self.assertEqual(7000,results[0]['receipt']['balance'])
        self.assertEqual('idempotency_conflict',self.request(path,self.rep,
            {'receipt_amount':3000},key,expected=409)[0]['error'])
        self.request(path,self.rep,payment,uuid4(),expected=409)
        statement = self.request(account,self.rep)[0]
        self.assertEqual([('invoice',order,9500),('receipt',results[0]['receipt']['id'],7000)],
                         [(entry['kind'],entry['ref'],entry['balance']) for entry in statement['entries']])
        events = self.request(history,self.rep)[0]['events']
        self.assertEqual([
            ('order.created','rep'), ('order.approved','accountant'), ('order.preparing','accountant'),
            ('order.ready','approval'), ('order.shipped','approval'), ('order.delivered','rep'),
            ('invoice.posted','rep'),
        ], [(event['action'],event['actor_email'].split('@')[0]) for event in events])
        for event in events:
            self.assertIsInstance(datetime.fromisoformat(event['created']), datetime)
        self.assertEqual(events,self.request(history,self.accountant)[0]['events'])
        other_rep = self.member(company,self.owner_b,'otherrep','rep')
        self.assertNotEqual(other_rep,self.rep_id)
        self.request(history,self.login('otherrep'),expected=404)
        self.request(history,self.owner_a,expected=404)
        self.request(self.direct+'/orders/'+order+'/history',self.owner_a,expected=404)

        _,owner_path = shipped()
        owner = self.request(owner_path,self.owner_b,{'receipt_amount':11000},uuid4())[0]
        self.assertEqual(5500,owner['receipt']['balance'])
        with closing(core.connect(self.database)) as db:
            self.assertCountEqual([('REP_CUSTODY',2500),('CASH',11000)],
                                  [tuple(row) for row in db.execute("SELECT debit,amount FROM journal WHERE kind='receipt'")])
            self.assertEqual(2,db.execute('SELECT COUNT(*) FROM moves').fetchone()[0])
            self.assertEqual(1,db.execute('SELECT COUNT(*) FROM order_delivery_details').fetchone()[0])

    def test_expected_delivery_date_respects_workflow_permissions_and_order_lifecycle(self):
        company = self.approval
        records = self.records(company,self.owner_b,self.rep_id)
        first,second = '2026-12-01','2026-12-02'
        before = self.request(company+'/orders',self.rep,records,uuid4())[0]['id']
        self.request(company+'/orders',self.rep,{**records,'expected_delivery_on':first},uuid4(),expected=409)
        flow = '/master'+company+'/workflow'
        draft = self.request(flow+'/draft',self.master,{'expected_version':1,'approval':True,'fulfillment':True})[0]
        self.request(flow+'/publish',self.master,{'draft_id':draft['draft']['id']})
        invalid = self.request(company+'/orders',self.rep,{**records,'expected_delivery_on':'2026-02-30'},uuid4(),expected=400)[0]
        self.assertEqual('invalid_order_delivery_date',invalid['error'])
        order = self.request(company+'/orders',self.rep,{**records,'expected_delivery_on':first},uuid4())[0]['id']
        path = company+'/orders/'+order
        schedule = path+'/delivery-schedule'

        def order_row(cookie):
            return next(row for row in self.request(company,cookie)[0]['orders'] if row['id'] == order)

        row = order_row(self.rep)
        self.assertEqual((first,0,1),(row['expected_delivery_on'],row['delivery_schedule_revision'],row['requires_delivery']))
        self.member(company,self.owner_b,'schedule-rep','rep')
        other_rep = self.login('schedule-rep')
        self.assertFalse(self.request(company,other_rep)[0]['orders'])
        change = {'expected_delivery_on':second,'revision':0}
        self.request(schedule,other_rep,change,uuid4(),expected=404)
        self.request(schedule,self.rep,change,uuid4(),expected=403)
        self.request(schedule,self.owner_a,change,uuid4(),expected=404)
        self.request(company+'/orders/'+before+'/delivery-schedule',self.owner_b,change,uuid4(),expected=409)

        quote = self.request(company+'/quotations',self.rep,records,uuid4())[0]['id']
        quote_order = self.request(company+'/quotations/'+quote+'/convert',self.rep,
                                   {'expected_delivery_on':first},uuid4())[0]['order_id']
        quote_row = next(row for row in self.request(company,self.rep)[0]['orders'] if row['id'] == quote_order)
        self.assertEqual(first,quote_row['expected_delivery_on'])
        self.request(company+'/orders/'+quote_order+'/cancel',self.owner_b,{},uuid4())
        self.request(company+'/orders/'+quote_order+'/delivery-schedule',self.owner_b,change,uuid4(),expected=409)

        draft = self.request(flow+'/draft',self.master,{'expected_version':2,'approval':False,'fulfillment':False})[0]
        self.request(flow+'/publish',self.master,{'draft_id':draft['draft']['id']})
        key = uuid4()
        updated = self.request(schedule,self.accountant,change,key)[0]
        self.assertEqual({'id':order,'expected_delivery_on':second,'revision':1},updated)
        self.assertEqual(updated,self.request(schedule,self.accountant,change,key)[0])
        stale = self.request(schedule,self.owner_b,change,uuid4(),expected=409)[0]
        self.assertEqual('order_delivery_schedule_changed',stale['error'])
        self.request(schedule,self.owner_b,{'expected_delivery_on':None,'revision':1},uuid4())
        self.assertIsNone(order_row(self.rep)['expected_delivery_on'])
        self.request(schedule,self.owner_b,{'expected_delivery_on':second,'revision':2},uuid4())
        for action, user in [('approve',self.accountant),('ready',self.owner_b),('ship',self.owner_b),('deliver',self.rep)]:
            self.request(path+'/'+action,user,{},uuid4())
        final = order_row(self.rep)
        self.assertEqual((second,'invoiced','delivered'),(final['expected_delivery_on'],final['status'],final['stage']))
        self.request(schedule,self.owner_b,{'expected_delivery_on':None,'revision':3},uuid4(),expected=409)

    def test_order_history_shows_only_recorded_stages_for_direct_cancelled_or_legacy_orders(self):
        direct_records = self.records(self.direct,self.owner_a)
        direct = self.request(self.direct+'/orders',self.owner_a,direct_records,uuid4())[0]['id']
        direct_history = self.direct+'/orders/'+direct+'/history'
        self.assertEqual(['order.created','invoice.posted'],
                         [entry['action'] for entry in self.request(direct_history,self.owner_a)[0]['events']])
        records = self.records(self.approval,self.owner_b,self.rep_id)
        cancelled = self.request(self.approval+'/orders',self.rep,records,uuid4())[0]['id']
        path = self.approval+'/orders/'+cancelled
        self.request(path+'/cancel',self.owner_b,{},uuid4())
        self.assertEqual(['order.created','order.cancelled'],
                         [entry['action'] for entry in self.request(path+'/history',self.rep)[0]['events']])
        with closing(core.connect(self.database)) as db, core.write(db):
            db.execute('DELETE FROM outbox WHERE id IN (SELECT id FROM audit WHERE subject=?)',(direct,))
            db.execute('DELETE FROM audit WHERE subject=?',(direct,))
        self.assertEqual({'events':[]},self.request(direct_history,self.owner_a)[0])

    def test_fulfillment_reserves_stock_and_posts_only_on_delivery(self):
        endpoint = '/master' + self.approval + '/workflow'
        draft, _ = self.request(endpoint + '/draft', self.master,
                                {'expected_version':1,'approval':True,'fulfillment':True})
        self.request(endpoint + '/publish', self.master, {'draft_id':draft['draft']['id']})
        records = self.records(self.approval, self.owner_b, self.rep_id, stock=4)
        order = self.request(self.approval + '/orders', self.rep, records, uuid4())[0]
        path = self.approval + '/orders/' + order['id']
        self.request(path + '/approve', self.accountant, {}, uuid4())
        product = self.request(self.approval, self.owner_b)[0]['products'][0]
        self.assertEqual((4, 2, 2), (product['stock'], product['reserved'], product['available']))
        account = self.approval + '/customers/' + records['customer']
        self.assertEqual([], self.request(account + '/statement', self.rep)[0]['entries'])
        self.request(path + '/ship', self.owner_b, {}, uuid4(), expected=409)
        self.request(path + '/ready', self.rep, {}, uuid4(), expected=403)
        self.request(path + '/ready', self.owner_b, {}, uuid4())
        self.request(path + '/ship', self.owner_b, {}, uuid4())
        self.request(path + '/cancel', self.owner_b, {}, uuid4(), expected=409)
        key = uuid4()
        posted, _ = self.request(path + '/deliver', self.rep, {}, key)
        self.assertEqual(('invoiced','delivered',2), (posted['status'], posted['stage'], posted['version']))
        self.assertNotIn('delivery',posted)
        self.assertEqual(posted, self.request(path + '/deliver', self.rep, {}, key)[0])
        self.request(account + '/receipts', self.rep, {'amount':9500}, uuid4())
        self.assertEqual(0, self.request(account + '/statement', self.rep)[0]['balance'])
        product = self.request(self.approval, self.owner_b)[0]['products'][0]
        self.assertEqual((2, 0, 2), (product['stock'], product['reserved'], product['available']))
        with closing(core.connect(self.database)) as db:
            self.assertEqual(1, db.execute('SELECT COUNT(*) FROM moves').fetchone()[0])
            self.assertEqual(2, db.execute('SELECT COUNT(*) FROM journal').fetchone()[0])

    def test_restore_and_conflicting_drafts_preserve_old_order_and_reservations(self):
        endpoint = '/master' + self.direct + '/workflow'
        self.request(endpoint, self.owner_a, expected=403)
        first, _ = self.request(endpoint + '/draft', self.master,
                                {'expected_version':1,'approval':False,'fulfillment':False})
        second, _ = self.request(endpoint + '/draft', self.master,
                                 {'expected_version':1,'expected_draft':first['draft']['id'],
                                  'approval':False,'fulfillment':True})
        self.request(endpoint + '/publish', self.master, {'draft_id':first['draft']['id']}, expected=409)
        self.request(endpoint + '/publish', self.master, {'draft_id':second['draft']['id']})
        records = self.records(self.direct, self.owner_a, stock=2)
        order = self.request(self.direct + '/orders', self.owner_a, records, uuid4())[0]
        self.assertEqual('preparing', order['stage'])
        restore, _ = self.request(endpoint + '/draft', self.master, {'expected_version':2,'from_version':1})
        self.assertEqual(1, restore['open_orders'])
        self.assertEqual(0, restore['draft']['fulfillment'])
        published, _ = self.request(endpoint + '/publish', self.master, {'draft_id':restore['draft']['id']})
        self.assertEqual(3, published['version'])
        sold_out, _ = self.request(self.direct + '/orders', self.owner_a, records, uuid4(), expected=409)
        self.assertEqual('stock_short', sold_out['error'])
        self.request(self.direct + '/orders/' + order['id'] + '/cancel', self.owner_a, {}, uuid4())
        fresh, _ = self.request(self.direct + '/orders', self.owner_a, records, uuid4())
        self.assertEqual(('invoiced',3), (fresh['status'],fresh['version']))
        orders = {row['id']:row for row in self.request(self.direct, self.owner_a)[0]['orders']}
        self.assertEqual(('cancelled',2), (orders[order['id']]['stage'],orders[order['id']]['version']))


    def test_session_revocation_and_origin(self):
        self.request('/logout', self.owner_a, {}, headers={'Origin':'https://other.example.test'}, expected=403)
        self.request('/me', self.owner_a)
        self.request('/logout', self.owner_a, {})
        self.request('/me', self.owner_a, expected=401)


class MigrationTests(unittest.TestCase):
    def test_upgrade_preserves_existing_orders_and_reopens_idempotently(self):
        with tempfile.TemporaryDirectory() as path:
            database = Path(path) / 'legacy.sqlite3'
            with closing(core.connect(database)) as db:
                db.executescript(Path(core.__file__).with_name('schema.sql').read_text())
                db.execute('PRAGMA user_version=1')
                db.execute("INSERT INTO users VALUES ('actor','legacy@example.test','unused',0)")
                db.execute("INSERT INTO companies VALUES ('company','Legacy Company')")
                db.execute("INSERT INTO flows(company,version,approval,actor) VALUES ('company',1,1,'actor')")
                db.execute("INSERT INTO customers VALUES ('company','customer','Legacy Customer',NULL)")
                db.execute("INSERT INTO products VALUES ('company','product','Legacy Product',500,10)")
                db.execute("INSERT INTO orders VALUES ('company','order','customer','product','actor',1,2,1000,'waiting')")
                db.commit()
            core.initialize(database)
            core.initialize(database)
            with closing(core.connect(database)) as db:
                self.assertEqual(len(core.MIGRATIONS), db.execute('PRAGMA user_version').fetchone()[0])
                self.assertEqual((1, 1000, 'waiting', None), tuple(db.execute(
                    'SELECT version,total,status,stage FROM orders').fetchone()))
                self.assertEqual((None, 0), tuple(db.execute(
                    'SELECT expected_delivery_on,delivery_schedule_revision FROM orders').fetchone()))
                self.assertEqual((10, 0), tuple(db.execute('SELECT stock,reserved FROM products').fetchone()))
                self.assertEqual([], db.execute('PRAGMA foreign_key_check').fetchall())


    def test_upgrade_020_preserves_legacy_receipt_balances_and_removes_invoice_link(self):
        with tempfile.TemporaryDirectory() as path:
            database = Path(path) / 'legacy.sqlite3'
            with closing(core.connect(database)) as db:
                for migration in ('schema.sql', 'migration_002.sql'):
                    db.executescript(Path(core.__file__).with_name(migration).read_text())
                db.execute('PRAGMA user_version=2')
                db.executescript("""
                    INSERT INTO users VALUES ('actor','legacy@example.test','unused',0);
                    INSERT INTO companies VALUES ('company','Legacy Company');
                    INSERT INTO members VALUES ('company','actor','rep');
                    INSERT INTO flows(company,version,approval,actor) VALUES ('company',1,0,'actor');
                    INSERT INTO customers VALUES ('company','customer','Legacy Customer',NULL);
                    INSERT INTO products(company,id,name,price,stock) VALUES ('company','product','Legacy Product',500,10);
                    INSERT INTO orders VALUES ('company','old-invoice','customer','product','actor',1,2,1000,'paid',NULL);
                    INSERT INTO orders VALUES ('company','new-invoice','customer','product','actor',1,2,1000,'invoiced',NULL);
                    INSERT INTO journal VALUES ('company','invoice','old-invoice','AR','SALES',1000);
                    INSERT INTO receipts VALUES ('company','old-receipt','old-invoice','actor',1000,'2026-11-29 12:00:00');
                    INSERT INTO journal VALUES ('company','receipt','old-receipt','REP_CUSTODY','AR',1000);
                    INSERT INTO journal VALUES ('company','invoice','new-invoice','AR','SALES',1000);
                """)
            core.initialize(database)
            core.initialize(database)
            with closing(core.connect(database)) as db:
                receipt, = db.execute('SELECT * FROM receipts').fetchall()
                self.assertEqual(('old-receipt','customer',1000,'2026-11-29 12:00:00'),
                                 (receipt['id'],receipt['customer'],receipt['amount'],receipt['created']))
                self.assertNotIn('order_id', receipt.keys())
                balances = core.customer_statement(db, 'company', {'id':'actor'}, 'owner', 'customer')
                self.assertEqual([1000,0,1000], [line['balance'] for line in balances['entries']])
                custody, = treasury.balances(db, 'company', 'actor')
                self.assertEqual((1000,0), (custody['custody'],custody['pending']))
                self.assertEqual(['invoiced','invoiced'], [item[0] for item in db.execute('SELECT status FROM orders')])
                self.assertEqual([], db.execute('PRAGMA foreign_key_check').fetchall())


    def test_upgrade_050_keeps_previous_returns_sellable_and_statement_order(self):
        with tempfile.TemporaryDirectory() as path:
            database = Path(path) / 'legacy.sqlite3'
            with closing(core.connect(database)) as db:
                files = ('schema.sql','migration_002.sql','migration_003.sql','migration_004.sql','migration_005.sql')
                for migration in files:
                    db.executescript(Path(core.__file__).with_name(migration).read_text())
                db.executescript("""
                    PRAGMA user_version=5;
                    INSERT INTO users VALUES ('actor','legacy@example.test','unused',0);
                    INSERT INTO companies VALUES ('company','Legacy Company');
                    INSERT INTO flows(company,version,approval,actor) VALUES ('company',1,0,'actor');
                    INSERT INTO customers VALUES ('company','customer','Legacy Customer',NULL);
                    INSERT INTO products(company,id,name,price,stock) VALUES ('company','product','Legacy Product',500,9);
                    INSERT INTO orders VALUES ('company','order','customer','product','actor',1,2,1000,'invoiced',NULL);
                    INSERT INTO sales_returns(company,id,order_id,actor,qty,amount,status,received_at)
                          VALUES ('company','return','order','actor',1,500,'received',CURRENT_TIMESTAMP);
                    INSERT INTO journal VALUES ('company','invoice','order','AR','SALES',1000);
                    INSERT INTO journal VALUES ('company','sale_return','return','SALES_RETURNS','AR',500);
                """)
            core.initialize(database)
            with closing(core.connect(database)) as db:
                self.assertEqual(1, db.execute('SELECT sellable_qty FROM sales_returns').fetchone()[0])
                self.assertEqual(9, db.execute('SELECT stock FROM products').fetchone()[0])
                statement = core.customer_statement(db, 'company', {'id':'actor'}, 'owner', 'customer')
                self.assertEqual([1000,500], [line['balance'] for line in statement['entries']])
                self.assertEqual([], db.execute('PRAGMA foreign_key_check').fetchall())


if __name__ == '__main__':
    unittest.main()
