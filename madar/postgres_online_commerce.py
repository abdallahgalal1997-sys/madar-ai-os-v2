"""Checkpoint 06: trusted server-side commerce rehearsal, no public route.

Company, customer identity, service actor, and referral are established by the
future authenticated gateway, never by raw public JSON. All writes reuse the
central PostgreSQL transaction adapter and its audit/outbox and stock ledger.
"""
from contextlib import closing,contextmanager
from madar import core, online_commerce as online, postgres_storage as pg, postgres_transactions as tx, postgres_write


def _scope(dsn,schema):
    tx._test_scope(dsn,schema)
    if not schema.startswith(('madar_pilot_c06_','madar_pilot_c07_','madar_pilot_c14_')):
        raise RuntimeError('Online commerce requires a dedicated test schema.')
    if schema.startswith('madar_pilot_c14_'):
        from tools.run_staging_acceptance import preflight
        import re
        preflight()
        if not re.fullmatch(r'madar_pilot_c14_[a-f0-9]{32}',schema):
            raise RuntimeError('Invalid C14 test schema.')
        with closing(pg.connect(dsn,schema)) as db,pg.read(db):
            if [r['version'] for r in pg.rows(db,'SELECT version FROM storage_migrations ORDER BY version')] not in (list(range(1,36)),list(range(1,37)),list(range(1,38)),list(range(1,39)),list(range(1,40)),list(range(1,41)),list(range(1,42))):
                raise RuntimeError('C14 commerce schema not ready.')


def _product(db,company,product):
    return pg.one(db,'''SELECT p.id AS product,p.name,o.published,o.online_price,o.collection,
                              o.description,o.image_url,o.revision,COALESCE(s.active,1) AS active
                       FROM online_products o JOIN products p ON p.company=o.company AND p.id=o.product
                       LEFT JOIN product_settings s ON s.company=p.company AND s.product=p.id
                       WHERE o.company=%s AND o.product=%s''',company,product)


def _owner(db,company,actor):
    role=postgres_write._require_member(db,company,actor,'owner')
    if db.execute('SELECT current_schema() AS name').fetchone()['name'].startswith('madar_pilot_c14_'):
        from madar import master_access
        master_access.require_command(tx.effective_access(db,company,actor,role),'/online/products',{})
        return
    if pg.one(db,'SELECT version FROM access_releases WHERE company=%s LIMIT 1',company):
        raise core.Problem(409,'postgres_custom_permissions_unsupported')


@contextmanager
def owner_connection(dsn,schema,company,actor,db):
    if db is None:
        with closing(pg.connect(dsn,schema)) as connection,pg.write(connection):
            tx._lock_runtime(connection,schema)
            _owner(connection,company,actor)
            yield connection
    else:
        db.execute('SELECT lock_staff_sale(%s)',(company,))
        _owner(db,company,actor)
        yield db


@contextmanager
def owner_read(dsn,schema,db):
    if db is not None:
        yield db
    else:
        with closing(pg.connect(dsn,schema)) as connection,pg.read(connection):
            yield connection


def publish(dsn,schema,company,actor,product,key,data,*,owner_db=None):
    if owner_db is None:_scope(dsn,schema)
    data=online.publication(data)
    with owner_connection(dsn,schema,company,actor,owner_db) as db:
        def operation():
            item=pg.one(db,'''SELECT p.id,COALESCE(s.active,1) AS active FROM products p
                              LEFT JOIN product_settings s ON s.company=p.company AND s.product=p.id
                              WHERE p.company=%s AND p.id=%s''',company,product)
            if not item:
                raise core.Problem(404,'product_not_found')
            if data['published'] and not item['active']:
                raise core.Problem(409,'product_archived')
            previous=_product(db,company,product)
            revision=previous['revision'] if previous else 0
            if revision!=data['expected_revision']:
                raise core.Problem(409,'online_publication_changed')
            db.execute('''INSERT INTO online_products(company,product,published,online_price,collection,description,image_url,revision)
                          VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(company,product) DO UPDATE
                          SET published=EXCLUDED.published,online_price=EXCLUDED.online_price,collection=EXCLUDED.collection,
                              description=EXCLUDED.description,image_url=EXCLUDED.image_url,revision=EXCLUDED.revision''',
                       (company,product,data['published'],data['online_price'],data['collection'],data['description'],data['image_url'],revision+1))
            core.audit(db,company,actor,'online.product.updated',product,{'product':product,'revision':revision+1},backend=pg)
            if not previous or previous['online_price']!=data['online_price']:
                core.audit(db,company,actor,'price.updated',product,{'product':product,'channel':'ONLINE_STORE'},backend=pg)
            return {'product':product,'revision':revision+1,'published':data['published']}
        return core.command(db,company,{'id':actor},key,f'/online/products/{product}',data,operation,backend=pg)


