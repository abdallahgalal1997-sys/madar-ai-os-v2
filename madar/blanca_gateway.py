"""Loopback-only C10 commerce HTTP adapter. Never use with production data.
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
    def __init__(self, dsn, schema, company, service_actor, customer_bindings):
        # Check before importing the optional driver; default runtime never needs it.
        if (os.environ.get('MADAR_ENV')!='test' or not dsn or
                dsn!=os.environ.get('MADAR_TEST_POSTGRES_DSN') or
                not isinstance(schema,str) or not re.fullmatch(r'madar_pilot_c07_[a-z0-9_]{1,40}',schema)):
            raise ValueError('BLANCA gateway requires disposable C07 PostgreSQL test schema.')
        if not company or not service_actor or not isinstance(customer_bindings,dict) or not all(
                isinstance(k,str) and k and isinstance(v,str) and v for k,v in customer_bindings.items()):
            raise ValueError('Explicit fixture company, service actor and customer bindings required.')
        self.dsn, self.schema, self.company, self.service_actor = dsn,schema,company,service_actor
        self.bindings = MappingProxyType(dict(customer_bindings))

    def _db(self):
        from madar import postgres_storage as pg
        return pg, pg.connect(self.dsn,self.schema)

    def login(self, data):
        if set(data)!={'email','password'}:
            raise core.Problem(400,'invalid_login_fields')
        pg, db = self._db()
        with closing(db):
            return core.login(db,data,backend=pg)

    def logout(self, token):
        pg, db = self._db()
        with closing(db),pg.write(db):
            core.revoke_session(db,token,backend=pg)

    def _user(self, token):
        pg, db = self._db()
        with closing(db),pg.read(db):
            user=core.identity(db,token,backend=pg)
            if user['master']:
                raise core.Problem(403,'blanca_identity_unavailable')
            return user['id']

    def _owner(self, db, actor):
        from madar import postgres_online_commerce as commerce
        commerce._owner(db,self.company,actor)

    def _customer(self, actor):
        if actor not in self.bindings:
            raise core.Problem(403,'online_customer_not_linked')
        return self.bindings[actor]

    def dispatch(self, method, path, token, key, data):
        from madar import postgres_online_commerce as commerce, postgres_affiliate as partners
        base=(self.dsn,self.schema,self.company)
        if method=='GET' and path=='/catalog':
            return {'mode':'TEST_ONLY','products':commerce.catalog(*base),'offers':commerce.offers(*base)}
        actor=self._user(token)
        if method=='GET' and path=='/account':
            return {'customer_linked':actor in self.bindings,'mode':'TEST_ONLY'}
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
                                     source='AFFILIATE' if referral else 'ORGANIC',referral=referral)
        if method=='GET' and path=='/orders':
            customer=self._customer(actor)
            pg,db=self._db()
            with closing(db),pg.read(db):
                return {'orders':pg.rows(db,'''SELECT d.id, SUM(o.total)::BIGINT AS total,
                    CASE WHEN COUNT(DISTINCT COALESCE(o.stage,o.status))=1 THEN MIN(COALESCE(o.stage,o.status)) ELSE 'mixed' END AS status
                    FROM online_orders x JOIN sales_documents d ON d.company=x.company AND d.id=x.document
                    JOIN sales_document_lines l ON l.company=d.company AND l.document=d.id
                    JOIN orders o ON o.company=l.company AND o.id=l.order_id
                    WHERE d.company=%s AND d.customer=%s GROUP BY d.id,d.created ORDER BY d.created DESC,d.id''',self.company,customer)}
        if method=='GET' and path=='/affiliate':
            return partners.dashboard(*base,actor)
        if method=='POST' and path=='/affiliate/apply':
            return partners.apply(*base,actor,key,data)
        if method=='POST' and path=='/affiliate/payouts':
            return partners.request_payout(*base,actor,key,data)
        if method=='GET' and path=='/management':
            pg,db=self._db()
            with closing(db),pg.read(db):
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
            return {'products':products,'offers':offers,'orders':orders,'partners':partners.management(*base,actor)}
        match=re.fullmatch(r'/management/products/([a-zA-Z0-9_-]{1,80})',path)
        if method=='POST' and match:
            return commerce.publish(*base,actor,match[1],key,data)
        match=re.fullmatch(r'/management/offers/([a-zA-Z0-9_-]{1,80})',path)
        if method=='POST' and match:
            return commerce.publish_offer(*base,actor,match[1],key,data)
        match=re.fullmatch(r'/management/partners/([a-zA-Z0-9_-]{1,80})',path)
        if method=='POST' and match:
            return partners.configure(*base,actor,match[1],key,data)
        match=re.fullmatch(r'/management/payouts/([a-zA-Z0-9_-]{1,80})/reject',path)
        if method=='POST' and match and not data:
            return partners.reject_payout(*base,actor,match[1],key)
        raise core.Problem(404,'blanca_route_not_found')
