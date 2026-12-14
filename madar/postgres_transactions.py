"""Checkpoint 05: isolated PostgreSQL sales, fulfillment and receipt rehearsal.

No production/HTTP routing. Use a disposable migration-033 schema and test DSN.
Conservative table locks preserve pilot source_sequence allocation and the stock
view while porting the existing engines. They are not the final scaling strategy.
"""
import json
import os
from contextlib import closing
from functools import partial
from madar import core, fieldwork, master_access, postgres_commercial, postgres_quotations, postgres_storage as pg, postgres_write, quotations, sales_returns, treasury

# Include stock ledger inputs, commercial settings, permissions, and journal.
# A single fixed lock order for this adapter; legacy pilot writers may deadlock,
# in which case PostgreSQL aborts one transaction, not a partial sale.
LOCK_TABLES = (
    'access_releases','automation_rules','automation_runs', 'cash_count_reviews', 'cash_counts', 'cash_handovers', 'commercial_customers', 'commercial_policies',
    'commercial_products', 'company_account_names', 'customer_contacts', 'customers', 'expense_categories', 'expenses', 'financial_allocations', 'financial_wallets', 'flows', 'inventory_count_reviews',
    'inventory_counts', 'inventory_openings', 'journal', 'members', 'moves',
    'order_delivery_details', 'order_reference_costs', 'order_sales_teams', 'orders', 'posting_period_locks', 'product_categories', 'product_reference_costs',
    'product_settings', 'products', 'purchase_document_lines', 'purchase_documents', 'purchase_order_receipts', 'purchase_orders', 'quotations', 'receipts',
    'sales_document_lines', 'sales_documents', 'sales_returns', 'sales_team_members',
    'stock_custody', 'stock_dispatch_incidents', 'stock_dispatch_movements',
    'stock_dispatches', 'stock_transfer_settings', 'stock_transfers', 'supplier_invoice_receipts', 'supplier_invoices', 'supplier_payments', 'supplier_receipts', 'supplier_refunds', 'supplier_returns', 'suppliers', 'unbilled_supplier_returns', 'workspace_releases',
    'weekly_plans','plan_items','visits','followup_policies','customer_followups','visit_location_policies','customer_visit_sites','visit_location_checks',
    'field_performance_policies','field_territories','field_target_defaults','field_target_overrides','field_prospects','customer_tracking_sites','location_policies','location_devices','tracking_sessions','location_events',
)


def _test_scope(dsn, schema):
    if (os.environ.get('MADAR_ENV') != 'test' or not dsn or
            dsn != os.environ.get('MADAR_TEST_POSTGRES_DSN') or
            not isinstance(schema, str) or not schema.startswith(('madar_pilot_c04_', 'madar_pilot_c05_', 'madar_pilot_c06_', 'madar_pilot_c07_', 'madar_pilot_c14_'))):
        raise RuntimeError('PostgreSQL transactions require an explicitly isolated test database and schema.')


def _lock_runtime(db, schema):
    version = 35 if schema.startswith(('madar_pilot_c07_', 'madar_pilot_c14_')) else 34 if schema.startswith('madar_pilot_c06_') else 33
    if schema.startswith('madar_pilot_c14_') and pg.opening_balances_available(db): version=36
    if schema.startswith('madar_pilot_c14_') and pg.commerce_identity_available(db): version=37
    if schema.startswith('madar_pilot_c14_') and pg.affiliate_finance_available(db): version=38
    if schema.startswith('madar_pilot_c14_') and pg.affiliate_automation_available(db): version=39
    if schema.startswith('madar_pilot_c14_') and pg.native_push_available(db): version=40
    if schema.startswith('madar_pilot_c14_') and pg.public_intents_available(db): version=41
    if [r['version'] for r in pg.rows(db, 'SELECT version FROM storage_migrations ORDER BY version')] != list(range(1,version+1)):
        raise RuntimeError(f'Isolated transaction runtime requires migration {version:03d}.')
    db.execute('LOCK TABLE '+','.join(runtime_lock_tables(version))+' IN SHARE ROW EXCLUSIVE MODE')


