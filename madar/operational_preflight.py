"""SQLite financial and inventory dry run before mapping to PostgreSQL."""

import argparse
import json
from collections import Counter, defaultdict
from datetime import date, datetime
from graphlib import CycleError, TopologicalSorter
from sqlite3 import Row

from madar import core, reconciliation, stock_reconciliation, storage, supplier_accounts, treasury, financial_wallets
from madar.postgres_migration import TIMESTAMP, open_snapshot, SUPPORTED_SQLITE_VERSIONS


FINANCE_TABLES = (
    'journal', 'company_account_names', 'posting_period_locks', 'customers', 'receipts',
    'customer_refunds', 'cash_handovers', 'cash_counts', 'cash_count_reviews', 'expenses',
    'expense_categories', 'suppliers', 'supplier_invoices', 'supplier_invoice_receipts',
    'supplier_payments', 'supplier_refunds', 'supplier_returns',
)
STOCK_TABLES = (
    'products', 'product_settings', 'product_categories', 'product_reference_costs',
    'orders', 'order_reference_costs', 'moves', 'sales_returns', 'inventory_openings',
    'inventory_counts', 'inventory_count_reviews', 'stock_custody', 'stock_transfers',
    'stock_transfer_settings', 'stock_dispatches', 'stock_dispatch_movements', 'stock_dispatch_incidents',
    'stock_dispatch_overdue_alerts', 'purchase_documents', 'purchase_document_lines',
    'purchase_orders', 'purchase_order_receipts', 'supplier_receipts', 'unbilled_supplier_returns',
)
DERIVED_VIEWS = (
    'account_entries', 'main_stock', 'stock_in_transit', 'stock_dispatch_progress', 'supplier_receipt_quantities',
)
ROWID_DEPENDENCIES = {
    'journal':'account_entries, posting history and cash-count reference',
    'inventory_counts':'latest count selection',
    'stock_transfers':'transfer history tie-breaker',
    'moves':'inventory movement fallback order',
    'sales_returns':'inventory movement fallback order',
    'inventory_count_reviews':'inventory movement fallback order',
    'supplier_receipts':'inventory movement fallback order',
    'supplier_returns':'inventory movement fallback order',
    'unbilled_supplier_returns':'inventory movement fallback order',
    'stock_dispatch_incidents':'inventory movement fallback order',
}
TIMESTAMPS = {'created','posted_at','reviewed_at','received_at','cancelled_at','cutoff_utc','changed_at'}
DATES = {'expected_on','expected_delivery_on','closed_through'}
MONEY = {'amount','total','price','unit_cost'}
QUANTITIES = {'qty','quantity','stock','reserved','sellable_qty','settled_qty'}
SQLITE_TYPES = {'INTEGER':(int,), 'TEXT':(str,), 'REAL':(int,float), 'BLOB':(bytes,)}


def identifier(name):
    return '"'+name.replace('"','""')+'"'


def semantic(table, column, source_type):
    if column in MONEY or (table == 'cash_counts' and column in ('counted','expected')):
        return 'minor_units', 'BIGINT'
    if column in QUANTITIES or (table == 'inventory_counts' and column in ('counted','expected')):
        return 'integer_quantity', 'BIGINT'
    if column in TIMESTAMPS:
        return 'utc_timestamp', 'TIMESTAMPTZ'
    if column in DATES:
        return 'calendar_date', 'DATE'
    return 'stored_value', {'INTEGER':'BIGINT','TEXT':'TEXT','REAL':'DOUBLE PRECISION','BLOB':'BYTEA'}.get(source_type)


