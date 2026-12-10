"""Synthetic main-warehouse sales, receipts, returns, refunds, cash custody, expenses and supplier operations pilot."""

import argparse
import json
import os
from collections import defaultdict
from dataclasses import replace
from graphlib import CycleError, TopologicalSorter

from madar import operational_preflight, postgres_branding, postgres_migration as migration, postgres_cash_periods, postgres_contacts, postgres_custody_sales, postgres_finance_reports, postgres_followups, postgres_inventory_counts, postgres_location, postgres_notification_reads, postgres_product_catalog, postgres_push_history, postgres_purchase_orders, postgres_quotations, postgres_stock_custody, postgres_stock_dispatch, postgres_teams, postgres_workflow, storage


T = migration.Table
SALES_TABLES = (
    *migration.TABLES,
    T('members', ('company','user_id','role'), ('company','user_id')),
    T('flows', ('company','version','approval','actor','created','fulfillment'), ('company','version'),
      integers=('version','approval','fulfillment'), timestamps=('created',)),
    T('customers', ('company','id','name','rep'), ('company','id'), nullable=('rep',)),
    T('products', ('company','id','name','price','stock','reserved'), ('company','id'),
      integers=('price','stock','reserved')),
    T('inventory_openings', ('company','product','quantity'), ('company','product'), integers=('quantity',)),
    T('product_reference_costs', ('company','product','unit_cost','revision'), ('company','product'),
      integers=('unit_cost','revision'), nullable=('unit_cost',)),
    T('orders', ('company','id','customer','product','actor','version','qty','total','status','stage','stock_rep',
                 'expected_delivery_on','delivery_schedule_revision','source_sequence'), ('company','id'),
      integers=('version','qty','total','delivery_schedule_revision','source_sequence'),
      nullable=('stage','stock_rep','expected_delivery_on'), dates=('expected_delivery_on',), source_rowid=True),
    T('order_reference_costs', ('company','order_id','unit_cost'), ('company','order_id'), integers=('unit_cost',)),
    T('order_delivery_details', ('company','order_id','recipient','note'), ('company','order_id')),
    T('moves', ('company','order_id','qty','source_sequence'), ('company','order_id'),
      integers=('qty','source_sequence'), source_rowid=True),
    T('receipts', ('company','id','customer','actor','amount','created','source_sequence'), ('company','id'),
      integers=('amount','source_sequence'), timestamps=('created',), source_rowid=True),
    T('operating_accounts', ('code','standard_name','category','normal_side','display_order'), ('code',),
      integers=('display_order',)),
    T('journal', ('company','kind','ref','debit','credit','amount','posted_at','source_sequence'), ('company','kind','ref'),
      integers=('amount','source_sequence'), timestamps=('posted_at',), nullable=('posted_at',), source_rowid=True),
)
RETURN_TABLE = T(
    'sales_returns',
    ('company','id','order_id','actor','qty','amount','status','created','received_at',
     'sellable_qty','stock_rep','source_sequence'),
    ('company','id'),
    integers=('qty','amount','sellable_qty','source_sequence'),
    timestamps=('created','received_at'), nullable=('stock_rep',), source_rowid=True,
)
SALES_RETURN_TABLES = (*SALES_TABLES[:-1], RETURN_TABLE, SALES_TABLES[-1])
REFUND_TABLE = T(
    'customer_refunds',
    ('company','id','customer','actor','amount','reason','created','source_sequence'),
    ('company','id'),
    integers=('amount','source_sequence'), timestamps=('created',), source_rowid=True,
)
SALES_REFUND_TABLES = (*SALES_RETURN_TABLES[:-1], REFUND_TABLE, SALES_RETURN_TABLES[-1])


HANDOVER_TABLE = T(
    'cash_handovers',
    ('company','id','rep','amount','status','created','reviewed_by','reviewed_at','source_sequence'),
    ('company','id'), integers=('amount','source_sequence'),
    timestamps=('created','reviewed_at'), nullable=('reviewed_by','reviewed_at'), source_rowid=True,
)
SALES_CUSTODY_TABLES = (*SALES_REFUND_TABLES[:-1], HANDOVER_TABLE, SALES_REFUND_TABLES[-1])


EXPENSE_CATEGORY_TABLE = T('expense_categories', ('company','id','name','parent'), ('company','id'),
                           nullable=('parent',))
EXPENSE_TABLE = T('expenses', ('company','id','category','actor','source','amount','note','status','created',
                               'reviewed_by','reviewed_at','source_sequence'), ('company','id'),
                  integers=('amount','source_sequence'), timestamps=('created','reviewed_at'),
                  nullable=('reviewed_by','reviewed_at'), source_rowid=True)
SALES_EXPENSE_TABLES = (*SALES_CUSTODY_TABLES[:-1], EXPENSE_CATEGORY_TABLE, EXPENSE_TABLE, SALES_CUSTODY_TABLES[-1])


SUPPLIER_TABLE = T('suppliers', ('company','id','name','phone'), ('company','id'))
SUPPLIER_RECEIPT_TABLE = T(
    'supplier_receipts',
    ('company','id','supplier','product','actor','qty','unit_cost','supplier_ref','created','source_sequence'),
    ('company','id'), integers=('qty','unit_cost','source_sequence'), timestamps=('created',), source_rowid=True,
)
SUPPLIER_INVOICE_TABLE = T(
    'supplier_invoices', ('company','receipt','actor','amount','invoice_ref','created','source_sequence'),
    ('company','receipt'), integers=('amount','source_sequence'), timestamps=('created',), source_rowid=True,
)
SUPPLIER_LINK_TABLE = T('supplier_invoice_receipts', ('company','receipt','invoice_receipt'), ('company','receipt'))
SALES_PURCHASE_TABLES = (*SALES_EXPENSE_TABLES[:-1], SUPPLIER_TABLE, SUPPLIER_RECEIPT_TABLE,
                         SUPPLIER_INVOICE_TABLE, SUPPLIER_LINK_TABLE, SALES_EXPENSE_TABLES[-1])


SUPPLIER_PAYMENT_TABLE = T(
    'supplier_payments', ('company','id','supplier','actor','amount','note','created','source_sequence'),
    ('company','id'), integers=('amount','source_sequence'), timestamps=('created',), source_rowid=True,
)
SUPPLIER_PAYMENT_TABLES = (*SALES_PURCHASE_TABLES[:-1], SUPPLIER_PAYMENT_TABLE, SALES_PURCHASE_TABLES[-1])


BILLED_RETURN_TABLE = T(
    'supplier_returns', ('company','id','receipt','actor','qty','amount','credit_ref','created','source_sequence'),
    ('company','id'), integers=('qty','amount','source_sequence'), timestamps=('created',), source_rowid=True,
)
UNBILLED_RETURN_TABLE = T(
    'unbilled_supplier_returns', ('company','id','receipt','actor','qty','reason','created','source_sequence'),
    ('company','id'), integers=('qty','source_sequence'), timestamps=('created',), source_rowid=True,
)
SUPPLIER_RETURN_TABLES = (*SUPPLIER_PAYMENT_TABLES[:-1], BILLED_RETURN_TABLE, UNBILLED_RETURN_TABLE,
                          SUPPLIER_PAYMENT_TABLES[-1])


SUPPLIER_REFUND_TABLE = T(
    'supplier_refunds', ('company','id','supplier','actor','amount','note','created','source_sequence'),
    ('company','id'), integers=('amount','source_sequence'), timestamps=('created',), source_rowid=True,
)
SUPPLIER_REFUND_TABLES = (*SUPPLIER_RETURN_TABLES[:-1], SUPPLIER_REFUND_TABLE, SUPPLIER_RETURN_TABLES[-1])


