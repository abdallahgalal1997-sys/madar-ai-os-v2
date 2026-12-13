"""SQL dialect and audit/sequence adapters for the shared procurement engines."""
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from madar import core

# Only fixed internal SQL statements use this adapter; values remain parameters.
QUANTITIES = """(SELECT company,id,invoiceable_qty,remaining_qty,
    unbilled_returned+billed_returned AS returned_qty FROM sales_purchase_receipt_check)"""


def execute(db, statement, params=(), *, postgres=False):
    if postgres:
        statement = statement.replace('a.rowid DESC','a.created DESC,a.id DESC') if 'financial_allocations a' in statement else statement
        statement = statement.replace('.rowid','.source_sequence').replace(
            'supplier_receipt_quantities',QUANTITIES).replace(
            'instr(lower(s.name),lower(:search))','strpos(lower(s.name),lower(:search))')
        if isinstance(params,dict):
            statement = re.sub(r':([a-z_]+)\b',lambda m: f'%({m[1]})s'+(
                '::date' if m[1]=='today' else ''),statement)
        else:
            statement = statement.replace('?','%s')
    return db.execute(statement,params)


def normalize(row):
    result = dict(row)
    for key,value in result.items():
        if isinstance(value,datetime):
            result[key]=value.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
        elif isinstance(value,date):
            result[key]=value.isoformat()
        elif isinstance(value,Decimal):
            if value != value.to_integral_value():
                raise ValueError('Non-integral procurement quantity or minor units')
            result[key]=int(value)
    return result


def rows(db,statement,params=(),*,postgres=False):
    return [normalize(row) for row in execute(db,statement,params,postgres=postgres)]


def one(db,statement,params=(),*,postgres=False):
    row=execute(db,statement,params,postgres=postgres).fetchone()
    return normalize(row) if row is not None else None


def scalar(db,statement,params=(),*,postgres=False):
    row=one(db,statement,params,postgres=postgres)
    return next(iter(row.values()))


def insert(db,table,fields,values,*,postgres=False,scoped=False):
    # Relation and fields are internal constants, never user input.
    if postgres and table in ('supplier_receipts','supplier_invoices','purchase_orders','supplier_payments','supplier_refunds','supplier_returns','unbilled_supplier_returns','cash_counts','cash_handovers','expenses','visits'):
        from madar import postgres_transactions as tx
        seq=tx._sale_sequence(db,values[0],table,scoped)
        if seq is None:
            seq=scalar(db,'SELECT COALESCE(MAX(source_sequence),0)+1 FROM '+table,postgres=True)
        fields=(*fields,'created','source_sequence')
        values=(*values,db.execute("SELECT date_trunc('second',clock_timestamp()) AS created").fetchone()['created'],seq)
    elif postgres and table in ('purchase_documents','cash_count_reviews','customer_followups'):
        fields=(*fields,'created')
        values=(*values,db.execute("SELECT date_trunc('second',clock_timestamp()) AS created").fetchone()['created'])
    if postgres and table in ('purchase_orders','purchase_documents'):
        fields=(*fields,'schedule_revision')
        values=(*values,0)
    return execute(db,'INSERT INTO '+table+' ('+','.join(fields)+') VALUES ('+
                   ','.join('?' for _ in fields)+')',values,postgres=postgres)


def audit(db,company,user,action,subject,payload=None,*,postgres=False):
    if postgres:
        from madar import postgres_storage as pg
        return core.audit(db,company,user['id'],action,subject,payload,backend=pg)
    return core.audit(db,company,user['id'],action,subject,payload)

def post_journal(db,company,kind,ref,debit,credit,amount,*,postgres=False,scoped=False):
    if postgres:
        from madar import postgres_transactions as tx, postgres_write, financial_wallets
        if credit=='CASH':
            financial_wallets.guard_cash_credit(db,company,amount,postgres=True)
        postgres_write._post_journal(db,company,kind,ref,debit,credit,amount,
                                     sequence=tx._sale_sequence(db,company,'journal',scoped))
    else:
        core.post_journal(db,company,kind,ref,debit,credit,amount)