def runtime_lock_tables(version):
    tables = LOCK_TABLES + (('online_offers','online_orders','online_products') if version >= 34 else ())
    if version >= 35:
        tables += ('affiliate_attributions','affiliate_order_receipts','affiliate_partners','affiliate_payout_requests','customer_refunds')
    if version>=36: tables+= ('customer_opening_entries',)
    if version>=37: tables+= ('commerce_store_policies','commerce_identities',)
    if version>=38: tables+= ('affiliate_finance_policies','affiliate_financial_entries',)
    return tables


def effective_access(db, company, actor, role):
    release = pg.one(db, '''SELECT version,config FROM access_releases
                            WHERE company=%s ORDER BY version DESC LIMIT 1''',company)
    if release:
        release['config'] = json.loads(release['config'])
    else:
        release = {'version':0,'config':master_access.defaults()}
    return master_access.effective_release(release,actor,role)


def _run(dsn, schema, company, actor, key, route, data, operation, *, customer_lookup=None,
         roles=('owner', 'accountant', 'rep')):
    _test_scope(dsn, schema)
    with closing(pg.connect(dsn, schema)) as db, pg.write(db):
        _lock_runtime(db, schema)
        return authorized_command(db, company, actor, key, route, data, operation,
                                  customer_lookup=customer_lookup, roles=roles)


def authorized_command(db, company, actor, key, route, data, operation, *,
                       customer_lookup=None, roles=('owner', 'accountant', 'rep')):
    role = postgres_write._require_member(db, company, actor, *roles)
    master_access.require_command(effective_access(db,company,actor,role),route,data)
    customer = customer_lookup(db, company) if customer_lookup else core.field(data,'customer')
    record = pg.one(db,'SELECT rep FROM customers WHERE company=%s AND id=%s',company,customer)
    if record is None or (role=='rep' and record['rep']!=actor):
        raise core.Problem(404,'customer_not_found')
    return core.command(db,company,{'id':actor},key,route,data,
                        lambda: operation(db,company,actor,role,customer,data),backend=pg)


def create_direct_sale(dsn, schema, company, actor, key, data):
    if not isinstance(data,dict) or set(data)-{'customer','lines','document_discount','receipt_amount','stock_source'}:
        raise core.Problem(400,'invalid_sales_batch')
    if data.get('stock_source','main')!='main':
        raise core.Problem(409,'postgres_write_scope')
    return _run(dsn,schema,company,actor,key,'/sales-documents/orders',data,_sale)


def receive_customer(dsn, schema, company, actor, key, data):
    if not isinstance(data,dict) or set(data)!={'customer','amount'}:
        raise core.Problem(400,'invalid_receipt_fields')
    return _run(dsn,schema,company,actor,key,'/customers/receipts',data,receipt_operation)


def receive_for_customer(dsn, schema, company, actor, customer, key, data):
    core.receipt_amount(data)
    return _run(dsn,schema,company,actor,key,f'/customers/{customer}/receipts',data,receipt_operation,
                customer_lookup=lambda db,c:customer)


def receipt_operation(db,company,actor,role,customer,data,*,sequences=None):
    amount=core.receipt_amount({'amount':data['amount']})
    return postgres_write._post_receipt(db,company,actor,customer,amount,
                                       'REP_CUSTODY' if role=='rep' else 'CASH',sequences=sequences)


def _sale_receipt(db, company, actor, role, customer, amount, *, scoped):
    sequences = pg.one(db,'SELECT * FROM receipt_write_sequences(%s)',company) if scoped else None
    return receipt_operation(db,company,actor,role,customer,{'amount':amount},sequences=sequences)


def _new_document(db, company, actor, customer, kind, source_quote=None):
    ident = core.identifier()
    number = pg.one(db, """
        SELECT COALESCE(MAX(number),0)+1 AS n FROM sales_documents WHERE company=%s AND kind=%s
    """, company, kind)['n']
    db.execute("""
        INSERT INTO sales_documents(company,id,kind,number,customer,actor,source_quote)
        VALUES (%s,%s,%s,%s,%s,%s,%s)
    """, (company, ident, kind, number, customer, actor, source_quote))
    return ident, number


