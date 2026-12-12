"""Isolated staff procurement routing using the existing business services."""
from contextlib import closing
import re
from madar import core, master_access, procurement, purchase_documents, purchase_orders, supplier_accounts, supplier_returns
from madar import postgres_storage as pg, postgres_transactions as tx, postgres_write

READS={
    '/procurement':procurement.workspace,
    '/purchase-orders':purchase_orders.workspace,
    '/purchase-documents':purchase_documents.workspace,
    '/supplier-balances':supplier_accounts.overview,
}
SUPPLIER_READ=re.compile(r'/suppliers/([a-f0-9-]+)/(statement|uninvoiced-receipts)')
WRITES={
    '/suppliers':procurement.add_supplier,
    '/supplier-receipts':procurement.receive,
    '/purchase-orders':purchase_orders.create,
    '/purchase-documents':purchase_documents.create,
}
ACTIONS=(
    (re.compile(r'/purchase-orders/([a-f0-9-]+)/receive'),purchase_orders.receive),
    (re.compile(r'/purchase-orders/([a-f0-9-]+)/cancel'),purchase_orders.cancel),
    (re.compile(r'/purchase-documents/([a-f0-9-]+)/schedule'),purchase_documents.reschedule),
    (re.compile(r'/supplier-receipts/([a-f0-9-]+)/invoice'),supplier_accounts.invoice),
    (re.compile(r'/suppliers/([a-f0-9-]+)/invoices'),supplier_accounts.consolidated_invoice),
    (re.compile(r'/suppliers/([a-f0-9-]+)/payments'),supplier_accounts.pay),
    (re.compile(r'/suppliers/([a-f0-9-]+)/refunds'),supplier_accounts.refund),
    (re.compile(r'/supplier-receipts/([a-f0-9-]+)/returns'),supplier_returns.post),
    (re.compile(r'/supplier-receipts/([a-f0-9-]+)/unbilled-returns'),supplier_returns.post_unbilled),
)


def read_route(route):
    return route in READS or SUPPLIER_READ.fullmatch(route or '') is not None


def read(db,company,role,access,route,query):
    if not access['modules']['procurement']:
        raise core.Problem(403,'module_disabled')
    if route in READS:
        return READS[route](db,company,role,query,postgres=True)
    match=SUPPLIER_READ.fullmatch(route)
    handler=supplier_accounts.statement if match[2]=='statement' else supplier_accounts.uninvoiced_receipts
    return handler(db,company,role,match[1],query,postgres=True)


def operation(route):
    if route in WRITES:
        return WRITES[route],()
    for pattern,handler in ACTIONS:
        match=pattern.fullmatch(route or '')
        if match:
            return handler,match.groups()
    return None


def command(db,company,actor,key,route,data,*,scoped):
    role=postgres_write._require_member(db,company,actor,*(
        ('owner',) if route=='/suppliers' else ('owner','accountant')))
    if not isinstance(data,dict):
        raise core.Problem(400,'invalid_procurement_fields')
    master_access.require_command(tx.effective_access(db,company,actor,role),route,data)
    handler,args=operation(route)
    user={'id':actor}
    return core.command(db,company,user,key,route,data,
                        lambda:handler(db,company,user,*args,data,postgres=True,scoped=scoped),backend=pg)


def write_staged(dsn,schema,company,actor,key,route,data):
    tx._test_scope(dsn,schema)
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        tx._lock_runtime(db,schema)
        return command(db,company,actor,key,route,data,scoped=False)