def catalog(dsn,schema,company):
    _scope(dsn,schema)
    with closing(pg.connect(dsn,schema)) as db,pg.read(db):
        products=pg.rows(db,'''SELECT p.id AS product,p.name,o.collection,o.description,o.image_url,o.online_price,o.revision
                               FROM online_products o JOIN products p ON p.company=o.company AND p.id=o.product
                               LEFT JOIN product_settings s ON s.company=p.company AND s.product=p.id
                               WHERE o.company=%s AND o.published AND COALESCE(s.active,1)=1 ORDER BY p.name,p.id''',company)
        result=[]
        for row in products:
            position=tx._position(db,company,row['product'])
            # PostgreSQL SUM(bigint) returns numeric, but stock quantities are whole units.
            available = int(position['main_stock'] - position['main_reserved'])
            result.append(online.public_item(row, available))
        return result


def publish_offer(dsn,schema,company,actor,code,key,data,*,owner_db=None):
    if owner_db is None:_scope(dsn,schema)
    core.field({'code':code},'code',80); data=online.offer_publication(data)
    with owner_connection(dsn,schema,company,actor,owner_db) as db:
        def operation():
            prior=pg.one(db,'SELECT revision FROM online_offers WHERE company=%s AND code=%s',company,code)
            revision=prior['revision'] if prior else 0
            if revision!=data['expected_revision']:
                raise core.Problem(409,'online_offer_changed')
            db.execute('''INSERT INTO online_offers(company,code,published,title,quantity,fixed_total,collection,revision)
                          VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(company,code) DO UPDATE
                          SET published=EXCLUDED.published,title=EXCLUDED.title,quantity=EXCLUDED.quantity,
                              fixed_total=EXCLUDED.fixed_total,collection=EXCLUDED.collection,revision=EXCLUDED.revision''',
                       (company,code,data['published'],data['title'],data['quantity'],data['fixed_total'],data['collection'],revision+1))
            core.audit(db,company,actor,'online.offer.updated',code,{'offer':code,'revision':revision+1},backend=pg)
            return {'code':code,'revision':revision+1,'published':data['published']}
        return core.command(db,company,{'id':actor},key,f'/online/offers/{code}',data,operation,backend=pg)


def offers(dsn,schema,company):
    _scope(dsn,schema)
    with closing(pg.connect(dsn,schema)) as db,pg.read(db):
        return pg.rows(db,'SELECT code,title,quantity,fixed_total,collection,revision FROM online_offers WHERE company=%s AND published ORDER BY code',company)


@contextmanager
def _execution(dsn,schema,company,token,executor):
    if executor is not None:
        if executor.company!=company or executor.schema!=schema or token is None:
            raise core.Problem(403,'public_mutation_admission_required')
        with executor.transaction() as db:
            pg.lock_session(db,core.digest(token),shared=True)
            db.execute('SELECT lock_staff_sale(%s)',(company,))
            yield db
    else:
        with closing(pg.connect(dsn,schema)) as db,pg.write(db):
            if token is not None:pg.lock_session(db,core.digest(token),shared=True)
            tx._lock_runtime(db,schema)
            yield db


def checkout_admission_payload(data,referral,*,wholesale=False):
    payload={'payload':data,'referral':referral}
    if wholesale:payload['pricing']='wholesale'
    return payload


def _wholesale_price(db,company,product=None):
    row=pg.one(db,'SELECT * FROM public_exec_wholesale_price(%s,%s)',company,product)
    if not row or not row['allowed']:
        raise core.Problem(403,'commerce_b2b_access_denied')
    if product is not None and row['price'] is None:
        raise core.Problem(404,'online_product_not_found')
    return row['price']