def table_mapping(db, table):
    columns = []
    for row in db.execute(f'PRAGMA table_info({identifier(table)})'):
        _, name, source_type, required, default, key_position = row
        meaning, target_hint = semantic(table,name,source_type)
        columns.append({'name':name, 'sqlite_type':source_type, 'postgres_type_hint':target_hint,
                        'meaning':meaning,'required':bool(required or key_position),
                        'has_default':default is not None,'primary_key_position':key_position})
    if not columns:
        raise ValueError(f'Missing source table {table}.')
    references = {}
    for key, _, parent, child_column, parent_column, update, delete, _ in db.execute(
            f'PRAGMA foreign_key_list({identifier(table)})'):
        foreign_key = references.setdefault(key,{'table':parent,'columns':[], 'target_columns':[],
                                                 'on_update':update,'on_delete':delete})
        foreign_key['columns'].append(child_column)
        foreign_key['target_columns'].append(parent_column)
    return {'columns':columns,'foreign_keys':list(references.values())}


def schema_mapping(db):
    actual_tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    mapped = {}
    remaining = set(FINANCE_TABLES+STOCK_TABLES)
    remaining.update(actual_tables & {'financial_wallets','financial_allocations'})
    while remaining:
        table = min(remaining)
        remaining.remove(table)
        if table not in actual_tables:
            raise ValueError(f'Missing source table {table}.')
        mapped[table] = table_mapping(db,table)
        remaining.update(fk['table'] for fk in mapped[table]['foreign_keys'] if fk['table'] not in mapped)
    graph = {table:sorted({fk['table'] for fk in mapped[table]['foreign_keys'] if fk['table']!=table})
             for table in sorted(mapped)}
    cycle = []
    try:
        dependency_order = list(TopologicalSorter(graph).static_order())
    except CycleError as error:
        dependency_order = []
        cycle = error.args[1]
    self_references = [table for table in sorted(mapped)
                       if any(fk['table']==table for fk in mapped[table]['foreign_keys'])]
    field_issues = [{'table':table,'column':column['name'],'issue':'unsupported_declared_type'}
                    for table in sorted(mapped) for column in mapped[table]['columns']
                    if column['postgres_type_hint'] is None
                    or (column['meaning'] in ('minor_units','integer_quantity') and column['sqlite_type']!='INTEGER')]
    return {'tables':mapped,'dependency_order':dependency_order,'dependency_cycle':cycle,
            'self_references':self_references,'derived_views':list(DERIVED_VIEWS),
            'rowid_dependencies':ROWID_DEPENDENCIES,'field_issues':field_issues}


def problem(column, value):
    if value is None:
        return 'required_null' if column['required'] else None
    kind = column['sqlite_type']
    if kind not in SQLITE_TYPES or (column['meaning'] in ('minor_units','integer_quantity') and kind!='INTEGER'):
        return 'unsupported_declared_type'
    if type(value) not in SQLITE_TYPES[kind]:
        return 'storage_type_mismatch'
    if isinstance(value,str) and '\x00' in value:
        return 'incompatible_text'
    try:
        if column['meaning'] == 'utc_timestamp':
            if not TIMESTAMP.fullmatch(value):
                return 'invalid_timestamp'
            datetime.fromisoformat(value)
        elif column['meaning'] == 'calendar_date' and date.fromisoformat(value).isoformat() != value:
            return 'invalid_calendar_date'
    except (TypeError, ValueError, OverflowError):
        return 'invalid_timestamp' if column['meaning']=='utc_timestamp' else 'invalid_calendar_date'
    return None


def profile(db, mapping):
    scoped = defaultdict(Counter)
    shared = {}
    issues = defaultdict(Counter)
    for table, info in mapping['tables'].items():
        columns = info['columns']
        names = [column['name'] for column in columns]
        scope = names.index('company') if 'company' in names else None
        if table == 'companies':
            scope = names.index('id')
        info['company_scope_column'] = names[scope] if scope is not None else None
        select = ','.join(map(identifier,names))
        count = 0
        unscoped = 0
        for count, row in enumerate(db.execute(f'SELECT {select} FROM {identifier(table)}'),1):
            company = row[scope] if scope is not None and isinstance(row[scope],str) else None
            if company is not None:
                scoped[company][table] += 1
            else:
                unscoped += 1
            for column, value in zip(columns,row):
                issue = problem(column,value)
                if issue:
                    issues[company][(table,column['name'],issue)] += 1
        info['source_rows'] = count
        if scope is None or unscoped:
            shared[table] = unscoped
    return scoped, shared, issues