def _document_line(db, company, document, position, line, *, order=None, quote=None):
    db.execute("""
        INSERT INTO sales_document_lines(company,document,position,order_id,quote_id,list_price,
            discount_per_unit,sale_unit,pack_size,paid_qty,bonus_qty,allocated_discount,price_tier)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (company, document, position, order, quote, line['list_price'], line['discount_per_unit'],
          line['unit'], line['pack_size'], line['paid_qty'], line['bonus_qty'],
          line['allocated_discount'], line['price_tier']))


def validate_quote_document(data):
    if not isinstance(data, dict) or set(data)-{'customer','lines','document_discount','valid_until'}:
        raise core.Problem(400, 'invalid_sales_batch')


def create_quote_document(dsn, schema, company, actor, key, data):
    validate_quote_document(data)
    return _run(dsn, schema, company, actor, key, '/sales-documents/quotations', data, _quote)


def _quote(db, company, actor, role, customer, data):
    today = fieldwork.today()
    valid_until = quotations.valid_until(data.get('valid_until'), today)
    lines = postgres_commercial._calculate_locked(db, company, actor, customer, data.get('lines'),
                                                   data.get('document_discount', 0))
    document, _ = _new_document(db, company, actor, customer, 'quotations')
    number = pg.one(db, 'SELECT COALESCE(MAX(number),0) AS n FROM quotations WHERE company=%s', company)['n']
    for position, line in enumerate(lines, 1):
        quote = core.identifier()
        db.execute("""
            INSERT INTO quotations(company,id,number,customer,product,actor,qty,unit_price,
                issued_date,valid_until,status,commercial_total)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'issued',%s)
        """, (company, quote, number+position, customer, line['product'], actor, line['qty'],
              line['list_price']-line['discount_per_unit'], today, valid_until, line['total']))
        _document_line(db, company, document, position, line, quote=quote)
        core.audit(db, company, actor, 'quotation.created', quote, {'customer':customer}, backend=pg)
    core.audit(db, company, actor, 'sales_document.created', document, backend=pg)
    return postgres_quotations.read_document(db, company, document, actor if role == 'rep' else None)


def advance_quote_line(dsn, schema, company, actor, quote, key, action, data):
    return run_quote_line(partial(_run,dsn,schema),company,actor,quote,key,action,data)


def run_quote_line(run, company, actor, quote, key, action, data, *, scoped=False):
    if action not in ('convert', 'void') or not isinstance(data, dict) or set(data)-({'stock_source','expected_delivery_on'} if action == 'convert' else set()):
        raise core.Problem(400, 'invalid_quotation_fields')

    def lookup(db, company):
        row = pg.one(db, """
            SELECT d.id,d.customer FROM sales_document_lines l
            JOIN sales_documents d ON d.company=l.company AND d.id=l.document
            WHERE l.company=%s AND l.quote_id=%s AND d.kind='quotations'
        """, company, quote)
        if row is None:
            raise core.Problem(404, 'quotation_not_found')
        return row

    def operation(db, company, actor, role, customer, fields):
        record = lookup(db, company)
        return _advance_quote(db, company, actor, role, record['id'], action, fields, scoped=scoped)

    return run(company, actor, key, f'/quotations/{quote}/{action}', data, operation,
                customer_lookup=lambda db,c:lookup(db,c)['customer'])


def _advance_quote(db, company, actor, role, document, action, data, *, scoped=False):
    rep = actor if role == 'rep' else None
    quote = postgres_quotations.read_document(db, company, document, rep)
    if action == 'convert' and any(line['status'] == 'expired' for line in quote['lines']):
        raise core.Problem(409, 'quotation_expired')
    allowed = ('issued',) if action == 'convert' else ('issued', 'expired')
    if any(line['status'] not in allowed for line in quote['lines']):
        raise core.Problem(409, 'quotation_closed')

    order = None
    if action == 'convert':
        for line in quote['lines']:
            postgres_commercial.sale_product(db, company, line['product'])
        order = _sale(db, company, actor, role, quote['customer'], data, lifecycle=True,
                      priced_lines=quote['lines'], source_quote=document, scoped=scoped)
    status = 'converted' if order else 'void'
    for index, line in enumerate(quote['lines']):
        order_id = order['lines'][index]['id'] if order else None
        db.execute('UPDATE quotations SET status=%s,order_id=%s WHERE company=%s AND id=%s',
                   (status, order_id, company, line['id']))
        core.audit(db, company, actor, 'quotation.'+status, line['id'],
                   {'quotation':line['id'],'order':order_id}, backend=pg)
    return order if order else postgres_quotations.read_document(db, company, document, rep)


def _sale_sequence(db, company, relation, scoped):
    if scoped:
        return pg.one(db,'SELECT staff_sale_sequence(%s,%s) AS sequence',company,relation)['sequence']
    return None


def _sale(db,company,actor,role,customer,data,*,lifecycle=False,priced_lines=None,source_quote=None,scoped=False,public_checkout=False):
    flow=pg.one(db,'SELECT version,approval,fulfillment FROM flows WHERE company=%s ORDER BY version DESC LIMIT 1',company)
    if flow is None or (not lifecycle and (flow['approval'] or flow['fulfillment'])):
        raise core.Problem(409,'postgres_write_scope')
    source = data.get('stock_source','main')
    rep = None
    if source != 'main':
        if (not isinstance(source,str) or (role=='rep' and source!=actor) or not pg.one(
                db,"SELECT 1 FROM members WHERE company=%s AND user_id=%s AND role='rep'",company,source)):
            raise core.Problem(404,'stock_location_not_found')
        rep = source
    lines=priced_lines if priced_lines is not None else postgres_commercial._calculate_locked(db,company,actor,customer,data.get('lines'),data.get('document_discount',0))
    expected=core.delivery_date(data.get('expected_delivery_on'))
    if expected is not None and not flow['fulfillment']:
        raise core.Problem(409,'order_delivery_unavailable')
    if 'receipt_amount' in data:
        if flow['approval'] or flow['fulfillment']:
            raise core.Problem(409,'sales_receipt_requires_invoice')
        core.receipt_amount({'amount':data['receipt_amount']})
    ident, number = _new_document(db, company, actor, customer, 'orders', source_quote)
    results=[]
    for pos,line in enumerate(lines,1):
        child=core.identifier(); product=line['product']; qty=line['qty']
        db.execute('''INSERT INTO orders(company,id,customer,product,actor,version,qty,total,status,stock_rep,expected_delivery_on,delivery_schedule_revision,source_sequence)
                      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'waiting',%s,%s,0,
                              COALESCE(%s::bigint,(SELECT COALESCE(MAX(source_sequence),0)+1 FROM orders)))''',
                   (company,child,customer,product,actor,flow['version'],qty,line['total'],rep,expected,
                    _sale_sequence(db,company,'orders',scoped)))
        db.execute('''INSERT INTO order_sales_teams(company,order_id,team)
                      SELECT c.company,%s,t.team FROM customers c JOIN sales_team_members t ON t.company=c.company AND t.rep=c.rep
                      WHERE c.company=%s AND c.id=%s''',(child,company,customer))
        core.audit(db,company,actor,'order.created',child,{'order':child},backend=pg)
        order={'id':child,'product':product,'qty':qty,'total':line['total'],'stock_rep':rep}
        state='waiting'
        if not flow['approval']:
            state=_start(db,company,actor,order,flow['fulfillment'],scoped=scoped,public_checkout=public_checkout)
        _document_line(db, company, ident, pos, line, order=child)
        results.append({**line,'id':child,'status':state})
    receipt=None
    if 'receipt_amount' in data:
        receipt = _sale_receipt(db,company,actor,role,customer,data['receipt_amount'],scoped=scoped)
        db.execute('UPDATE sales_documents SET receipt_id=%s WHERE company=%s AND id=%s',(receipt['id'],company,ident))
    core.audit(db,company,actor,'sales_document.created',ident,{'document':ident},backend=pg)
    return {'id':ident,'number':number,'customer':customer,'status':results[0]['status'],'lines':results,
            'total':sum(l['total'] for l in lines),'receipt':receipt}


def _position(db,company,product,*,scoped=False):
    if scoped:
        position = pg.one(db,'SELECT * FROM staff_sale_stock(%s,%s)',company,product)
    else:
        position=pg.one(db,'''SELECT p.stock,p.reserved,s.stock AS ledger_stock,s.reserved AS ledger_reserved,
                                m.stock AS main_stock,m.reserved AS main_reserved
                         FROM products p JOIN sales_stock_check s ON s.company=p.company AND s.id=p.id
                         JOIN sales_main_stock_check m ON m.company=p.company AND m.id=p.id
                         WHERE p.company=%s AND p.id=%s''',company,product)
    if (position is None or position['stock']!=position['ledger_stock'] or
            position['reserved']!=position['ledger_reserved'] or
            not 0<=position['main_reserved']<=position['main_stock']):
        raise core.Problem(409,'postgres_stock_reconciliation_required')
    return position


# Reconcile every custody position for this product, including absent zero rows.
CUSTODY_MATCH = """
    SELECT NOT EXISTS (
        SELECT 1 FROM {schema}stock_custody actual
        FULL JOIN {schema}sales_stock_custody_check ledger USING (company,product,rep)
        WHERE COALESCE(actual.company,ledger.company)={company}
          AND COALESCE(actual.product,ledger.product)={product}
          AND (COALESCE(actual.stock,0)<>COALESCE(ledger.stock,0)
            OR COALESCE(actual.reserved,0)<>COALESCE(ledger.reserved,0)
            OR COALESCE(ledger.reserved,0)<0
            OR COALESCE(ledger.reserved,0)>COALESCE(ledger.stock,0))
    ) AS matches
