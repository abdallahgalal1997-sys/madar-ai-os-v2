"""Owner-reviewed identities in isolated staging, without public production activation."""
from contextlib import closing,contextmanager
import hashlib
import re
import secrets
import time
from madar import core, customer_profiles, postgres_storage as pg, postgres_transactions as tx
from madar.postgres_online_commerce import _owner, _scope


def policy(db, company):
    return pg.one(db,'SELECT signup_enabled,revision FROM commerce_store_policies WHERE company=%s',company) or {'signup_enabled':False,'revision':0}


def known(db, company, actor):
    return pg.one(db,'SELECT company,user_id,kind,status,customer,revision FROM commerce_identities WHERE company=%s AND user_id=%s',company,actor)


def require_schema(db):
    if not pg.commerce_identity_available(db):raise core.Problem(503,'commerce_identity_unavailable')


def throttle_buckets(company,peer,email,action):
    if action not in ('login','register'):raise ValueError('Invalid throttle action.')
    mailbox=email.strip().lower()[:254] if isinstance(email,str) else ''
    return tuple(hashlib.sha256((company+':'+value).encode()).hexdigest()
                 for value in (f'{action}:peer:{peer}',f'{action}:email:{mailbox}'))


def throttle(dsn,schema,company,peer,email,action,*,writer=None):
    _scope(dsn,schema)
    buckets=throttle_buckets(company,peer,email,action)
    if writer is not None:
        return writer.throttle(*buckets)
    window=int(time.time())//900*900
    limited=False
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        require_schema(db)
        for bucket,maximum in zip(buckets,(60,8)):
            row=pg.one(db,'''INSERT INTO commerce_auth_limits(company,bucket,window_start,attempts)
                VALUES (%s,%s,%s,1) ON CONFLICT(company,bucket,window_start)
                DO UPDATE SET attempts=LEAST(commerce_auth_limits.attempts+1,10000) RETURNING attempts''',company,bucket,window)
            limited=limited or row['attempts']>maximum
        db.execute('DELETE FROM commerce_auth_limits WHERE company=%s AND window_start<%s',(company,window-900))
    if limited:raise core.Problem(429,'commerce_rate_limited')


def registration(data):
    if not isinstance(data,dict) or set(data)!={'name','email','password','phone','address','kind'}:
        raise core.Problem(400,'invalid_commerce_registration')
    email=core.email_address(data)
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email):raise core.Problem(400,'invalid_email')
    password=data['password']
    if not isinstance(password,str) or not 12<=len(password)<=256:raise core.Problem(400,'password_length')
    kind=data['kind']
    if kind not in ('customer','partner','both'):raise core.Problem(400,'invalid_commerce_registration')
    phone=customer_profiles.normalize_phone(data['phone'])
    if not phone:raise core.Problem(400,'invalid_phone')
    address=data['address']
    if not isinstance(address,str) or len(address.strip())>250 or (kind!='partner' and not address.strip()):raise core.Problem(400,'invalid_address')
    return {'name':core.field(data,'name'),'email':email,'password':password,'phone':phone,'address':address.strip(),'kind':kind}


def register(dsn,schema,company,service_actor,data,peer,*,writer=None):
    _scope(dsn,schema)
    throttle(dsn,schema,company,peer,data.get('email') if isinstance(data,dict) else None,'register',writer=writer)
    v=registration(data)
    if writer is not None:
        return writer.register(service_actor,v)
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        tx._lock_runtime(db,schema);require_schema(db);_owner(db,company,service_actor)
        if not policy(db,company)['signup_enabled']:raise core.Problem(403,'commerce_signup_disabled')
        # Never overwrite or attach an existing identity, including a company employee.
        if pg.one(db,'SELECT 1 FROM users WHERE email=%s',v['email']):
            core.password_digest(v['password'],secrets.token_bytes(16))
            return {'status':'received'}
        actor=core.new_user(db,v,postgres=True)
        db.execute('''INSERT INTO commerce_identities(company,user_id,kind,name,phone,address)
            VALUES (%s,%s,%s,%s,%s,%s)''',(company,actor,v['kind'],v['name'],v['phone'],v['address']))
        core.audit(db,company,service_actor,'commerce.identity.requested',actor,backend=pg)
        return {'status':'received'}


def configure(dsn,schema,company,actor,data,*,owner_db=None):
    if not isinstance(data,dict) or set(data)!={'signup_enabled','expected_revision'} or type(data['signup_enabled']) is not bool or type(data['expected_revision']) is not int:raise core.Problem(400,'invalid_commerce_policy')
    from madar.postgres_online_commerce import owner_connection
    if owner_db is None:_scope(dsn,schema)
    with owner_connection(dsn,schema,company,actor,owner_db) as db:
        require_schema(db)
        old=policy(db,company)
        if old['revision']!=data['expected_revision']:raise core.Problem(409,'commerce_policy_changed')
        db.execute('''INSERT INTO commerce_store_policies(company,signup_enabled,revision,actor) VALUES (%s,%s,%s,%s)
            ON CONFLICT(company) DO UPDATE SET signup_enabled=EXCLUDED.signup_enabled,revision=EXCLUDED.revision,actor=EXCLUDED.actor''',
            (company,data['signup_enabled'],old['revision']+1,actor))
        core.audit(db,company,actor,'commerce.policy.updated',company,backend=pg)
        return policy(db,company)