PURCHASE_ORDER_TABLES = (*SUPPLIER_REFUND_TABLES[:-1], *postgres_purchase_orders.TABLES, SUPPLIER_REFUND_TABLES[-1])


INVENTORY_COUNT_TABLES = (*PURCHASE_ORDER_TABLES[:-1], *postgres_inventory_counts.TABLES, PURCHASE_ORDER_TABLES[-1])


CASH_PERIOD_TABLES = (*INVENTORY_COUNT_TABLES[:-1], *postgres_cash_periods.COUNT_TABLES,
                      INVENTORY_COUNT_TABLES[-1], postgres_cash_periods.PERIOD_TABLE)


STOCK_CUSTODY_TABLES = (*CASH_PERIOD_TABLES, *postgres_stock_custody.TABLES)


STOCK_DISPATCH_TABLES = (*STOCK_CUSTODY_TABLES, *postgres_stock_dispatch.TABLES)


CUSTODY_SALE_TABLES = tuple(
    replace(table,nullable=(*table.nullable,'received_at','sellable_qty')) if table.name=='sales_returns' else table
    for table in STOCK_DISPATCH_TABLES
)


FINANCE_REPORT_TABLES = (*CUSTODY_SALE_TABLES, postgres_finance_reports.ACCOUNT_NAME_TABLE)

PRODUCT_CATALOG_TABLES = (*FINANCE_REPORT_TABLES, *postgres_product_catalog.TABLES)

COMPANY_BRANDING_TABLES = (*PRODUCT_CATALOG_TABLES, postgres_branding.TABLE)

WORKFLOW_TABLES = (*COMPANY_BRANDING_TABLES, postgres_workflow.TABLE)

SALES_TEAM_TABLES = (*WORKFLOW_TABLES, *postgres_teams.TABLES)

CONTACT_TABLES = (*SALES_TEAM_TABLES, postgres_contacts.TABLE)

FOLLOWUP_TABLES = (*CONTACT_TABLES, *postgres_followups.TABLES)

LOCATION_TABLES = (*FOLLOWUP_TABLES, *postgres_location.TABLES)

QUOTATION_TABLES = (*LOCATION_TABLES, postgres_quotations.TABLE)
NOTIFICATION_TABLES = (*QUOTATION_TABLES, postgres_notification_reads.TABLE)
APPEARANCE_TABLES = (*NOTIFICATION_TABLES, migration.Table(
    'appearance_preferences', ('user_id','mode','light_theme','dark_theme','font_size','revision'),
    ('user_id',), integers=('revision',),
))

PUSH_HISTORY_TABLES = (*APPEARANCE_TABLES, *postgres_push_history.TABLES)


def tables_for_version(version):
    return {2: SALES_TABLES, 3: SALES_TABLES, 4: SALES_RETURN_TABLES, 5: SALES_REFUND_TABLES,
            6: SALES_CUSTODY_TABLES, 7: SALES_EXPENSE_TABLES, 8: SALES_PURCHASE_TABLES,
            9: SUPPLIER_PAYMENT_TABLES, 10: SUPPLIER_RETURN_TABLES, 11: SUPPLIER_REFUND_TABLES,
            12: PURCHASE_ORDER_TABLES, 13: INVENTORY_COUNT_TABLES,
            14: CASH_PERIOD_TABLES, 15: STOCK_CUSTODY_TABLES,
            16: STOCK_DISPATCH_TABLES, 17: CUSTODY_SALE_TABLES,
            18: FINANCE_REPORT_TABLES, 19: PRODUCT_CATALOG_TABLES, 20: COMPANY_BRANDING_TABLES, 21: WORKFLOW_TABLES, 22: SALES_TEAM_TABLES, 23: CONTACT_TABLES, 24: FOLLOWUP_TABLES, 25: LOCATION_TABLES, 26: QUOTATION_TABLES, 27: NOTIFICATION_TABLES, 28: APPEARANCE_TABLES, 29: PUSH_HISTORY_TABLES}[version]


def _selected_version(include_returns, include_refunds, include_custody, include_expenses, include_purchases,
                      include_supplier_payments, include_supplier_returns, include_supplier_refunds, include_purchase_orders, include_inventory_counts, include_cash_periods, include_stock_custody, include_stock_dispatch, include_custody_sales, include_finance_reports, include_product_catalog, include_company_branding, include_workflow, include_sales_teams, include_customer_contacts, include_followups, include_visit_location, include_quotations, include_notification_reads, include_appearance_preferences, include_push_history):
    if include_push_history:
        return 29
    if include_appearance_preferences:
        return 28
    if include_notification_reads:
        return 27
    if include_quotations:
        return 26
    if include_visit_location:
        return 25
    if include_followups:
        return 24
    if include_customer_contacts:
        return 23
    if include_sales_teams:
        return 22
    if include_workflow:
        return 21
    if include_company_branding:
        return 20
    if include_product_catalog:
        return 19
    if include_finance_reports:
        return 18
    if include_custody_sales:
        return 17
    if include_stock_dispatch:
        return 16
    if include_stock_custody:
        return 15
    if include_cash_periods:
        return 14
    if include_inventory_counts:
        return 13
    if include_purchase_orders:
        return 12
    if include_supplier_refunds:
        return 11
    if include_supplier_returns:
        return 10
    if include_supplier_payments:
        return 9
    if include_purchases:
        return 8
    if include_expenses:
        return 7
    if include_custody:
        return 6
    if include_refunds:
        return 5
    return 4 if include_returns else 2