def issues_list(issues):
    return [{'table':table,'column':column,'issue':issue,'rows':count}
            for (table,column,issue), count in sorted(issues.items())]


def company_finance(db, company):
    accounts = defaultdict(lambda: {'debit':0,'credit':0})
    entries = 0
    for entries, (debit, credit, amount) in enumerate(db.execute(
            'SELECT debit,credit,amount FROM journal WHERE company=?', (company,)),1):
        accounts[debit]['debit'] += amount
        accounts[credit]['credit'] += amount
    customers = core.rows(db, """
        SELECT c.id,COALESCE(SUM(e.debit-e.credit),0) AS balance
        FROM customers c LEFT JOIN account_entries e ON e.company=c.company AND e.customer=c.id
        WHERE c.company=? GROUP BY c.id ORDER BY c.id""", company)
    suppliers = [dict(row) for row in db.execute(supplier_accounts.ENTRIES+"""
        SELECT s.id,COALESCE(SUM(e.signed_amount),0) AS balance
        FROM suppliers s LEFT JOIN entries e ON e.supplier=s.id
        WHERE s.company=:company GROUP BY s.id ORDER BY s.id""", {'company':company})]
    custody = sorted(({key:row[key] for key in ('rep','custody','pending')}
                      for row in treasury.balances(db,company)), key=lambda row:row['rep'])
    cash = treasury.cash_balance(db,company)
    comparison = {'AR':sum(row['balance'] for row in customers),
                  'AP':-sum(row['balance'] for row in suppliers),
                  'REP_CUSTODY':sum(row['custody'] for row in custody)}
    differences = []
    for account, subledger in comparison.items():
        ledger = accounts[account]['debit']-accounts[account]['credit']
        if subledger != ledger:
            differences.append({'account':account,'ledger_debit_minus_credit':ledger,
                                'subledger_debit_minus_credit':subledger})
    return {'journal_entries':entries,'accounts':dict(sorted(accounts.items())),
            'customers':customers,'suppliers':suppliers,'rep_custody':custody,'cash':cash,
            'subledger_differences':differences}



def wallet_reconciliation(db, company):
    # These tables were introduced in v55. Older snapshots remain supported.
    if not storage.has_table(db, 'financial_wallets') or not storage.has_table(db, 'financial_allocations'):
        return {'status':'not_applicable','findings':[], 'balances':[]}
    wallets = financial_wallets.balances(db, company)
    valid = {w['id'] for w in wallets}
    findings = []
    for row in core.rows(db, """SELECT a.id,a.source,a.destination,a.amount,a.receipt,
                r.id AS receipt_id,r.amount AS receipt_amount,
                (SELECT COUNT(*) FROM journal j WHERE j.company=a.company AND j.kind='receipt'
                 AND j.ref=a.receipt AND j.debit='CASH' AND j.credit='AR' AND j.amount=a.amount) AS cash_postings
           FROM financial_allocations a LEFT JOIN receipts r ON r.company=a.company AND r.id=a.receipt
          WHERE a.company=? ORDER BY a.id""", company):
        if row['source'] not in valid or row['destination'] not in valid:
            findings.append({'kind':'unknown_wallet_endpoint','allocation':row['id']})
        if row['receipt'] is not None and (row['source']!='main' or row['destination']=='main'
                or row['receipt_id'] is None or row['receipt_amount']!=row['amount'] or row['cash_postings']!=1):
            findings.append({'kind':'invalid_receipt_allocation','allocation':row['id']})
    # Main may historically be negative in a company without wallet allocations.
    # Report it for review only when the new allocation subledger is in use.
    allocated = core.one(db,'SELECT 1 FROM financial_allocations WHERE company=? LIMIT 1',company)
    if allocated:
        for w in wallets:
            if w['balance'] < 0:
                findings.append({'kind':'negative_wallet_balance','wallet':w['id'],'balance':w['balance']})
    return {'status':'review_required' if findings else 'consistent','findings':findings,
            'balances':[{k:w[k] for k in ('id','balance')} for w in wallets]}