def management(db,company,*,scoped=False):
    require_schema(db)
    if scoped:
        return {'policy':policy(db,company),'identities':pg.rows(db,"""SELECT i.user_id,i.kind,i.status,i.name,i.phone,i.address,i.customer,i.revision,
          (SELECT email FROM commerce_owner_email(i.company,i.user_id)) AS email
          FROM commerce_identities i WHERE i.company=%s ORDER BY i.created,i.user_id LIMIT 200""",company)}
    return {'policy':policy(db,company),'identities':pg.rows(db,'''SELECT i.user_id,i.kind,i.status,i.name,i.phone,i.address,i.customer,i.revision,u.email
          FROM commerce_identities i JOIN users u ON u.id=i.user_id WHERE i.company=%s ORDER BY i.created,i.user_id LIMIT 200''',company)}


@contextmanager
def review_connection(dsn,schema,db):
    if db is not None:
        yield db
    else:
        with closing(pg.connect(dsn,schema)) as connection,pg.write(connection):
            yield connection


def review(dsn,schema,company,actor,target,data,fixture_customers=(),*,owner_db=None):
    if (not isinstance(data,dict) or set(data) not in ({'action','expected_revision','confirm'},{'action','expected_revision','confirm','customer'})
        or data.get('action') not in ('approve_new','link_existing','disable') or data.get('confirm') is not True
        or type(data.get('expected_revision')) is not int or (('customer' in data)!=(data['action']=='link_existing'))):
        raise core.Problem(400,'invalid_identity_review')
    if owner_db is None:_scope(dsn,schema)
    with review_connection(dsn,schema,owner_db) as db:
        require_schema(db);_owner(db,company,actor)
        if not known(db,company,target):raise core.Problem(404,'commerce_identity_not_found')
        if owner_db is None:
            pg.lock_user_sessions(db,target)
            for session in pg.rows(db,'SELECT token_hash FROM sessions WHERE user_id=%s ORDER BY token_hash',target):
                pg.lock_session(db,session['token_hash'])
            tx._lock_runtime(db,schema)
        else:
            if not pg.one(db,'SELECT * FROM commerce_owner_review_session(%s,%s,false)',company,target)['allowed']:
                raise core.Problem(403,'blanca_identity_unavailable')
            db.execute('SELECT lock_staff_sale(%s)',(company,))
            if not pg.one(db,'SELECT * FROM commerce_owner_review_session(%s,%s,false)',company,target)['allowed']:
                raise core.Problem(403,'blanca_identity_unavailable')
        _owner(db,company,actor)
        row=pg.one(db,'SELECT user_id,kind,status,name,phone,address,customer,revision FROM commerce_identities WHERE company=%s AND user_id=%s FOR UPDATE',company,target)
        if row['revision']!=data['expected_revision']:raise core.Problem(409,'commerce_identity_changed')
        if owner_db is None and (pg.one(db,'SELECT 1 FROM members WHERE user_id=%s LIMIT 1',target) or pg.one(db,'SELECT 1 FROM users WHERE id=%s AND master<>0',target)):
            raise core.Problem(403,'blanca_identity_unavailable')
        customer=row['customer']
        if data['action']=='disable':
            status='disabled'
            if owner_db is None:db.execute('DELETE FROM sessions WHERE user_id=%s',(target,))
            elif not pg.one(db,'SELECT * FROM commerce_owner_review_session(%s,%s,true)',company,target)['allowed']:
                raise core.Problem(403,'blanca_identity_unavailable')
        else:
            if row['status']!='pending':raise core.Problem(409,'commerce_identity_not_pending')
            status='active'
            if row['kind']=='partner':
                if data['action']!='approve_new':raise core.Problem(400,'invalid_identity_review')
            elif data['action']=='approve_new':
                if pg.one(db,'SELECT customer FROM customer_contacts WHERE company=%s AND phone=%s LIMIT 1',company,row['phone']):raise core.Problem(409,'commerce_existing_contact_review_required')
                customer=core.add_customer(db,company,{'id':actor},row,postgres=True)['id']
            else:
                customer=core.field(data,'customer')
                if customer in fixture_customers or pg.one(db,'SELECT 1 FROM commerce_identities WHERE company=%s AND customer=%s',company,customer):raise core.Problem(409,'commerce_customer_already_linked')
                if not pg.one(db,'SELECT 1 FROM customer_contacts WHERE company=%s AND customer=%s AND phone=%s',company,customer,row['phone']):raise core.Problem(404,'commerce_customer_contact_mismatch')
                # The owner must confirm external review; phone alone never authorizes linking.
        db.execute('UPDATE commerce_identities SET status=%s,customer=%s,revision=revision+1 WHERE company=%s AND user_id=%s',(status,customer,company,target))
        core.audit(db,company,actor,'commerce.identity.'+status,target,backend=pg)
        return known(db,company,target)