def _source_returns(db):
    result = {}
    quantities = {}
    for row in db.execute("""
        SELECT r.company,r.id,r.order_id,o.customer,o.product,r.qty,r.sellable_qty,
               r.qty-r.sellable_qty AS damaged_qty,r.amount,r.amount AS journal_amount,
               r.status,r.stock_rep,r.received_at,o.qty AS ordered,o.total AS order_total,o.status AS order_status
          FROM sales_returns r LEFT JOIN orders o ON o.company=r.company AND o.id=r.order_id
    """):
        (company, identifier, order, customer, product, qty, sellable, damaged, amount, journal,
         status, rep, received, ordered, total, order_status) = row
        if (status != 'received' or rep is not None or received is None or order_status != 'invoiced'
                or any(type(value) is not int for value in (qty, sellable, ordered, total, amount))
                or not 0 <= sellable <= qty or not 0 < qty <= ordered
                or amount != total * qty // ordered):
            raise ValueError('Returns require a posted main-warehouse sale and a valid received document.')
        key = company, order
        quantities[key] = quantities.get(key, 0) + qty
        if quantities[key] > ordered:
            raise ValueError('Cumulative return quantity exceeds the original sale.')
        result.setdefault(company, {})[identifier] = {
            'order_id': order, 'customer': customer, 'product': product, 'qty': qty,
            'sellable_qty': sellable, 'damaged_qty': damaged, 'amount': amount, 'journal_amount': journal,
        }
    return result


def _source_refunds(db):
    cash = defaultdict(int)
    customers = defaultdict(int)
    refunds = defaultdict(dict)
    for company, kind, ref, debit, credit, amount, customer, signed in db.execute("""
        SELECT j.company,j.kind,j.ref,j.debit,j.credit,j.amount,e.customer,e.debit-e.credit
        FROM journal j LEFT JOIN account_entries e ON e.company=j.company AND e.sequence=j.rowid
        ORDER BY j.rowid
    """):
        key = company, customer
        if kind == 'customer_refund':
            if customer is None or not 0 < amount <= 10**13 or amount > min(cash[company],-customers[key]):
                raise ValueError('A refund exceeds the customer credit or the main cash available at posting.')
            refunds[company][ref] = {
                'customer': customer, 'amount': amount, 'journal_amount': amount,
                'cash_before': cash[company], 'cash_after': cash[company]-amount,
                'customer_before': customers[key], 'customer_after': customers[key]+amount,
            }
        if kind == 'expense' and credit == 'CASH' and amount > cash[company]:
            raise ValueError('An approved expense exceeds the main cash at posting.')
        if debit == 'CASH':
            cash[company] += amount
        elif credit == 'CASH':
            cash[company] -= amount
        if customer is not None:
            customers[key] += signed
    return refunds


def _source_custody(db):
    handovers = defaultdict(dict)
    for row in db.execute("""
        SELECT h.company,h.id,h.rep,h.status,h.amount,m.role AS rep_role,reviewer.role AS reviewer_role
        FROM cash_handovers h LEFT JOIN members m ON m.company=h.company AND m.user_id=h.rep
        LEFT JOIN members reviewer ON reviewer.company=h.company AND reviewer.user_id=h.reviewed_by
    """):
        company,identifier,rep,status,amount,rep_role,reviewer_role = row
        if rep_role != 'rep' or (status != 'pending' and reviewer_role not in ('owner','accountant')):
            raise ValueError('A handover references an invalid company representative or reviewer.')
        if not 0 < amount <= 10**13:
            raise ValueError('A handover exceeds the supported amount range.')
        handovers[company][identifier] = {'rep':rep,'status':status,'amount':amount,
                                          'posted_amount':amount if status=='approved' else None}

    receipts = defaultdict(dict)
    balances = defaultdict(int)
    for row in db.execute("""
        SELECT j.company,j.kind,j.ref,j.amount,COALESCE(r.actor,h.rep,e.actor) AS rep,r.customer,m.role
        FROM journal j LEFT JOIN receipts r ON r.company=j.company AND r.id=j.ref AND j.kind='receipt'
        LEFT JOIN cash_handovers h ON h.company=j.company AND h.id=j.ref AND j.kind='handover'
        LEFT JOIN expenses e ON e.company=j.company AND e.id=j.ref AND j.kind='expense'
        LEFT JOIN members m ON m.company=j.company AND m.user_id=COALESCE(r.actor,h.rep,e.actor)
        WHERE j.debit='REP_CUSTODY' OR j.credit='REP_CUSTODY' ORDER BY j.rowid
    """):
        company,kind,ref,amount,rep,customer,role = row
        key = company,rep
        if role != 'rep':
            raise ValueError('A custody entry references an invalid company representative.')
        if kind == 'receipt':
            balances[key] += amount
            receipts[company][ref] = {'rep':rep,'customer':customer,'amount':amount}
        else:
            if amount > balances[key]:
                raise ValueError(f'An approved {kind} exceeds the representative custody at posting.')
            balances[key] -= amount
    return receipts,handovers


def _source_expenses(db):
    category_tree = TopologicalSorter()
    categories = set()
    for company,identifier,parent in db.execute('SELECT company,id,parent FROM expense_categories'):
        node = company,identifier
        categories.add(node)
        parents = ((company,parent),) if parent is not None else ()
        category_tree.add(node,*parents)
    try:
        if set(category_tree.static_order()) != categories:
            raise ValueError('An expense category has an unknown parent within its company.')
    except CycleError:
        raise ValueError('The expense category tree contains a cycle.') from None

    documents = defaultdict(dict)
    for row in db.execute("""
        SELECT e.company,e.id,e.category,e.actor,e.source,e.status,e.amount,
               actor.role AS actor_role,reviewer.role AS reviewer_role
        FROM expenses e LEFT JOIN members actor ON actor.company=e.company AND actor.user_id=e.actor
        LEFT JOIN members reviewer ON reviewer.company=e.company AND reviewer.user_id=e.reviewed_by
    """):
        company,identifier,category,actor,source,status,amount,actor_role,reviewer_role = row
        allowed_actor = actor_role == 'rep' if source == 'custody' else actor_role in ('owner','accountant')
        if not allowed_actor or (status != 'pending' and reviewer_role not in ('owner','accountant')):
            raise ValueError('An expense references an invalid company actor or reviewer.')
        if not 0 < amount <= 10**13:
            raise ValueError('An expense exceeds the supported amount range.')
        approved = status == 'approved'
        credit = 'CASH' if source == 'cash' else 'REP_CUSTODY'
        documents[company][identifier] = {'category':category,'actor':actor,'source':source,'status':status,
                                          'amount':amount,'posted_amount':amount if approved else None,
                                          'posted_credit':credit if approved else None}
    return documents


def _source_supplier_returns(db):
    documents = defaultdict(dict)
    quantities = defaultdict(lambda: {'billed':0,'unbilled':0})
    credits = defaultdict(int)
    records = db.execute("""
        WITH returns AS (
            SELECT company,id,receipt,actor,qty,amount,'billed' AS state FROM supplier_returns
            UNION ALL
            SELECT company,id,receipt,actor,qty,NULL,'unbilled' FROM unbilled_supplier_returns
        )
        SELECT t.company,t.id,t.receipt,r.supplier,r.product,t.state,t.qty,t.amount,
               b.invoice_receipt,m.role,r.qty,i.amount,credit.rowid,invoice.rowid,
               (SELECT MIN(id) FROM audit WHERE company=t.company AND subject=t.id
                 AND action='unbilled_supplier_return.posted'),
               (SELECT MIN(id) FROM audit WHERE company=t.company AND subject=b.invoice_receipt
                 AND action='supplier_invoice.posted')
        FROM returns t JOIN supplier_receipts r ON r.company=t.company AND r.id=t.receipt
        LEFT JOIN supplier_invoice_receipts b ON b.company=t.company AND b.receipt=t.receipt
        LEFT JOIN supplier_invoices i ON i.company=b.company AND i.receipt=b.invoice_receipt
        LEFT JOIN journal credit ON credit.company=t.company AND credit.kind='supplier_return' AND credit.ref=t.id
        LEFT JOIN journal invoice ON invoice.company=b.company AND invoice.kind='supplier_invoice' AND invoice.ref=b.invoice_receipt
        LEFT JOIN members m ON m.company=t.company AND m.user_id=t.actor
    """)
    for row in records:
        (company,ref,receipt,supplier,product,state,qty,amount,invoice,role,receipt_qty,invoice_amount,
         credit_seq,invoice_seq,return_event,invoice_event) = row
        if role not in ('owner','accountant') or qty <= 0:
            raise ValueError('A supplier return has an invalid company actor or quantity.')
        quantity = quantities[company,receipt]
        quantity[state] += qty
        if quantity['billed']+quantity['unbilled'] > receipt_qty:
            raise ValueError('Supplier returns exceed the received quantity.')
        if state == 'billed':
            if invoice_seq is None or credit_seq is None or credit_seq <= invoice_seq or not 0 < amount <= 10**13:
                raise ValueError('A billed supplier return requires a prior invoice and a valid credit.')
            credit_key = company,invoice
            credits[credit_key] += amount
            if credits[credit_key] > invoice_amount:
                raise ValueError('Supplier return credits exceed the invoice amount.')
        elif invoice and (return_event is None or invoice_event is None or return_event >= invoice_event):
            raise ValueError('An unbilled supplier return requires evidence that it preceded the invoice.')
        documents[company][state+':'+ref] = {'receipt':receipt,'supplier':supplier,'product':product,
                                            'state':state,'qty':qty,'amount':amount,'posted_amount':amount,
                                            'invoice_receipt':invoice if state=='billed' else None}
    return documents,quantities


def _source_purchases(db, returned=None):
    receipts = defaultdict(dict)
    for row in db.execute("""
        SELECT r.company,r.id,r.supplier,r.product,r.qty,r.unit_cost,b.invoice_receipt,m.role
        FROM supplier_receipts r LEFT JOIN supplier_invoice_receipts b ON b.company=r.company AND b.receipt=r.id
        LEFT JOIN members m ON m.company=r.company AND m.user_id=r.actor
    """):
        company,identifier,supplier,product,qty,cost,invoice,role = row
        if role not in ('owner','accountant'):
            raise ValueError('A purchase receipt references an invalid company actor.')
        receipts[company][identifier] = {'supplier':supplier,'product':product,'qty':qty,'unit_cost':cost,
                                         'invoice_receipt':invoice,'receipt_value':qty*cost}
        if returned is not None:
            quantities = returned.get((company,identifier),{'unbilled':0,'billed':0})
            invoiceable = qty-quantities['unbilled']
            receipts[company][identifier].update(
                unbilled_returned=quantities['unbilled'],billed_returned=quantities['billed'],
                invoiceable_qty=invoiceable,remaining_qty=invoiceable-quantities['billed'])

    invoices = defaultdict(dict)
    for company,receipt,amount,role in db.execute("""
        SELECT i.company,i.receipt,i.amount,m.role FROM supplier_invoices i
        LEFT JOIN members m ON m.company=i.company AND m.user_id=i.actor
    """):
        anchor = receipts[company].get(receipt)
        if role not in ('owner','accountant') or not 0 < amount <= 10**13:
            raise ValueError('A supplier invoice has an invalid actor or amount.')
        if anchor is None or anchor['invoice_receipt'] != receipt:
            raise ValueError('A supplier invoice must link its anchor receipt.')
        invoices[company][receipt] = {'supplier':anchor['supplier'],'amount':amount,
                                      'posted_amount':amount,'posted_credit':'AP',
                                      'receipt_count':0,'qty':0,'receipt_value':0}

    for company,documents in receipts.items():
        for receipt in documents.values():
            identifier = receipt['invoice_receipt']
            if identifier is None:
                continue
            invoice = invoices[company].get(identifier)
            if invoice is None or invoice['supplier'] != receipt['supplier']:
                raise ValueError('A supplier invoice includes a receipt from a different supplier.')
            invoice['receipt_count'] += 1
            if invoice['receipt_count'] > 30:
                raise ValueError('A supplier invoice exceeds the supported receipt count.')
            quantity = receipt.get('invoiceable_qty',receipt['qty'])
            if quantity <= 0:
                raise ValueError('A supplier invoice contains a fully returned receipt.')
            invoice['qty'] += quantity
            invoice['receipt_value'] += quantity*receipt['unit_cost']
    return receipts,invoices


def _purchase_projection(db, company, *, include_supplier_returns=False):
    receipts = {}
    fields = ('unbilled_returned','billed_returned','invoiceable_qty','remaining_qty') if include_supplier_returns else ()
    columns = ','.join(('id','supplier','product','qty','unit_cost','receipt_value','invoice_receipt',*fields))
    for row in db.execute(f'SELECT {columns} FROM sales_purchase_receipt_check WHERE company=%s',(company,)):
        identifier = row.pop('id')
        for field in ('receipt_value',*fields):
            value = row[field]
            if value != int(value):
                raise ValueError('The purchase receipt projection contains fractional values.')
            row[field] = int(value)
        receipts[identifier] = row

    suppliers = {row['id']:0 for row in db.execute('SELECT id FROM suppliers WHERE company=%s',(company,))}
    invoices = {}
    for row in db.execute("""
        SELECT receipt,supplier,amount,posted_amount,posted_credit,receipt_count,qty,receipt_value
        FROM sales_supplier_invoice_check WHERE company=%s
    """, (company,)):
        identifier = row.pop('receipt')
        for field in ('qty','receipt_value'):
            value = row[field]
            if value != int(value):
                raise ValueError('The supplier invoice projection contains fractional values.')
            row[field] = int(value)
        suppliers[row['supplier']] += row['posted_amount'] or 0
        invoices[identifier] = row
    return {'suppliers':suppliers,'purchase_receipts':receipts,'supplier_invoices':invoices}


def _source_supplier_cash(db):
    cash = defaultdict(int)
    liability = defaultdict(int)
    payments,refunds = defaultdict(dict),defaultdict(dict)
    for company,kind,ref,debit,credit,amount,supplier,role in db.execute("""
        SELECT j.company,j.kind,j.ref,j.debit,j.credit,j.amount,COALESCE(r.supplier,p.supplier,returned.supplier,f.supplier),
               m.role
        FROM journal j LEFT JOIN supplier_receipts r
          ON j.kind='supplier_invoice' AND r.company=j.company AND r.id=j.ref
        LEFT JOIN supplier_payments p ON j.kind='supplier_payment' AND p.company=j.company AND p.id=j.ref
        LEFT JOIN supplier_returns t ON j.kind='supplier_return' AND t.company=j.company AND t.id=j.ref
        LEFT JOIN supplier_receipts returned ON returned.company=t.company AND returned.id=t.receipt
        LEFT JOIN supplier_refunds f ON j.kind='supplier_refund' AND f.company=j.company AND f.id=j.ref
        LEFT JOIN members m ON m.company=j.company AND m.user_id=COALESCE(p.actor,f.actor)
        WHERE j.kind IN ('supplier_invoice','supplier_payment','supplier_return','supplier_refund') OR j.debit='CASH' OR j.credit='CASH'
        ORDER BY j.rowid
    """):
        key = company,supplier
        if kind == 'supplier_invoice':
            liability[key] += amount
        elif kind == 'supplier_return':
            liability[key] -= amount
        elif kind in ('supplier_payment','supplier_refund'):
            is_refund = kind == 'supplier_refund'
            if supplier is None or role not in ('owner','accountant') or not 0 < amount <= 10**13:
                raise ValueError(f'A {kind.replace("_"," ")} has an invalid actor, supplier or amount.')
            if is_refund:
                if amount > -liability[key]:
                    raise ValueError('A supplier refund exceeds the supplier credit at posting.')
            else:
                if amount > liability[key]:
                    raise ValueError('A supplier payment exceeds the supplier liability at posting.')
                if amount > cash[company]:
                    raise ValueError('A supplier payment exceeds the main cash at posting.')
            documents = refunds if is_refund else payments
            delta = amount if is_refund else -amount
            documents[company][ref] = {
                'supplier':supplier,'amount':amount,'posted_amount':amount,
                'cash_before':cash[company],'cash_after':cash[company]+delta,
                'supplier_before':liability[key],'supplier_after':liability[key]+delta,
            }
            liability[key] += delta
        if debit == 'CASH':
            cash[company] += amount
        elif credit == 'CASH':
            cash[company] -= amount
    return payments,refunds


def _target_supplier_cash(db, company, suppliers, *, refund=False):
    documents = {}
    view = 'sales_supplier_refund_check' if refund else 'sales_supplier_payment_check'
    for row in db.execute(f"""
        SELECT id,supplier,amount,posted_amount,cash_before,cash_after,supplier_before,supplier_after
        FROM {view} WHERE company=%s
    """, (company,)):
        identifier,supplier = row.pop('id'),row.pop('supplier')
        amounts = {key:int(value) for key,value in row.items()}
        if amounts != row:
            raise ValueError('The supplier cash projection contains fractional minor units.')
        suppliers[supplier] += amounts['posted_amount'] if refund else -amounts['posted_amount']
        documents[identifier] = {'supplier':supplier,**amounts}
    return documents


def source_metrics(db, *, fresh_sessions=False, include_returns=False, include_refunds=False, include_custody=False, include_expenses=False, include_purchases=False, include_supplier_payments=False, include_supplier_returns=False, include_supplier_refunds=False, include_purchase_orders=False, include_inventory_counts=False, include_cash_periods=False, include_stock_custody=False, include_stock_dispatch=False, include_custody_sales=False, include_finance_reports=False, include_product_catalog=False, include_company_branding=False, include_workflow=False, include_sales_teams=False, include_customer_contacts=False, include_followups=False, include_visit_location=False, include_quotations=False, include_notification_reads=False, include_appearance_preferences=False, include_push_history=False):
    version = _selected_version(include_returns,include_refunds,include_custody,include_expenses,include_purchases,
                                include_supplier_payments,include_supplier_returns,include_supplier_refunds,include_purchase_orders,include_inventory_counts,include_cash_periods,include_stock_custody,include_stock_dispatch,include_custody_sales,include_finance_reports,include_product_catalog,include_company_branding,include_workflow,include_sales_teams,include_customer_contacts,include_followups,include_visit_location,include_quotations,include_notification_reads,include_appearance_preferences,include_push_history)
    (include_returns,include_refunds,include_custody,include_expenses,include_purchases,
     include_supplier_payments,include_supplier_returns,include_supplier_refunds,include_purchase_orders,include_inventory_counts,include_cash_periods,include_stock_custody,include_stock_dispatch,include_custody_sales) = (version >= level for level in range(4,18))
    tables = tables_for_version(version)
    covered = {table.name for table in tables}
    outside = sorted(row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
                     if row[0] not in covered and not row[0].startswith('sqlite_'))
    if fresh_sessions and version < 28:
        raise ValueError('Starting fresh sessions requires the appearance preferences scope (028).')
    excluded_sessions = 'sessions' if fresh_sessions else None
    present = [table for table in outside if table != excluded_sessions and db.execute(
        'SELECT 1 FROM '+operational_preflight.identifier(table)+' LIMIT 1').fetchone()]
    if present:
        raise ValueError('Sales slice cannot include populated tables: '+', '.join(present)+'.')
    if version >= 21:
        postgres_workflow.validate_source(db)
    if version >= 22:
        postgres_teams.validate_source(db)
    if version >= 24:
        postgres_followups.validate_source(db)
    if version >= 25:
        postgres_location.validate(db)
    if version >= 29:
        postgres_push_history.validate(db)
    if version >= 26:
        postgres_quotations.validate(db)
    if db.execute(
        "SELECT 1 FROM orders WHERE (stock_rep IS NOT NULL AND NOT ?) OR status NOT IN ('waiting','invoiced') LIMIT 1",
        (include_custody_sales,),
    ).fetchone():
        raise ValueError('Sales slice requires supported orders from the main warehouse.')
    if include_custody_sales:
        postgres_custody_sales.validate_custody_orders(db)
    if db.execute("""
        SELECT 1 FROM journal WHERE NOT (
          (kind='invoice' AND debit='AR' AND credit='SALES')
          OR (kind='receipt' AND debit='CASH' AND credit='AR')
          OR (? AND kind='sale_return' AND debit='SALES_RETURNS' AND credit='AR')
          OR (? AND kind='customer_refund' AND debit='AR' AND credit='CASH')
          OR (? AND kind='receipt' AND debit='REP_CUSTODY' AND credit='AR')
          OR (? AND kind='handover' AND debit='CASH' AND credit='REP_CUSTODY')
          OR (? AND kind='expense' AND debit='OPERATING_EXPENSE' AND credit IN ('CASH','REP_CUSTODY'))
          OR (? AND kind='supplier_invoice' AND debit='PURCHASES_CLEARING' AND credit='AP')
          OR (? AND kind='supplier_payment' AND debit='AP' AND credit='CASH')
          OR (? AND kind='supplier_return' AND debit='AP' AND credit='PURCHASES_CLEARING')
          OR (? AND kind='supplier_refund' AND debit='CASH' AND credit='AP')
          OR (? AND kind='cash_shortage' AND debit='CASH_SHORTAGE' AND credit='CASH')
          OR (? AND kind='cash_surplus' AND debit='CASH' AND credit='CASH_SURPLUS')
        ) LIMIT 1""", (include_returns, include_refunds, include_custody, include_custody, include_expenses,
                       include_purchases, include_supplier_payments, include_supplier_returns, include_supplier_refunds, include_cash_periods, include_cash_periods)).fetchone():
        raise ValueError('Journal contains entries outside the selected sales slice.')
    returns = {}
    if include_returns:
        returns = postgres_custody_sales.source_returns(db) if include_custody_sales else _source_returns(db)
    report = operational_preflight.snapshot_report(db)
    if report['status'] != 'consistent':
        raise ValueError('The operational dry run requires review. Resolve findings before the sales import.')
    if version >= 18:
        postgres_finance_reports.validate_source_history(db)
    refunds = _source_refunds(db) if include_refunds else {}
    receipts,handovers = _source_custody(db) if include_custody else ({},{})
    expenses = _source_expenses(db) if include_expenses else {}
    supplier_returns,returned = _source_supplier_returns(db) if include_supplier_returns else ({},None)
    purchase_receipts,supplier_invoices = _source_purchases(db,returned) if include_purchases else ({},{})
    supplier_payments,supplier_refunds = _source_supplier_cash(db) if include_supplier_payments else ({},{})
    orders,documents = postgres_purchase_orders.source_metrics(db) if include_purchase_orders else ({},{})
    transfers = (postgres_stock_custody.transfer_documents(db,includes_dispatch=include_stock_dispatch)
                 if include_stock_custody else None)
    dispatch,transit,receives = (postgres_stock_dispatch.historical_metrics(db,transfers)
                                 if include_stock_dispatch else ({},None,None))
    count_history = postgres_inventory_counts.historical_metrics(db,transfers=transfers,transit=transit,receives=receives,
                                                                custody_sales=include_custody_sales) if include_inventory_counts else {}
    cash_history,periods = postgres_cash_periods.historical_metrics(db) if include_cash_periods else ({},{})
    summary = {}
    for row in report['companies']:
        finance = row['metrics']['finance_minor_units']
        summary[row['company']] = {
            'cash':finance['cash'],
            'customers':{item['id']:item['balance'] for item in finance['customers']},
            'accounts':{code:sides for code,sides in finance['accounts'].items()
                        if sides['debit'] or sides['credit']},
            'products':{item['id']:{'stock':item['stock'],'reserved':item['reserved']}
                        for item in row['metrics']['inventory_units']['products']},
        }
        if include_returns:
            summary[row['company']]['returns'] = returns.get(row['company'], {})
        if include_refunds:
            summary[row['company']]['refunds'] = refunds.get(row['company'], {})
        if include_custody:
            if any(not 0 <= item['pending'] <= item['custody'] for item in finance['rep_custody']):
                raise ValueError('Pending handovers exceed the representative custody available after expense commitments.')
            company = row['company']
            summary[company].update(custody=finance['rep_custody'],custody_receipts=receipts.get(company,{}),
                                    handovers=handovers.get(company,{}))
        if include_expenses:
            summary[row['company']]['expenses'] = expenses.get(row['company'],{})
        if include_purchases:
            company = row['company']
            summary[company].update(suppliers={item['id']:item['balance'] for item in finance['suppliers']},
                                    purchase_receipts=purchase_receipts.get(company,{}),
                                    supplier_invoices=supplier_invoices.get(company,{}))
        if include_supplier_payments:
            summary[row['company']]['supplier_payments'] = supplier_payments.get(row['company'],{})
        if include_supplier_returns:
            summary[row['company']]['supplier_returns'] = supplier_returns.get(row['company'],{})
        if include_supplier_refunds:
            summary[row['company']]['supplier_refunds'] = supplier_refunds.get(row['company'],{})
        if include_purchase_orders:
            company = row['company']
            summary[company].update(purchase_orders=orders.get(company,{}),purchase_documents=documents.get(company,{}))
        if include_inventory_counts:
            summary[row['company']]['inventory_counts'] = count_history.get(row['company'],{})
        if include_cash_periods:
            company = row['company']
            summary[company].update(cash_counts=cash_history.get(company,{}),posting_period=periods.get(company))
        if include_stock_custody:
            company = row['company']
            summary[company].update(postgres_stock_custody.metrics(db,company,transfers))
        if include_stock_dispatch:
            summary[company]['dispatches'] = postgres_stock_dispatch.metrics(db,company,dispatch)
        if version >= 18:
            summary[row['company']].update(postgres_finance_reports.migration_metrics(db,row['company']))
        if version >= 19:
            summary[row['company']].update(postgres_product_catalog.migration_metrics(db,row['company']))
        if version >= 20:
            summary[row['company']].update(postgres_branding.metrics(db,row['company']))
        if version >= 21:
            summary[row['company']].update(postgres_workflow.metrics(db,row['company']))
        if version >= 22:
            summary[row['company']].update(postgres_teams.metrics(db,row['company']))
        if version >= 23:
            summary[row['company']].update(postgres_contacts.metrics(db,row['company']))
        if version >= 24:
            summary[row['company']].update(postgres_followups.metrics(db,row['company']))
        if version >= 25:
            summary[row['company']].update(postgres_location.metrics(db,row['company']))
        if version >= 26:
            summary[row['company']].update(postgres_quotations.metrics(db,row['company']))
    return summary


def target_metrics(db, *, include_returns=False, include_refunds=False, include_custody=False, include_expenses=False, include_purchases=False, include_supplier_payments=False, include_supplier_returns=False, include_supplier_refunds=False, include_purchase_orders=False, include_inventory_counts=False, include_cash_periods=False, include_stock_custody=False, include_stock_dispatch=False, include_custody_sales=False, include_finance_reports=False, include_product_catalog=False, include_company_branding=False, include_workflow=False, include_sales_teams=False, include_customer_contacts=False, include_followups=False, include_visit_location=False, include_quotations=False, include_notification_reads=False, include_appearance_preferences=False, include_push_history=False):
    version = _selected_version(include_returns,include_refunds,include_custody,include_expenses,include_purchases,
                                include_supplier_payments,include_supplier_returns,include_supplier_refunds,include_purchase_orders,include_inventory_counts,include_cash_periods,include_stock_custody,include_stock_dispatch,include_custody_sales,include_finance_reports,include_product_catalog,include_company_branding,include_workflow,include_sales_teams,include_customer_contacts,include_followups,include_visit_location,include_quotations,include_notification_reads,include_appearance_preferences,include_push_history)
    (include_returns,include_refunds,include_custody,include_expenses,include_purchases,
     include_supplier_payments,include_supplier_returns,include_supplier_refunds,include_purchase_orders,include_inventory_counts,include_cash_periods,include_stock_custody,include_stock_dispatch,include_custody_sales) = (version >= level for level in range(4,18))
    if version >= 25:
        postgres_location.validate(db)
    if version >= 29:
        postgres_push_history.validate(db)
    if version >= 26:
        postgres_quotations.validate(db,postgres=True)
    transfers = (postgres_stock_custody.transfer_documents(db,includes_dispatch=include_stock_dispatch)
                 if include_stock_custody else None)
    dispatch,transit,receives = (postgres_stock_dispatch.historical_metrics(db,transfers)
                                 if include_stock_dispatch else ({},None,None))
    count_history = postgres_inventory_counts.historical_metrics(db,postgres=True,transfers=transfers,transit=transit,receives=receives,
                                                                custody_sales=include_custody_sales) if include_inventory_counts else {}
    cash_history,periods = postgres_cash_periods.historical_metrics(db,postgres=True) if include_cash_periods else ({},{})
    summary = {}
    for row in db.execute('SELECT id FROM companies'):
        company = row['id']
        accounts = {}
        for side in ('debit','credit'):
            for entry in db.execute(f'SELECT {side} AS account, SUM(amount) AS total FROM journal '
                                    f'WHERE company=%s GROUP BY {side}', (company,)):
                accounts.setdefault(entry['account'],{'debit':0,'credit':0})[side] = int(entry['total'])
        customers = {item['id']:int(item['balance']) for item in db.execute("""
            SELECT c.id,COALESCE(SUM(e.debit-e.credit),0) AS balance
            FROM customers c LEFT JOIN sales_account_entries e ON e.company=c.company AND e.customer=c.id
            WHERE c.company=%s GROUP BY c.id""", (company,))}
        products = {item['id']:{'stock':int(item['stock']),'reserved':int(item['reserved'])}
                    for item in db.execute('SELECT id,stock,reserved FROM sales_stock_check WHERE company=%s',
                                           (company,))}
        cash = accounts.get('CASH',{'debit':0,'credit':0})
        summary[company] = {'cash':cash['debit']-cash['credit'],'customers':customers,
                            'accounts':accounts,'products':products}
        if include_returns:
            extra = ",status,stock_rep" if include_custody_sales else ""
            documents = db.execute(f"""
                SELECT id,order_id,customer,product,qty,sellable_qty,damaged_qty,amount,journal_amount{extra}
                FROM sales_return_check WHERE company=%s
            """, (company,))
            summary[company]['returns'] = {item.pop('id'): item for item in documents}
        if include_refunds:
            refunds = {}
            for item in db.execute("""
                SELECT id,customer,amount,journal_amount,cash_before,cash_after,customer_before,customer_after
                FROM sales_refund_check WHERE company=%s
            """, (company,)):
                identifier = item.pop('id')
                customer = item.pop('customer')
                amounts = {field: int(value) for field, value in item.items()}
                if amounts != item:
                    raise ValueError('The refund projection contains fractional minor units.')
                refunds[identifier] = {'customer': customer, **amounts}
            summary[company]['refunds'] = refunds
        if include_custody:
            positions = []
            for item in db.execute("""
                SELECT rep,custody,pending FROM sales_custody_check WHERE company=%s ORDER BY rep COLLATE "C"
            """, (company,)):
                for field in ('custody','pending'):
                    if item[field] != int(item[field]):
                        raise ValueError('The custody projection contains fractional minor units.')
                    item[field] = int(item[field])
                positions.append(item)
            receipts = db.execute("""
                SELECT r.id,r.actor AS rep,r.customer,r.amount FROM receipts r
                JOIN journal j ON j.company=r.company AND j.kind='receipt' AND j.ref=r.id
                WHERE r.company=%s AND j.debit='REP_CUSTODY'
            """, (company,))
            handovers = db.execute("""
                SELECT h.id,h.rep,h.status,h.amount,j.amount AS posted_amount FROM cash_handovers h
                LEFT JOIN journal j ON j.company=h.company AND j.kind='handover' AND j.ref=h.id
                WHERE h.company=%s
            """, (company,))
            summary[company].update(custody=positions,custody_receipts={item.pop('id'):item for item in receipts},
                                    handovers={item.pop('id'):item for item in handovers})
        if include_expenses:
            expenses = db.execute("""
                SELECT e.id,e.category,e.actor,e.source,e.status,e.amount,j.amount AS posted_amount,
                       j.credit AS posted_credit FROM expenses e LEFT JOIN journal j
                  ON j.company=e.company AND j.kind='expense' AND j.ref=e.id WHERE e.company=%s
            """, (company,))
            summary[company]['expenses'] = {item.pop('id'):item for item in expenses}
        if include_purchases:
            summary[company].update(_purchase_projection(db,company,include_supplier_returns=include_supplier_returns))
        if include_supplier_payments:
            summary[company]['supplier_payments'] = _target_supplier_cash(db,company,summary[company]['suppliers'])
        if include_supplier_refunds:
            summary[company]['supplier_refunds'] = _target_supplier_cash(db,company,summary[company]['suppliers'],
                                                                       refund=True)
        if include_supplier_returns:
            documents = {}
            for row in db.execute("""
                SELECT id,receipt,supplier,product,state,qty,amount,posted_amount,invoice_receipt
                FROM sales_supplier_return_check WHERE company=%s
            """, (company,)):
                identifier = row.pop('id')
                if row['state'] == 'billed':
                    summary[company]['suppliers'][row['supplier']] -= row['posted_amount'] or 0
                documents[row['state']+':'+identifier] = row
            summary[company]['supplier_returns'] = documents
        if include_purchase_orders:
            summary[company].update(postgres_purchase_orders.target_metrics(db,company))
        if include_inventory_counts:
            summary[company]['inventory_counts'] = postgres_inventory_counts.target_documents(
                db,company,count_history.get(company,{}),custody_sales=include_custody_sales)
        if include_cash_periods:
            summary[company].update(cash_counts=postgres_cash_periods.target_documents(
                db,company,cash_history.get(company,{})),posting_period=periods.get(company))
        if include_stock_custody:
            summary[company].update(postgres_stock_custody.metrics(db,company,transfers,postgres=True))
        if include_stock_dispatch:
            summary[company]['dispatches'] = postgres_stock_dispatch.metrics(db,company,dispatch,postgres=True)
        if version >= 18:
            summary[company].update(postgres_finance_reports.migration_metrics(db,company,postgres=True))
        if version >= 19:
            summary[company].update(postgres_product_catalog.migration_metrics(db,company,postgres=True))
        if version >= 20:
            summary[company].update(postgres_branding.metrics(db,company,postgres=True))
        if version >= 21:
            summary[company].update(postgres_workflow.metrics(db,company,postgres=True))
        if version >= 22:
            summary[company].update(postgres_teams.metrics(db,company,postgres=True))
        if version >= 23:
            summary[company].update(postgres_contacts.metrics(db,company,postgres=True))
        if version >= 24:
            summary[company].update(postgres_followups.metrics(db,company,postgres=True))
        if version >= 25:
            summary[company].update(postgres_location.metrics(db,company,postgres=True))
        if version >= 26:
            summary[company].update(postgres_quotations.metrics(db,company,postgres=True))
    return summary


def _session_plan(db, fresh_sessions):
    if not fresh_sessions:
        return {}
    count = storage.one(db,'SELECT COUNT(*) FROM sessions')[0]
    return {'session_policy':{'mode':'fresh_login','source_rows_excluded':count}}


def preflight(source, *, fresh_sessions=False, include_returns=False, include_refunds=False, include_custody=False, include_expenses=False, include_purchases=False, include_supplier_payments=False, include_supplier_returns=False, include_supplier_refunds=False, include_purchase_orders=False, include_inventory_counts=False, include_cash_periods=False, include_stock_custody=False, include_stock_dispatch=False, include_custody_sales=False, include_finance_reports=False, include_product_catalog=False, include_company_branding=False, include_workflow=False, include_sales_teams=False, include_customer_contacts=False, include_followups=False, include_visit_location=False, include_quotations=False, include_notification_reads=False, include_appearance_preferences=False, include_push_history=False):
    version = _selected_version(include_returns,include_refunds,include_custody,include_expenses,include_purchases,
                                include_supplier_payments,include_supplier_returns,include_supplier_refunds,include_purchase_orders,include_inventory_counts,include_cash_periods,include_stock_custody,include_stock_dispatch,include_custody_sales,include_finance_reports,include_product_catalog,include_company_branding,include_workflow,include_sales_teams,include_customer_contacts,include_followups,include_visit_location,include_quotations,include_notification_reads,include_appearance_preferences,include_push_history)
    tables = tables_for_version(version)
    with migration.open_snapshot(source,tables,supported_versions=migration.SCOPED_SQLITE_VERSIONS) as before:
        migration.require_no_unmapped_location(before)
        expected = source_metrics(before,fresh_sessions=fresh_sessions,include_returns=include_returns,include_refunds=include_refunds,
                                  include_custody=include_custody,include_expenses=include_expenses,include_purchases=include_purchases,include_supplier_payments=include_supplier_payments,include_supplier_returns=include_supplier_returns,include_supplier_refunds=include_supplier_refunds,
                                  include_purchase_orders=include_purchase_orders,include_inventory_counts=include_inventory_counts,
                                  include_cash_periods=include_cash_periods,
                                  include_stock_custody=include_stock_custody,include_stock_dispatch=include_stock_dispatch,include_custody_sales=include_custody_sales,include_finance_reports=include_finance_reports,include_product_catalog=include_product_catalog,include_company_branding=include_company_branding,include_workflow=include_workflow,include_sales_teams=include_sales_teams,include_customer_contacts=include_customer_contacts,include_followups=include_followups,include_visit_location=include_visit_location,include_quotations=include_quotations,include_notification_reads=include_notification_reads,include_appearance_preferences=include_appearance_preferences,include_push_history=include_push_history)
        return {'status':'dry_run','source_schema':storage.schema_version(before),'companies':expected,
                **migration.manifest(before,tables=tables),**_session_plan(before,fresh_sessions)}


def apply_snapshot(source, dsn, schema, *, fresh_sessions=False, include_returns=False, include_refunds=False, include_custody=False, include_expenses=False, include_purchases=False, include_supplier_payments=False, include_supplier_returns=False, include_supplier_refunds=False, include_purchase_orders=False, include_inventory_counts=False, include_cash_periods=False, include_stock_custody=False, include_stock_dispatch=False, include_custody_sales=False, include_finance_reports=False, include_product_catalog=False, include_company_branding=False, include_workflow=False, include_sales_teams=False, include_customer_contacts=False, include_followups=False, include_visit_location=False, include_quotations=False, include_notification_reads=False, include_appearance_preferences=False, include_push_history=False):
    version = _selected_version(include_returns,include_refunds,include_custody,include_expenses,include_purchases,
                                include_supplier_payments,include_supplier_returns,include_supplier_refunds,include_purchase_orders,include_inventory_counts,include_cash_periods,include_stock_custody,include_stock_dispatch,include_custody_sales,include_finance_reports,include_product_catalog,include_company_branding,include_workflow,include_sales_teams,include_customer_contacts,include_followups,include_visit_location,include_quotations,include_notification_reads,include_appearance_preferences,include_push_history)
    tables = tables_for_version(version)
    with migration.open_snapshot(source,tables,supported_versions=migration.SCOPED_SQLITE_VERSIONS) as before:
        migration.require_no_unmapped_location(before)
        expected = source_metrics(before,fresh_sessions=fresh_sessions,include_returns=include_returns,include_refunds=include_refunds,
                                  include_custody=include_custody,include_expenses=include_expenses,include_purchases=include_purchases,include_supplier_payments=include_supplier_payments,include_supplier_returns=include_supplier_returns,include_supplier_refunds=include_supplier_refunds,
                                  include_purchase_orders=include_purchase_orders,include_inventory_counts=include_inventory_counts,
                                  include_cash_periods=include_cash_periods,
                                  include_stock_custody=include_stock_custody,include_stock_dispatch=include_stock_dispatch,include_custody_sales=include_custody_sales,include_finance_reports=include_finance_reports,include_product_catalog=include_product_catalog,include_company_branding=include_company_branding,include_workflow=include_workflow,include_sales_teams=include_sales_teams,include_customer_contacts=include_customer_contacts,include_followups=include_followups,include_visit_location=include_visit_location,include_quotations=include_quotations,include_notification_reads=include_notification_reads,include_appearance_preferences=include_appearance_preferences,include_push_history=include_push_history)

        def compare(db):
            actual = target_metrics(db,include_returns=include_returns,include_refunds=include_refunds,
                                    include_custody=include_custody,include_expenses=include_expenses,include_purchases=include_purchases,include_supplier_payments=include_supplier_payments,include_supplier_returns=include_supplier_returns,include_supplier_refunds=include_supplier_refunds,
                                  include_purchase_orders=include_purchase_orders,include_inventory_counts=include_inventory_counts,
                                  include_cash_periods=include_cash_periods,
                                  include_stock_custody=include_stock_custody,include_stock_dispatch=include_stock_dispatch,include_custody_sales=include_custody_sales,include_finance_reports=include_finance_reports,include_product_catalog=include_product_catalog,include_company_branding=include_company_branding,include_workflow=include_workflow,include_sales_teams=include_sales_teams,include_customer_contacts=include_customer_contacts,include_followups=include_followups,include_visit_location=include_visit_location,include_quotations=include_quotations,include_notification_reads=include_notification_reads,include_appearance_preferences=include_appearance_preferences,include_push_history=include_push_history)
            if actual != expected:
                raise ValueError('PostgreSQL sales metrics differ from the SQLite dry run.')
            return {'companies':actual}

        session_plan = _session_plan(before,fresh_sessions)
        result = migration.import_tables(before,dsn,schema,tables=tables,target_version=version,
                                         max_target_version=max(3,version),verify=compare)
        return {**result,**session_plan}


def main():
    parser = argparse.ArgumentParser(description='MADAR synthetic main-warehouse sales pilot')
    sub = parser.add_subparsers(dest='action',required=True)
    dry_run = sub.add_parser('dry-run')
    apply = sub.add_parser('apply')
    for command in (dry_run, apply):
        command.add_argument('source')
        scope = command.add_mutually_exclusive_group()
        scope.add_argument('--returns',action='store_true',help='Include received main-warehouse returns (004).')
        scope.add_argument('--refunds',action='store_true',help='Include returns and main-cash customer refunds (005).')
        scope.add_argument('--custody',action='store_true',help='Include representative receipts and handovers (006).')
        scope.add_argument('--expenses',action='store_true',help='Include cash and custody expenses (007).')
        scope.add_argument('--purchases',action='store_true',help='Include direct purchase receipts and supplier invoices (008).')
        scope.add_argument('--supplier-payments',action='store_true',help='Include supplier payments from main cash (009).')
        scope.add_argument('--supplier-returns',action='store_true',help='Include billed and unbilled supplier returns (010).')
        scope.add_argument('--supplier-refunds',action='store_true',help='Include cash refunds from suppliers (011).')
        scope.add_argument('--purchase-orders',action='store_true',help='Include purchase orders and partial receipts (012).')
        scope.add_argument('--inventory-counts',action='store_true',help='Include main-warehouse counts and adjustments (013).')
        scope.add_argument('--cash-periods',action='store_true',help='Include cash counts and posting periods (014).')
        scope.add_argument('--stock-custody',action='store_true',help='Include stock custody and direct transfers (015).')
        scope.add_argument('--stock-dispatch',action='store_true',help='Include stock shipments, receipts and losses (016).')
        scope.add_argument('--custody-sales',action='store_true',help='Include custody sales, returns and counts (017).')
        scope.add_argument('--finance-reports',action='store_true',help='Include company chart names and ledger reports (018).')
        scope.add_argument('--product-catalog',action='store_true',help='Include company categories and product settings (019).')
        scope.add_argument('--company-branding',action='store_true',help='Include company identity and logo (020).')
        scope.add_argument('--workflow',action='store_true',help='Include workflow drafts and pinned order versions (021).')
        scope.add_argument('--sales-teams',action='store_true',help='Include sales teams and historical order attribution (022).')
        scope.add_argument('--customer-contacts',action='store_true',help='Include customer contact fields and revisions (023).')
        scope.add_argument('--followups',action='store_true',help='Include follow-ups, policies, weekly plans and visits (024).')
        scope.add_argument('--visit-location',action='store_true',help='Include visit location sites, policy and checks (025).')
        command.add_argument('--fresh-sessions',action='store_true',
                             help='Exclude source sessions explicitly; users sign in again on a fresh runtime.')
        scope.add_argument('--push-history',action='store_true',help='Archive Push history without credentials (029).')
        scope.add_argument('--appearance-preferences',action='store_true',help='Include user display preferences (028).')
        scope.add_argument('--notification-reads',action='store_true',help='Include per-user notification read markers (027).')
        scope.add_argument('--quotations',action='store_true',help='Include quotations and converted order references (026).')
    apply.add_argument('--synthetic',action='store_true',required=True,
                       help='Confirm the source and target contain synthetic test data only.')
    args = parser.parse_args()
    try:
        if args.action == 'dry-run':
            result = preflight(args.source,include_returns=args.returns,include_refunds=args.refunds,
                               include_custody=args.custody,include_expenses=args.expenses,include_purchases=args.purchases,include_supplier_payments=args.supplier_payments,include_supplier_returns=args.supplier_returns,include_supplier_refunds=args.supplier_refunds,
                               include_purchase_orders=args.purchase_orders,include_inventory_counts=args.inventory_counts,
                               include_cash_periods=args.cash_periods,include_stock_custody=args.stock_custody,include_stock_dispatch=args.stock_dispatch,include_custody_sales=args.custody_sales,include_finance_reports=args.finance_reports,include_product_catalog=args.product_catalog,include_company_branding=args.company_branding,include_workflow=args.workflow,include_sales_teams=args.sales_teams,include_customer_contacts=args.customer_contacts,include_followups=args.followups,include_visit_location=args.visit_location,include_quotations=args.quotations,include_notification_reads=args.notification_reads,include_appearance_preferences=args.appearance_preferences,
                               fresh_sessions=args.fresh_sessions,include_push_history=args.push_history)
        else:
            from madar import postgres_storage as postgres

            try:
                result = apply_snapshot(args.source,os.environ.get('MADAR_POSTGRES_DSN'),
                                        os.environ.get('MADAR_POSTGRES_SCHEMA'),include_returns=args.returns,
                                        include_refunds=args.refunds,include_custody=args.custody,include_expenses=args.expenses,include_purchases=args.purchases,include_supplier_payments=args.supplier_payments,include_supplier_returns=args.supplier_returns,include_supplier_refunds=args.supplier_refunds,
                               include_purchase_orders=args.purchase_orders,include_inventory_counts=args.inventory_counts,
                               include_cash_periods=args.cash_periods,include_stock_custody=args.stock_custody,include_stock_dispatch=args.stock_dispatch,include_custody_sales=args.custody_sales,include_finance_reports=args.finance_reports,include_product_catalog=args.product_catalog,include_company_branding=args.company_branding,include_workflow=args.workflow,include_sales_teams=args.sales_teams,include_customer_contacts=args.customer_contacts,include_followups=args.followups,include_visit_location=args.visit_location,include_quotations=args.quotations,include_notification_reads=args.notification_reads,include_appearance_preferences=args.appearance_preferences,
                               fresh_sessions=args.fresh_sessions,include_push_history=args.push_history)
            except postgres.DatabaseError as error:
                parser.exit(1,json.dumps({'status':'blocked','reason':f'PostgreSQL {postgres.error_kind(error)}'})+'\n')
    except ValueError as error:
        parser.exit(1,json.dumps({'status':'blocked','reason':str(error)})+'\n')
    except (OSError, storage.DatabaseError):
        parser.exit(1,'{"status":"blocked","reason":"SQLite snapshot could not be read or validated."}\n')
    except ModuleNotFoundError:
        parser.exit(1,'{"status":"blocked","reason":"Install the optional PostgreSQL driver."}\n')
    print(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2))


if __name__ == '__main__':
    main()