def company_inventory(db, company):
    return {
        'products':core.rows(db, '''
            SELECT p.id,p.stock,p.reserved,m.stock AS main_stock,m.reserved AS main_reserved,
                   COALESCE(t.qty,0) AS in_transit
              FROM products p JOIN main_stock m ON m.company=p.company AND m.product=p.id
              LEFT JOIN stock_in_transit t ON t.company=p.company AND t.product=p.id
             WHERE p.company=? ORDER BY p.id''', company),
        'rep_positions':core.rows(db, '''
            SELECT rep,product,stock,reserved FROM stock_custody
             WHERE company=? ORDER BY rep,product''', company),
    }


def company_report(db, company, counts, issues, *, shared_problems):
    result = {'company':company, 'table_counts':dict(counts), 'source_issues':issues_list(issues)}
    if issues or shared_problems:
        return {**result,'status':'review_required','metrics':None,'reconciliation':None}
    finance = company_finance(db,company)
    financial_check = reconciliation.report(db,company,'owner','')
    stock_check = stock_reconciliation.report(db,company,'owner','')
    wallets = wallet_reconciliation(db,company)
    result['metrics'] = {'finance_minor_units':finance,'inventory_units':company_inventory(db,company)}
    result['reconciliation'] = {
        'wallets':wallets,
        'finance':{'findings':financial_check['count'],'by_kind':financial_check['counts'],
                   'examples':financial_check['issues']},
        'inventory':{'differences':stock_check['difference_count'],'unknown_openings':stock_check['unknown_openings'],
                     'by_kind':stock_check['counts'],
                     'examples':[{key:value for key,value in issue.items() if key not in ('product_name','location_email')}
                                 for issue in stock_check['issues']]},
    }
    needs_review = financial_check['count'] or stock_check['count'] or finance['subledger_differences'] or wallets['findings']
    return {**result,'status':'review_required' if needs_review else 'consistent'}


def snapshot_report(db):
    db.row_factory = Row
    mapping = schema_mapping(db)
    counts, shared_counts, issues = profile(db,mapping)
    shared_issues = issues_list(issues[None])
    shared_problems = bool(shared_issues or mapping['field_issues'] or mapping['dependency_cycle'])
    companies = [company_report(db,row[0],counts[row[0]],issues[row[0]],shared_problems=shared_problems)
                 for row in db.execute('SELECT id FROM companies ORDER BY id COLLATE BINARY')]
    needs_review = shared_problems or any(company['status']=='review_required' for company in companies)
    return {'status':'review_required' if needs_review else 'consistent',
            'source_schema':db.execute('PRAGMA user_version').fetchone()[0],'mode':'sqlite_operational_dry_run','mapping':mapping,
            'shared_table_counts':shared_counts,'shared_source_issues':shared_issues,'companies':companies}


def preflight(source):
    # Operational reconciliation is read-only and is not an import readiness
    # certificate. Allow the current app schema here, not in PostgreSQL import.
    versions = tuple(sorted(set(SUPPORTED_SQLITE_VERSIONS + (len(core.MIGRATIONS),))))
    with open_snapshot(source, supported_versions=versions) as db:
        report = snapshot_report(db)
        report['postgres_snapshot_schema_supported'] = report['source_schema'] in SUPPORTED_SQLITE_VERSIONS
        report['coverage'] = 'finance_inventory_wallet_reconciliation_not_full_migration'
        return report


def main():
    parser = argparse.ArgumentParser(description='MADAR read-only financial and stock migration preflight')
    parser.add_argument('source')
    args = parser.parse_args()
    try:
        result = preflight(args.source)
    except ValueError as error:
        parser.exit(1,json.dumps({'status':'blocked','reason':str(error)})+'\n')
    except (OSError, storage.DatabaseError):
        parser.exit(1,'{"status":"blocked","reason":"SQLite snapshot could not be read or reconciled."}\n')
    print(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2))
    return 2 if result['status']=='review_required' else 0


if __name__ == '__main__':
    raise SystemExit(main())
