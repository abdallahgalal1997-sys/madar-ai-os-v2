"""Staged representative business queue contract, shared command engine only."""
from functools import partial
from uuid import UUID
from datetime import datetime,timedelta

from madar import core, master_access, postgres_field, postgres_storage as pg, fieldwork, location, visit_location, reports
from madar import postgres_transactions as tx, postgres_write

LIMIT = 200
ROUTES = {'order': '/sales-documents/orders', 'collection': '/customers/placeholder/receipts',
          'followup': '/followups', 'prospect': '/field-prospects', 'visit': '/visits'}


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


def context(db,company,user,role,access,*,operation_kinds=None):
    core.require_role(role,'rep')
    if access['read'] is not None:
        raise core.Problem(403,'profile_read_denied')
    allowed=[kind for kind,route in ROUTES.items()
             if (operation_kinds is None or kind in operation_kinds) and _allowed(access,route)]
    if 'visit' in allowed and not location.policy(db,company,postgres=True)['enabled']:
        allowed.remove('visit')
    customers=pg.rows(db,'''SELECT c.id,c.name,COALESCE(cc.price_tier,'standard') AS price_tier
        FROM customers c LEFT JOIN commercial_customers cc ON cc.company=c.company AND cc.customer=c.id
        WHERE c.company=%s AND c.rep=%s ORDER BY c.name,c.id LIMIT %s''',company,user['id'],LIMIT+1) if set(allowed)-{'prospect'} else []
    products=pg.rows(db,'''SELECT p.id,p.name,p.price,cp.wholesale_price,cp.retail_price,COALESCE(cp.pack_size,1) AS pack_size
        FROM products p LEFT JOIN product_settings s ON s.company=p.company AND s.product=p.id
        LEFT JOIN commercial_products cp ON cp.company=p.company AND cp.product=p.id
        WHERE p.company=%s AND COALESCE(s.active,1)=1 ORDER BY p.name,p.id LIMIT %s''',company,LIMIT+1) if 'order' in allowed else []
    day=fieldwork.today()
    plans=pg.rows(db,'''SELECT i.id,i.customer,c.name AS customer_name,i.visit_date::text AS visit_date
        FROM plan_items i JOIN weekly_plans w ON w.company=i.company AND w.id=i.plan
        JOIN customers c ON c.company=i.company AND c.id=i.customer
        WHERE i.company=%s AND w.rep=%s AND c.rep=%s AND w.status='approved'
          AND i.visit_date BETWEEN %s AND %s
          AND NOT EXISTS(SELECT 1 FROM visits v WHERE v.company=i.company AND v.plan_item=i.id)
        ORDER BY i.visit_date,c.name,i.id LIMIT %s''',company,user['id'],user['id'],day,day+timedelta(days=7),LIMIT+1) if 'visit' in allowed else []
    return {'company':company,'account_id':user['id'],'account':user['email'],'operations':allowed,
            'customers':customers[:LIMIT],'products':products[:LIMIT],'planned_visits':plans[:LIMIT],
            'truncated':len(customers)>LIMIT or len(products)>LIMIT or len(plans)>LIMIT}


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
        elif kind=='visit':
            result=_verified_visit(db,company,actor,key,data)
        else:
            result=postgres_field.command(db,company,actor,key,ROUTES[kind],data,scoped=True)
        # No ACK is returned until the transaction context commits.
        return {'operation_id':operation,'account_id':actor,'company':company,'kind':kind,
                'status':'accepted','result_id':result['id']}

def _verified_visit(db,company,actor,key,data):
    """Use a previously accepted tracking point, never client-edited coordinates.
    Its UUID is also the command key, enforcing one offline visit per point.
    """
    if set(data) not in ({'customer','session','event','captured_at','notes'},{'plan_item','session','event','captured_at','notes'}):
        raise core.Problem(400,'invalid_mobile_visit')
    session,event=(_uuid(data[k]) for k in ('session','event'))
    captured=data['captured_at']
    if event!=key or type(captured) is not int or not 0<captured<2**63:
        raise core.Problem(400,'invalid_mobile_visit')
    user={'id':actor}
    master_access.require_command(tx.effective_access(db,company,actor,'rep'),'/visits',data)
    if 'plan_item' in data:
        plan=_uuid(data['plan_item'])
        item=pg.one(db,'''SELECT i.customer FROM plan_items i JOIN weekly_plans p ON p.company=i.company AND p.id=i.plan
            WHERE i.company=%s AND i.id=%s AND p.rep=%s''',company,plan,actor)
        if item is None:raise core.Problem(404,'plan_item_not_found')
        customer=item['customer'];visit_data={'plan_item':plan,'notes':data['notes']}
    else:
        customer=_uuid(data['customer']);visit_data={'customer':customer,'notes':data['notes']}
    core.permitted_customer(db,company,user,'rep',customer,postgres=True)
    db.execute("SELECT pg_catalog.set_config('madar.tracking_actor',%s,true)",(actor,))
    row=pg.one(db,'''SELECT s.id,s.policy_version,s.started_at,s.expires_at,s.ended_at
        FROM tracking_sessions s JOIN location_devices d ON d.company=s.company AND d.id=s.device AND d.rep=s.rep
        WHERE s.company=%s AND s.id=%s AND s.rep=%s AND d.revoked_at IS NULL''',company,session,actor)
    if row is None:raise core.Problem(404,'tracking_session_not_found')
    def apply():
        now=location.now_ms()
        policy=location.session_policy(db,company,row,postgres=True)
        end=row['ended_at'] if row['ended_at'] is not None else row['expires_at']
        if not row['started_at']<=captured<end or captured>=now:
            raise core.Problem(409,'location_outside_session')
        if now-captured>policy['offline_hours']*3600000:
            raise core.Problem(409,'location_offline_window_expired')
        if not location.policy(db,company,postgres=True)['enabled']:
            raise core.Problem(403,'tracking_disabled')
        point=pg.one(db,'''SELECT captured_at,kind,latitude,longitude,accuracy,mock
             FROM location_events WHERE company=%s AND session=%s AND id=%s''',company,session,event)
        if point is None:raise core.Problem(425,'tracking_event_pending')
        if point['captured_at']!=captured or point['kind']!='point' or point['mock'] or not 0<point['accuracy']<=visit_location.MAX_ACCURACY_METERS:
            raise core.Problem(409,'invalid_offline_visit_evidence')
        # Offline events may not create or replace a customer's reference site.
        site=pg.one(db,'''SELECT s.latitude,s.longitude FROM customer_visit_sites s JOIN visits v
            ON v.company=s.company AND v.id=s.first_visit WHERE s.company=%s AND s.customer=%s
            AND extract(epoch FROM v.created)*1000<=%s''',company,customer,captured)
        if site is None:raise core.Problem(409,'visit_reference_required')
        distance=visit_location.distance_meters(point['latitude'],point['longitude'],site)
        if distance>visit_location.RADIUS_METERS:raise core.Problem(409,'visit_outside_radius')
        evidence={'day':datetime.fromtimestamp(captured/1000,reports.CAIRO).date().isoformat(),
                  'event':event,'captured_at':captured,'validation':(distance,point['accuracy'],None)}
        return fieldwork.record_visit(db,company,user,visit_data,
                                      postgres=True,scoped=True,verified_capture=evidence)
    return core.command(db,company,user,key,'/mobile/verified-visits',data,apply,backend=pg)