def checkout(dsn,schema,company,service_actor,customer,key,data,*,source='ORGANIC',referral=None,public_actor=None,admission_token=None,executor=None,wholesale=False):
    _scope(dsn,schema); online.checkout_lines(data)
    if wholesale and (executor is None or admission_token is None or public_actor is None):
        raise core.Problem(403,'public_mutation_admission_required')
    if wholesale and (source!='ORGANIC' or referral is not None or 'offer' in data):
        raise core.Problem(400,'invalid_online_checkout')
    if admission_token is not None and source!=('AFFILIATE' if referral else 'ORGANIC'):
        raise core.Problem(400,'invalid_public_attribution')
    if source=='AFFILIATE' and schema.startswith(('madar_pilot_c07_','madar_pilot_c14_')):
        from madar import affiliate
        affiliate.referral_code(referral)
    else:
        online.attribution(source,referral)
    # Include trusted identity and attribution in fingerprint to prevent cross-customer replay.
    command_data={'customer':customer,'source':source,'referral':referral,'checkout':data}
    if wholesale:command_data['pricing']='wholesale'
    with _execution(dsn,schema,company,admission_token,executor) as db:
        scoped=executor is not None
        if pg.public_intents_available(db) and (admission_token is None or not scoped):
            raise core.Problem(403,'public_mutation_admission_required')
        if admission_token is not None:
            from madar import postgres_public_mutations as admission
            admission.authorize(db,company,public_actor,customer,key,'checkout',checkout_admission_payload(data,referral,wholesale=wholesale),admission_token,scoped=scoped)
        # Recheck eligibility under the existing sale lock even on replay.
        if wholesale:_wholesale_price(db,company)
        _owner(db,company,service_actor)
        if public_actor is not None and not scoped:
            # Revalidate reviewed identity under the same business lock as pricing,
            # stock allocation and idempotent replay. Never trust a customer ID
            # supplied by the HTTP client.
            if not pg.commerce_identity_available(db) or not pg.one(db,"""SELECT 1 FROM commerce_identities i
                 JOIN users u ON u.id=i.user_id
                 WHERE i.company=%s AND i.user_id=%s AND i.customer=%s AND i.status='active'
                   AND i.kind IN ('customer','both') AND u.master=0
                   AND NOT EXISTS(SELECT 1 FROM members m WHERE m.user_id=i.user_id)""",company,public_actor,customer):
                raise core.Problem(403,'online_customer_not_linked')
        if public_actor is not None and referral and pg.one(db,'SELECT 1 FROM affiliate_partners WHERE company=%s AND partner=%s AND code=%s',company,public_actor,referral):
            raise core.Problem(409,'self_referral_forbidden')
        if not pg.one(db,'SELECT id FROM customers WHERE company=%s AND id=%s',company,customer):
            raise core.Problem(404,'customer_not_found')
        def operation():
            partner=None
            if source=='AFFILIATE':
                from madar.postgres_affiliate import resolve
                partner=resolve(db,company,referral)
            flow=pg.one(db,'SELECT approval,fulfillment FROM flows WHERE company=%s ORDER BY version DESC LIMIT 1',company)
            # Fail closed until pending-approval reservations are supported by every stock writer.
            if not flow or flow['approval'] or not flow['fulfillment']:
                raise core.Problem(409,'online_fulfillment_policy_unsupported')
            def priced_product(product):
                row=_product(db,company,product)
                if wholesale and row and row['published'] and row['active']:
                    row=dict(row,online_price=_wholesale_price(db,company,product))
                return row
            lines=online.price_checkout(data,priced_product,
                lambda code:pg.one(db,'SELECT published,quantity,fixed_total,collection,revision FROM online_offers WHERE company=%s AND code=%s',company,code),
                tier_name='wholesale' if wholesale else 'retail')
            doc=tx._sale(db,company,service_actor,'owner',customer,{'lines':data['lines']},lifecycle=True,priced_lines=lines,scoped=scoped,public_checkout=scoped)
            offer=data.get('offer',{})
            db.execute('INSERT INTO online_orders(company,document,acquisition_source,referral,offer_code,offer_revision) VALUES (%s,%s,%s,%s,%s,%s)',
                       (company,doc['id'],source,referral,offer.get('code'),offer.get('revision')))
            if partner:
                db.execute('INSERT INTO affiliate_attributions(company,document,partner,rate_bps) VALUES (%s,%s,%s,%s)',
                           (company,doc['id'],partner['partner'],partner['rate_bps']))
                tx._affiliate_changed(db,company,service_actor,doc['id'],scoped=scoped)
            core.audit(db,company,service_actor,'online.order.created',doc['id'],{'document':doc['id'],'channel':'ONLINE_STORE'},backend=pg)
            for line in lines:
                core.audit(db,company,service_actor,'inventory.reserved',line['product'],{'product':line['product'],'document':doc['id']},backend=pg)
            # Explicit safe response rather than staff sales payload.
            return {'id':doc['id'],'status':doc['status'],'total':doc['total'],'channel':'ONLINE_STORE','acquisition_source':source}
        result=core.command(db,company,{'id':service_actor},key,'/online/checkout',command_data,operation,backend=pg)
        if admission_token is not None:admission.complete(db,company,key,scoped=scoped)
        return result


def order_channel(db,company,document):
    """Internal projection for future staff screens; caller must enforce staff authorization."""
    return pg.one(db,'SELECT channel,acquisition_source,referral FROM online_orders WHERE company=%s AND document=%s',company,document)