"""


def _reconciled_position(db,company,product,*,scoped):
    position = _position(db,company,product,scoped=scoped)
    if scoped:
        match = pg.one(db,'SELECT staff_return_custody_matches(%s,%s) AS matches',company,product)
    else:
        match = pg.one(db,CUSTODY_MATCH.format(schema='',company='%s',product='%s'),company,product)
    if not match['matches']:
        raise core.Problem(409,'postgres_stock_reconciliation_required')
    return position


def _sale_location_balance(db,company,order,*,scoped):
    product, rep = order['product'], order.get('stock_rep')
    position = _reconciled_position(db,company,product,scoped=scoped)
    if rep is None:
        return {'stock':position['main_stock'],'reserved':position['main_reserved']}
    return pg.one(db,'''SELECT stock,reserved FROM stock_custody
                        WHERE company=%s AND product=%s AND rep=%s''',company,product,rep) or {'stock':0,'reserved':0}


def _change_sale_stock(db,company,order,stock_delta,reserved_delta):
    product, rep = order['product'], order.get('stock_rep')
    if rep is not None:
        changed = db.execute('''UPDATE stock_custody SET stock=stock+%s,reserved=reserved+%s
                                WHERE company=%s AND product=%s AND rep=%s
                                  AND reserved+%s>=0 AND stock+%s>=reserved+%s''',
                             (stock_delta,reserved_delta,company,product,rep,reserved_delta,stock_delta,reserved_delta))
        if changed.rowcount!=1:
            raise core.Problem(409,'stock_short')
    changed = db.execute('''UPDATE products SET stock=stock+%s,reserved=reserved+%s
                            WHERE company=%s AND id=%s AND reserved+%s>=0 AND stock+%s>=reserved+%s''',
                         (stock_delta,reserved_delta,company,product,reserved_delta,stock_delta,reserved_delta))
    if changed.rowcount!=1:
        raise core.Problem(409,'stock_short')


def _stage(db,company,actor,order,stage):
    db.execute('UPDATE orders SET stage=%s WHERE company=%s AND id=%s',(stage,company,order['id']))
    core.audit(db,company,actor,'order.'+stage,order['id'],{'order':order['id']},backend=pg)


def _invoice(db,company,actor,order,*,reserved=False,scoped=False):
    qty=order['qty']; product=order['product']; child=order['id']
    position=_sale_location_balance(db,company,order,scoped=scoped)
    available=position['reserved'] if reserved else position['stock']-position['reserved']
    if available<qty:
        raise core.Problem(409,'stock_short')
    release=qty if reserved else 0
    _change_sale_stock(db,company,order,-qty,-release)
    db.execute('''INSERT INTO moves(company,order_id,qty,source_sequence)
                  VALUES (%s,%s,%s,COALESCE(%s::bigint,(SELECT COALESCE(MAX(source_sequence),0)+1 FROM moves)))''',
               (company,child,-qty,_sale_sequence(db,company,'moves',scoped)))
    postgres_write._post_journal(db,company,'invoice',child,'AR','SALES',order['total'],
                                 sequence=_sale_sequence(db,company,'journal',scoped))
    db.execute('''INSERT INTO order_reference_costs(company,order_id,unit_cost)
                  SELECT company,%s,unit_cost FROM product_reference_costs WHERE company=%s AND product=%s AND unit_cost IS NOT NULL''',
               (child,company,product))
    db.execute("UPDATE orders SET status='invoiced' WHERE company=%s AND id=%s",(company,child))
    _reconciled_position(db,company,product,scoped=scoped)
    core.audit(db,company,actor,'invoice.posted',child,{'order':child},backend=pg)


def _start(db,company,actor,order,fulfillment,*,scoped=False,public_checkout=False):
    if not fulfillment:
        if public_checkout:raise core.Problem(409,'online_fulfillment_policy_unsupported')
        _invoice(db,company,actor,order,scoped=scoped)
        return 'invoiced'
    qty=order['qty']; product=order['product']; position=_sale_location_balance(db,company,order,scoped=scoped)
    if position['stock']-position['reserved']<qty:
        raise core.Problem(409,'stock_short')
    if public_checkout:
        if not pg.one(db,'SELECT * FROM public_exec_reserve(%s,%s)',company,order['id'])['applied']:
            raise core.Problem(409,'stock_short')
        core.audit(db,company,actor,'order.preparing',order['id'],{'order':order['id']},backend=pg)
    else:
        _change_sale_stock(db,company,order,0,qty)
        _stage(db,company,actor,order,'preparing')
    _reconciled_position(db,company,product,scoped=scoped)
    return 'preparing'


def validate_order_document(data):
    if not isinstance(data,dict) or set(data)-{'customer','lines','document_discount','receipt_amount','stock_source','expected_delivery_on'}:
        raise core.Problem(400,'invalid_sales_batch')


def create_order_document(dsn,schema,company,actor,key,data):
    """Internal staff order on an isolated PostgreSQL schema."""
    validate_order_document(data)
    return _run(dsn,schema,company,actor,key,'/sales-documents/orders',data,
                lambda db,c,a,r,u,d:_sale(db,c,a,r,u,d,lifecycle=True))


def _document_customer(db,company,document):
    record=pg.one(db,"SELECT customer FROM sales_documents WHERE company=%s AND id=%s AND kind='orders'",company,document)
    if record is None:
        raise core.Problem(404,'sales_document_not_found')
    return record['customer']


def _delivery_fields(data):
    if not isinstance(data,dict) or set(data)-{'recipient','delivery_note','receipt_amount'}:
        raise core.Problem(400,'invalid_delivery_fields')
    recipient=data.get('recipient',''); note=data.get('delivery_note','')
    if not isinstance(recipient,str) or not isinstance(note,str):
        raise core.Problem(400,'invalid_delivery_fields')
    recipient=recipient.strip(); note=note.strip()
    if len(recipient)>120 or len(note)>250:
        raise core.Problem(400,'invalid_delivery_fields')
    if 'receipt_amount' in data:
        core.receipt_amount({'amount':data['receipt_amount']})
    return recipient,note


ORDER_ACTION_ROLES = {'approve':('owner','accountant'),'cancel':('owner',),
                      **{action:roles for action,(_,roles) in core.FULFILLMENT.items()}}


def _order_action_roles(action, data):
    if action not in ORDER_ACTION_ROLES or not isinstance(data,dict) or (action!='deliver' and data):
        raise core.Problem(400,'invalid_sales_action')
    return ORDER_ACTION_ROLES[action]


def advance_order_document(dsn,schema,company,actor,document,key,action,data):
    roles = _order_action_roles(action, data)
    return _run(dsn,schema,company,actor,key,f'/sales-documents/{document}/{action}',data,
                lambda db,c,a,r,u,d:_advance(db,c,a,r,u,document,action,d),
                customer_lookup=lambda db,c:_document_customer(db,c,document),roles=roles)


def advance_order_line(dsn, schema, company, actor, order, key, action, data):
    roles = _order_action_roles(action, data)

    def advance(db, company, actor, role, customer, data):
        line = pg.one(db, 'SELECT document FROM sales_document_lines WHERE company=%s AND order_id=%s',
                      company, order)
        if line is None:
            raise core.Problem(409, 'postgres_write_scope')
        return _advance(db, company, actor, role, customer, line['document'], action, data)

    return _run(dsn,schema,company,actor,key,f'/orders/{order}/{action}',data,advance,
                customer_lookup=lambda db,c:_order_customer(db,c,order),roles=roles)


def _advance(db,company,actor,role,customer,document,action,data,*,scoped=False):
    recipient,note=_delivery_fields(data) if action=='deliver' else ('','')
    orders=pg.rows(db,'''SELECT o.id,o.customer,o.product,o.qty,o.total,o.status,o.stage,o.stock_rep,f.approval,f.fulfillment
                         FROM sales_document_lines l JOIN orders o ON o.company=l.company AND o.id=l.order_id
                         JOIN flows f ON f.company=o.company AND f.version=o.version
                         WHERE l.company=%s AND l.document=%s ORDER BY l.position''',company,document)
    if not orders:
        raise core.Problem(409,'invalid_sales_batch')
    states=[]
    for order in orders:
        if order['customer']!=customer:
            raise core.Problem(409,'postgres_write_scope')
        if action=='approve':
            if order['status']!='waiting' or order['stage'] is not None or not order['approval']:
                raise core.Problem(409,'order_not_waiting')
            state=_start(db,company,actor,order,order['fulfillment'],scoped=scoped)
            core.audit(db,company,actor,'order.approved',order['id'],backend=pg)
        elif action=='cancel':
            if order['status']!='waiting' or order['stage'] not in (None,'preparing','ready'):
                raise core.Problem(409,'invalid_stage')
            if order['stage'] is not None:
                position=_sale_location_balance(db,company,order,scoped=scoped); qty=order['qty']
                if position['reserved']<qty:
                    raise core.Problem(409,'postgres_stock_reconciliation_required')
                _change_sale_stock(db,company,order,0,-qty)
            _stage(db,company,actor,order,'cancelled'); state='cancelled'
            _reconciled_position(db,company,order['product'],scoped=scoped)
        else:
            before,_=core.FULFILLMENT[action]
            if order['status']!='waiting' or order['stage']!=before or not order['fulfillment']:
                raise core.Problem(409,'invalid_stage')
            if action=='deliver':
                _invoice(db,company,actor,order,reserved=True,scoped=scoped)
                if recipient or note:
                    db.execute('INSERT INTO order_delivery_details(company,order_id,recipient,note) VALUES (%s,%s,%s,%s)',(company,order['id'],recipient,note))
            _stage(db,company,actor,order,core.NEXT_STAGE[action]); state='invoiced' if action=='deliver' else core.NEXT_STAGE[action]
        states.append({'id':order['id'],'status':state})
    receipt=None
    if action=='deliver' and 'receipt_amount' in data:
        receipt = _sale_receipt(db,company,actor,role,customer,data['receipt_amount'],scoped=scoped)
        db.execute('UPDATE sales_documents SET receipt_id=%s WHERE company=%s AND id=%s',(receipt['id'],company,document))
    core.audit(db,company,actor,'sales_document.'+action,document,{'document':document},backend=pg)
    if action in ('deliver','cancel'):
        _affiliate_changed(db,company,actor,document,scoped=scoped)
    return {'id':document,'status':states[0]['status'] if all(i['status']==states[0]['status'] for i in states) else 'mixed','lines':states,'receipt':receipt}


def _order_customer(db,company,order):
    record=pg.one(db,'SELECT customer FROM orders WHERE company=%s AND id=%s',company,order)
    if record is None:
        raise core.Problem(404,'order_not_found')
    return record['customer']


def request_order_return(dsn,schema,company,actor,order,key,data):
    return run_order_return(partial(_run,dsn,schema),company,actor,order,key,data)


def run_order_return(run,company,actor,order,key,data,*,scoped=False):
    if not isinstance(data,dict) or set(data)!={'qty'}:
        raise core.Problem(400,'invalid_return_fields')
    def operation(db,c,a,r,u,d):
        sale=pg.one(db,'SELECT id,qty,total,status,stock_rep FROM orders WHERE company=%s AND id=%s',c,order)
        line=pg.one(db,'SELECT paid_qty FROM sales_document_lines WHERE company=%s AND order_id=%s',c,order)
        return postgres_write._record_return_request(db,c,a,sale,d,commercial=bool(line and line['paid_qty'] is not None),
                                                     sequence=_sale_sequence(db,c,'sales_returns',scoped))
    return run(company,actor,key,f'/orders/{order}/returns',data,operation,
                customer_lookup=lambda db,c:_order_customer(db,c,order))


def advance_order_return(dsn,schema,company,actor,reference,key,action,data):
    return run_return_transition(partial(_run,dsn,schema),company,actor,reference,key,action,data)


def run_return_transition(run,company,actor,reference,key,action,data,*,scoped=False):
    if action not in sales_returns.TRANSITIONS or not isinstance(data,dict):
        raise core.Problem(400,'invalid_return_action')
    def customer_lookup(db,c):
        record=pg.one(db,'''SELECT o.customer FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
                            WHERE r.company=%s AND r.id=%s''',c,reference)
        if record is None:
            raise core.Problem(404,'return_not_found')
        return record['customer']
    def operation(db,c,a,r,u,d):
        record=pg.one(db,'''SELECT r.order_id,r.status,r.qty,r.amount,o.product,o.stock_rep
                            FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
                            WHERE r.company=%s AND r.id=%s''',c,reference)
        custody = record['stock_rep'] is not None
        if action=='receive':
            _reconciled_position(db,c,record['product'],scoped=scoped)
        sequence = _sale_sequence(db,c,'journal',scoped) if action=='receive' else None
        result=postgres_write._record_return_transition(db,c,a,reference,record,action,d,custody=custody,
                                                        journal_sequence=sequence)
        if action=='receive':
            _reconciled_position(db,c,record['product'],scoped=scoped)
            line=pg.one(db,'SELECT document FROM sales_document_lines WHERE company=%s AND order_id=%s',c,record['order_id'])
            if line:
                _affiliate_changed(db,c,a,line['document'],scoped=scoped)
        return result
    return run(company,actor,key,f'/returns/{reference}/{action}',data,operation,
                customer_lookup=customer_lookup,roles=('owner','accountant'))


def refund_customer(dsn,schema,company,actor,customer,key,data):
    return run_customer_refund(partial(_run,dsn,schema),company,actor,customer,key,data)


def run_customer_refund(run,company,actor,customer,key,data,*,scoped=False):
    if not isinstance(data,dict):
        raise core.Problem(400,'invalid_refund_fields')
    amount, reason = treasury.refund_details(data)

    def operation(db,c,a,r,u,d):
        sequences = tuple(_sale_sequence(db,c,relation,True) for relation in ('customer_refunds','journal')) if scoped else None
        return postgres_write._post_refund(db,c,a,u,amount,reason,sequences=sequences,wallet_guard=True)

    return run(company,actor,key,f'/customers/{customer}/refunds',data,operation,
               customer_lookup=lambda db,c:customer,roles=('owner','accountant'))


def _affiliate_changed(db,company,actor,document,*,scoped=False):
    # No lookup of c07-only tables in historical schemas.
    if scoped or pg.one(db,'SELECT version FROM storage_migrations WHERE version=35'):
        from madar.postgres_affiliate import changed
        changed(db,company,actor,document)
