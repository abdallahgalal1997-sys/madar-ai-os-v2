"""Loopback-only C10/C14 commerce HTTP adapter. Never use with production data.
The configured company and customer binding are server-owned fixture values.
No direct DB access by browser; no new business engine or financial ledger.
"""
import os
import re
from contextlib import closing
from types import MappingProxyType
from madar import core, online_commerce, affiliate

PREFIX = '/api/v1/blanca'
COOKIE = 'madar_blanca_pilot'


def checkout_intent(data):
    if not isinstance(data, dict) or set(data)-{'lines','offer','referral'}:
        raise core.Problem(400, 'invalid_online_checkout')
    payload = {k:v for k,v in data.items() if k!='referral'}
    online_commerce.checkout_lines(payload)
    referral = data.get('referral')
    if referral is not None:
        affiliate.referral_code(referral)
    return payload, referral


class BlancaGateway:
    def __init__(self, dsn, schema, company, service_actor, customer_bindings, *, partner_identities=(), public_read_config=None, public_identity_config=None,public_mutation_config=None,public_execution_config=None,public_auth_config=None,commerce_owner_config=None):
        # Check before importing the optional driver; default runtime never needs it.
        if (os.environ.get('MADAR_ENV')!='test' or not dsn or
                dsn!=os.environ.get('MADAR_TEST_POSTGRES_DSN') or
                not isinstance(schema,str) or not re.fullmatch(r'madar_pilot_(?:c07_[a-z0-9_]{1,40}|c14_[a-f0-9]{32})',schema)):
            raise ValueError('BLANCA gateway requires disposable PostgreSQL test schema.')
        if not company or not service_actor or not isinstance(customer_bindings,dict) or not all(
                isinstance(k,str) and k and isinstance(v,str) and v for k,v in customer_bindings.items()):
            raise ValueError('Explicit fixture company, service actor and customer bindings required.')
        self.dsn, self.schema, self.company, self.service_actor = dsn,schema,company,service_actor
        self.bindings = MappingProxyType(dict(customer_bindings))
        self.current_snapshot=schema.startswith('madar_pilot_c14_')
        self.identity_enabled=False
        self.finance_enabled=False
        self.finance_writer=None
        self.public_reader=None
        self.identity_writer=None
        self.intent_writer=None
        self.public_executor=None
        self.public_auth=None
        self.commerce_owner=None
        self.mutation_scope_required=False
        if not isinstance(partner_identities,(tuple,list,frozenset)) or any(not isinstance(i,str) or not i for i in partner_identities):
            raise ValueError('Explicit partner fixture identities required.')
        self.partner_identities=frozenset(partner_identities)
        if self.current_snapshot:
            from madar.postgres_online_commerce import _scope
            _scope(dsn,schema)
            if len(set(self.bindings.values()))!=len(self.bindings):
                raise ValueError('Each pilot customer must have a unique identity.')
            pg,db=self._db()
            with closing(db),pg.read(db):
                self._owner(db,service_actor)
                self.identity_enabled=pg.commerce_identity_available(db)
                self.mutation_scope_required=pg.public_intents_available(db)
                self.finance_enabled=pg.affiliate_finance_available(db)
                for actor in self.bindings.keys()|self.partner_identities:
                    user=pg.one(db,'SELECT id,master FROM users WHERE id=%s',actor)
                    if not user or user['master'] or pg.one(db,'SELECT user_id FROM members WHERE user_id=%s LIMIT 1',actor):
                        raise ValueError('Public fixture identities must be non-staff accounts.')
                for customer in self.bindings.values():
                    if not pg.one(db,'SELECT id FROM customers WHERE company=%s AND id=%s',company,customer):
                        raise ValueError('Customer binding must belong to the configured company.')

        if public_read_config is not None:
            if not self.current_snapshot or not self.identity_enabled or self.bindings:
                raise ValueError('Scoped public reader requires reviewed commerce identities without fixture customer bindings.')
            from madar.postgres_public_commerce import PublicReader
            self.public_reader=PublicReader(dsn,schema,company,public_read_config)
        if public_identity_config is not None:
            if not self.current_snapshot or not self.identity_enabled:
                raise ValueError('Scoped identity writer requires reviewed commerce identities.')
            from madar.postgres_public_identity import IdentityWriter
            self.identity_writer=IdentityWriter(dsn,schema,company,public_identity_config)

        if self.mutation_scope_required and any(config is None for config in (public_read_config,public_identity_config,public_mutation_config,public_execution_config,public_auth_config,commerce_owner_config)):
            raise ValueError('Migration 041 requires all six scoped commerce service credentials.')
        if public_mutation_config is not None:
            if not self.current_snapshot or not self.identity_enabled or self.bindings or self.partner_identities:
                raise ValueError('Scoped mutations require reviewed identities without fixture bindings.')
            from madar.postgres_public_mutations import IntentWriter
            self.intent_writer=IntentWriter(dsn,schema,company,public_mutation_config)

        if public_execution_config is not None:
            if not self.mutation_scope_required:raise ValueError('Public execution requires migration 041.')
            from madar.postgres_public_execution import Executor
            self.public_executor=Executor(dsn,schema,company,public_execution_config)

        if public_auth_config is not None:
            if not self.mutation_scope_required:raise ValueError('Scoped authentication requires migration 041.')
            from madar.postgres_public_auth import Authentication
            self.public_auth=Authentication(dsn,schema,company,public_auth_config)

        if commerce_owner_config is not None:
            if not self.mutation_scope_required:raise ValueError('Scoped commerce owner requires migration 041.')
            from madar.postgres_commerce_owner import OwnerExecutor
            self.commerce_owner=OwnerExecutor(dsn,schema,company,commerce_owner_config)

    def _db(self):
        from madar import postgres_storage as pg
        return pg, pg.connect(self.dsn,self.schema)

    def login(self, data, *, peer=None):
        if set(data)!={'email','password'}:
            raise core.Problem(400,'invalid_login_fields')
        if self.identity_enabled:
            from madar import postgres_commerce_identity as identity
            identity.throttle(self.dsn,self.schema,self.company,peer,data.get('email'),'login',writer=self.identity_writer)
        if self.public_auth is not None:return self.public_auth.login(data)
        pg, db = self._db()
        with closing(db):
            token=core.login(db,data,backend=pg)
        if self.current_snapshot:
            try: self._user(token)
            except core.Problem:
                self.logout(token)
                raise
        return token

    def logout(self, token):
        if self.public_auth is not None:return self.public_auth.logout(token)
        pg, db = self._db()
        with closing(db),pg.write(db):
            core.revoke_session(db,token,backend=pg)

    def _actor(self, db, user):
        if user['master']:
            raise core.Problem(403,'blanca_identity_unavailable')
        actor=user['id']
        if self.current_snapshot:
            from madar import postgres_storage as pg
            record=self._identity(db,actor)
            if record and record['status']=='disabled':
                raise core.Problem(403,'blanca_identity_unavailable')
            if actor in self.bindings or actor in self.partner_identities or record:
                if pg.one(db,'SELECT user_id FROM members WHERE user_id=%s LIMIT 1',actor):
                    raise core.Problem(403,'blanca_identity_unavailable')
            elif not pg.one(db,"SELECT user_id FROM members WHERE company=%s AND user_id=%s AND role='owner'",self.company,actor):
                raise core.Problem(403,'blanca_identity_unavailable')
        return actor

    def _user(self, token):
        pg, db = self._db()
        with closing(db),pg.read(db):
            return self._actor(db,core.identity(db,token,backend=pg))

    def _owner(self, db, actor):
        from madar import postgres_online_commerce as commerce
        commerce._owner(db,self.company,actor)

    def _identity(self,db,actor):
        if not self.identity_enabled:return None
        from madar import postgres_commerce_identity as identity
        return identity.known(db,self.company,actor)

    def identity(self,actor):
        pg,db=self._db()
        with closing(db),pg.read(db):return self._identity(db,actor)

    def _customer(self, actor):
        record=self.identity(actor) if self.identity_enabled else None
        if record:
            if record['status']=='active' and record['customer']:return record['customer']
            raise core.Problem(403,'online_customer_not_linked')
        if actor not in self.bindings:
            raise core.Problem(403,'online_customer_not_linked')
        return self.bindings[actor]

    def register(self,data,peer):
        if not self.identity_enabled:raise core.Problem(503,'commerce_identity_unavailable')
        from madar import postgres_commerce_identity as identity
        return identity.register(self.dsn,self.schema,self.company,self.service_actor,data,peer,writer=self.identity_writer)

    def dispatch(self, method, path, token, key, data):
        from madar import postgres_online_commerce as commerce
        if path in ('/b2b/catalog','/b2b/checkout'):
            if not token:raise core.Problem(401,'login_required')
            if self.public_reader is None or self.public_auth is None or self.intent_writer is None or self.public_executor is None:
                raise core.Problem(503,'blanca_not_ready')
            if method=='GET' and path=='/b2b/catalog':
                return self.public_reader.b2b_catalog(token)
            if method=='POST' and path=='/b2b/checkout':
                if not isinstance(data,dict) or set(data)!={'lines'}:
                    raise core.Problem(400,'invalid_online_checkout')
                online_commerce.checkout_lines(data)
                actor=self.intent_writer.admit(token,key,'checkout',commerce.checkout_admission_payload(data,None,wholesale=True))
                return commerce.checkout(self.dsn,self.schema,self.company,self.service_actor,actor['customer'],key,data,
                    public_actor=actor['actor'],admission_token=token,executor=self.public_executor,wholesale=True)
            raise core.Problem(404,'route_not_found')
        if method=='GET' and path=='/catalog':
            if self.public_reader is not None:
                result=self.public_reader.catalog()
                if self.finance_enabled:result['finance_enabled']=True
                return result
            base=(self.dsn,self.schema,self.company)
            result={'mode':'TEST_ONLY','products':commerce.catalog(*base),'offers':commerce.offers(*base)}
            if self.identity_enabled:
                from madar import postgres_commerce_identity as identity
                pg,db=self._db()
                with closing(db),pg.read(db):result.update(identity_enabled=True,signup_enabled=identity.policy(db,self.company)['signup_enabled'])
            if self.finance_enabled:result['finance_enabled']=True
            return result
        if self.public_auth is not None and method=='GET' and path=='/account':
            row=self.public_auth.account(token)
            result={'customer_linked':bool(row['customer_linked']),'mode':'TEST_ONLY'}
            if row['identity_status'] is not None:result.update(identity_status=row['identity_status'],identity_kind=row['identity_kind'])
            return result
        if self.public_auth is not None and self.public_reader is not None and method=='GET' and path=='/orders':
            row=self.public_auth.account(token)
            if not row['customer_linked']:raise core.Problem(403,'online_customer_not_linked')
            return self.public_reader.orders(token)
        if self.public_executor is not None and method=='GET' and path=='/affiliate':
            from madar import postgres_affiliate as partners
            return partners.dashboard(self.dsn,self.schema,self.company,None,reviewed=True,executor=self.public_executor,token=token)
        if self.intent_writer is not None and method=='POST':
            base=(self.dsn,self.schema,self.company)
            if path=='/checkout':
                payload,referral=checkout_intent(data)
                actor=self.intent_writer.admit(token,key,'checkout',{'payload':payload,'referral':referral})
                return commerce.checkout(*base,self.service_actor,actor['customer'],key,payload,
                    source='AFFILIATE' if referral else 'ORGANIC',referral=referral,public_actor=actor['actor'],admission_token=token,executor=self.public_executor)
            if path in ('/affiliate/apply','/affiliate/payouts'):
                from madar import postgres_affiliate as partners
                if path=='/affiliate/apply':
                    if not isinstance(data,dict) or set(data)!={'name'}:raise core.Problem(400,'invalid_affiliate_application')
                    core.field(data,'name',120)
                    operation='affiliate.apply';command=partners.apply
                else:
                    if not isinstance(data,dict) or set(data)!={'amount'}:raise core.Problem(400,'invalid_payout_request')
                    core.receipt_amount(data)
                    operation='affiliate.payout';command=partners.request_payout
                actor=self.intent_writer.admit(token,key,operation,data)
                return command(*base,actor['actor'],key,data,reviewed=True,admission_token=token,executor=self.public_executor)
        if self.commerce_owner is not None and (path=='/management' or path.startswith('/management/')):
            account=self.public_auth.account(token)
            if path.startswith('/management/finance') and account['identity_status'] is not None:
                raise core.Problem(404,'company_not_found')
            with self.commerce_owner.owner_transaction(token,writable=method=='POST') as (db,actor):
                return self._dispatch(method,path,actor,key,data,owner_db=db)
        pg,db=self._db()
        with closing(db),pg.transaction(db,'SET TRANSACTION ISOLATION LEVEL READ COMMITTED READ ONLY'):
            pg.lock_session(db,core.digest(token),shared=True)
            actor=self._actor(db,core.identity(db,token,backend=pg))
            if self.public_reader is not None and method=='GET' and path=='/orders':
                self._customer(actor)
                return self.public_reader.orders(token)
            return self._dispatch(method,path,actor,key,data)

    def _dispatch(self,method,path,actor,key,data,*,owner_db=None):
        from madar import postgres_online_commerce as commerce, postgres_affiliate as partners
        base=(self.dsn,self.schema,self.company)
        record=self.identity(actor) if self.identity_enabled and owner_db is None else None
        if method=='GET' and path=='/account':
            account={'customer_linked':actor in self.bindings,'mode':'TEST_ONLY'}
            if record:
                account.update(customer_linked=record['status']=='active' and bool(record['customer']),identity_status=record['status'],identity_kind=record['kind'])
            return account
        if record and record['status']!='active':
            raise core.Problem(403,'commerce_identity_pending')
        if self.current_snapshot and path.startswith('/affiliate') and actor not in self.partner_identities and not (record and record['kind'] in ('partner','both')):
            raise core.Problem(403,'blanca_identity_unavailable')
        if method=='POST' and path=='/checkout':
            payload,referral=checkout_intent(data)
            customer=self._customer(actor)
            # Reject a partner using their own code. Resolve inside checkout again
            # for authoritative eligibility; this pilot has no public signup.
            if referral:
                pg, db=self._db()
                with closing(db),pg.read(db):
                    if pg.one(db,'SELECT 1 FROM affiliate_partners WHERE company=%s AND partner=%s AND code=%s',self.company,actor,referral):
                        raise core.Problem(409,'self_referral_forbidden')
            return commerce.checkout(*base,self.service_actor,customer,key,payload,
                                     source='AFFILIATE' if referral else 'ORGANIC',referral=referral,public_actor=actor if record else None)
        if method=='GET' and path=='/orders':
            customer=self._customer(actor)
            pg,db=self._db()
            with closing(db),pg.read(db):
                from madar.postgres_public_commerce import ORDER_HISTORY
                return {'orders':pg.rows(db,ORDER_HISTORY.format(company='%s',customer='%s'),self.company,customer)}
        if method=='GET' and path=='/affiliate':
            return partners.dashboard(*base,actor,reviewed=record is not None)
        if method=='POST' and path=='/affiliate/apply':
            return partners.apply(*base,actor,key,data,reviewed=record is not None)
        if method=='POST' and path=='/affiliate/payouts':
            return partners.request_payout(*base,actor,key,data,reviewed=record is not None)
        if self.finance_enabled and path.startswith('/management/finance'):
            from madar import postgres_affiliate_finance as finance
            if method=='GET' and path=='/management/finance':
                return finance.management(*base,actor,writer=self.finance_writer)
            if method=='POST' and path=='/management/finance/policy':
                return finance.configure(*base,actor,key,data,writer=self.finance_writer)
            match=re.fullmatch(r'/management/finance/partners/([a-f0-9-]{36})/reconcile',path)
            if method=='POST' and match:return finance.reconcile(*base,actor,match[1],key,data,writer=self.finance_writer)
            match=re.fullmatch(r'/management/finance/payouts/([a-f0-9-]{36})/(approve|pay|reject)',path)
            if method=='POST' and match:return finance.transition(*base,actor,match[1],key,data,match[2],writer=self.finance_writer)
        if self.identity_enabled and path.startswith('/management/identity'):
            from madar import postgres_commerce_identity as identity
            if method=='GET' and path=='/management/identity':
                from madar import postgres_storage as pg
                with commerce.owner_read(self.dsn,self.schema,owner_db) as db:
                    self._owner(db,actor)
                    return identity.management(db,self.company,scoped=owner_db is not None)
            if method=='POST' and path=='/management/identity/policy':
                return identity.configure(*base,actor,data,owner_db=owner_db)
            match=re.fullmatch(r'/management/identity/([a-f0-9-]{36})/review',path)
            if method=='POST' and match:
                return identity.review(*base,actor,match[1],data,tuple(self.bindings.values()),owner_db=owner_db)
        if method=='GET' and path=='/management':
            from madar import postgres_storage as pg
            with commerce.owner_read(self.dsn,self.schema,owner_db) as db:
                self._owner(db,actor)
                products=pg.rows(db,'''SELECT p.id,p.name,COALESCE(s.active,1) AS active,
                    COALESCE(o.published,false) AS published,o.online_price,COALESCE(o.collection,'') AS collection,
                    COALESCE(o.description,'') AS description,COALESCE(o.image_url,'') AS image_url,COALESCE(o.revision,0) AS revision
                    FROM products p LEFT JOIN product_settings s ON p.company=s.company AND p.id=s.product
                    LEFT JOIN online_products o ON o.company=p.company AND o.product=p.id WHERE p.company=%s ORDER BY p.name,p.id''',self.company)
                offers=pg.rows(db,'SELECT code,title,published,quantity,fixed_total,collection,revision FROM online_offers WHERE company=%s ORDER BY code',self.company)
                orders=pg.rows(db,'''SELECT d.id,x.acquisition_source,x.channel,SUM(o.total)::BIGINT AS total,
                    CASE WHEN COUNT(DISTINCT COALESCE(o.stage,o.status))=1 THEN MIN(COALESCE(o.stage,o.status)) ELSE 'mixed' END AS status
                    FROM online_orders x JOIN sales_documents d ON d.company=x.company AND d.id=x.document
                    JOIN sales_document_lines l ON l.company=d.company AND l.document=d.id
                    JOIN orders o ON o.company=l.company AND o.id=l.order_id WHERE d.company=%s
                    GROUP BY d.id,x.acquisition_source,x.channel,d.created ORDER BY d.created DESC,d.id''',self.company)
            return {'products':products,'offers':offers,'orders':orders,'partners':partners.management(*base,actor,owner_db=owner_db)}
        match=re.fullmatch(r'/management/products/([a-zA-Z0-9_-]{1,80})',path)
        if method=='POST' and match:
            return commerce.publish(*base,actor,match[1],key,data,owner_db=owner_db)
        match=re.fullmatch(r'/management/offers/([a-zA-Z0-9_-]{1,80})',path)
        if method=='POST' and match:
            return commerce.publish_offer(*base,actor,match[1],key,data,owner_db=owner_db)
        match=re.fullmatch(r'/management/partners/([a-zA-Z0-9_-]{1,80})',path)
        if method=='POST' and match:
            return partners.configure(*base,actor,match[1],key,data,owner_db=owner_db)
        match=re.fullmatch(r'/management/payouts/([a-zA-Z0-9_-]{1,80})/reject',path)
        if method=='POST' and match and not data:
            return partners.reject_payout(*base,actor,match[1],key,owner_db=owner_db)
        raise core.Problem(404,'blanca_route_not_found')
