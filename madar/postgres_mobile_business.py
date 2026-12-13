"""Staged representative business queue contract, shared command engine only."""
from functools import partial
from uuid import UUID

from madar import core, master_access, postgres_field, postgres_storage as pg
from madar import postgres_transactions as tx, postgres_write

LIMIT = 200
ROUTES = {'order': '/sales-documents/orders', 'collection': '/customers/placeholder/receipts',
          'followup': '/followups'}


def _uuid(value):
    try:
        if not isinstance(value,str) or str(UUID(value)) != value:
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        raise core.Problem(400,'invalid_mobile_operation_id')
    return value


def _allowed(access,route):
    try:
        master_access.require_command(access,route,{})
        return True
    except core.Problem:
        return False


def context(db,company,user,role,access):
    core.require_role(role,'rep')
    if access['read'] is not None:
        raise core.Problem(403,'profile_read_denied')
    allowed=[kind for kind,route in ROUTES.items() if _allowed(access,route)]
    customers=pg.rows(db,'''SELECT c.id,c.name,COALESCE(cc.price_tier,'standard') AS price_tier
        FROM customers c LEFT JOIN commercial_customers cc ON cc.company=c.company AND cc.customer=c.id
        WHERE c.company=%s AND c.rep=%s ORDER BY c.name,c.id LIMIT %s''',company,user['id'],LIMIT+1) if allowed else []
    products=pg.rows(db,'''SELECT p.id,p.name,p.price,cp.wholesale_price,cp.retail_price
        FROM products p LEFT JOIN product_settings s ON s.company=p.company AND s.product=p.id
        LEFT JOIN commercial_products cp ON cp.company=p.company AND cp.product=p.id
        WHERE p.company=%s AND COALESCE(s.active,1)=1 ORDER BY p.name,p.id LIMIT %s''',company,LIMIT+1) if 'order' in allowed else []
    return {'company':company,'account_id':user['id'],'account':user['email'],'operations':allowed,
            'customers':customers[:LIMIT],'products':products[:LIMIT],
            'truncated':len(customers)>LIMIT or len(products)>LIMIT}


def command(writer,company,actor,key,envelope):
    if not isinstance(envelope,dict) or set(envelope)!={'operation_id','account_id','kind','data'}:
        raise core.Problem(400,'invalid_mobile_operation')
    operation=_uuid(envelope['operation_id'])
    if operation!=key:
        raise core.Problem(400,'idempotency_key_required')
    if _uuid(envelope['account_id'])!=actor:
        raise core.Problem(403,'mobile_account_mismatch')
    kind=envelope['kind'];data=envelope['data']
    if not isinstance(kind,str) or kind not in ROUTES or not isinstance(data,dict):
        raise core.Problem(400,'invalid_mobile_operation')
    if writer is None:
        raise core.Problem(503,'postgres_staging_unavailable')
    # Same company-bound writer lease, lock order, and permission checks as staff.
    # Recheck rep role inside the lock: a role change must not turn a custody
    # collection queued by a rep into an office cash receipt.
    with writer.locked_company(company) as db:
        postgres_write._require_member(db,company,actor,'rep')
        if kind=='order':
            if 'receipt_amount' in data:
                raise core.Problem(400,'mobile_independent_collection_required')
            tx.validate_order_document(data)
            result=tx.authorized_command(db,company,actor,key,ROUTES[kind],data,
                partial(tx._sale,lifecycle=True,scoped=True),roles=('rep',))
        elif kind=='collection':
            if set(data)!={'customer','amount'}:
                raise core.Problem(400,'invalid_receipt_fields')
            customer=_uuid(data['customer']);amount={'amount':data['amount']}
            core.receipt_amount(amount)
            sequences=pg.one(db,'SELECT * FROM receipt_write_sequences(%s)',company)
            result=tx.authorized_command(db,company,actor,key,f'/customers/{customer}/receipts',amount,
                partial(tx.receipt_operation,sequences=sequences),customer_lookup=lambda conn,c:customer,roles=('rep',))
        else:
            result=postgres_field.command(db,company,actor,key,ROUTES[kind],data,scoped=True)
        # No ACK is returned until the transaction context commits.
        return {'operation_id':operation,'account_id':actor,'company':company,'kind':kind,
                'status':'accepted','result_id':result['id']}
