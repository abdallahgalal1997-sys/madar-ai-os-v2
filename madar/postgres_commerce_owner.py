"""Company-bound owner management connection for the 041 BLANCA pilot."""
from contextlib import closing, contextmanager
from psycopg import sql
from madar import core, postgres_storage as pg, postgres_tenant
from madar.postgres_online_commerce import _owner, _scope
from madar.postgres_public_commerce import BINDING, _safe
from madar.postgres_public_execution import Executor, READ as EXEC_READ, require_role

READ = {table: EXEC_READ[table] for table in (
    'tenant_bindings', 'members', 'access_releases', 'products', 'product_settings',
    'sales_documents', 'sales_document_lines', 'orders', 'online_orders',
    'affiliate_attributions', 'affiliate_order_receipts', 'affiliate_payout_requests',
    'affiliate_finance_policies', 'affiliate_financial_entries', 'sales_returns',
    'receipts', 'journal', 'customer_refunds', 'commands', 'audit',
)}
READ.update(
    online_products=EXEC_READ['online_products'],
    online_offers=EXEC_READ['online_offers']+('title',),
    online_orders=EXEC_READ['online_orders']+('channel',),
    sales_documents=EXEC_READ['sales_documents']+('created',),
    affiliate_partners=EXEC_READ['affiliate_partners']+('name',),
    commerce_identities=('company','user_id','kind','status','name','phone','address','customer','revision','created'),
    commerce_store_policies=('company','signup_enabled','revision','actor'),
    customer_contacts=('company','customer','phone'),
    workspace_releases=('company','version','config'),
)
INSERT = {
    'online_products':READ['online_products'],
    'online_offers':READ['online_offers'],
    'commerce_store_policies':READ['commerce_store_policies'],
    'customers':('company','id','name','rep'),
    'customer_contacts':('company','customer','phone','address','revision'),
    'commands':READ['commands'],
    'audit':('company','actor','action','subject'),
    'outbox':('id','event','payload'),
}
UPDATE = {
    'online_products':tuple(c for c in READ['online_products'] if c not in ('company','product')),
    'online_offers':tuple(c for c in READ['online_offers'] if c not in ('company','code')),
    'commerce_store_policies':('signup_enabled','revision','actor'),
    'commerce_identities':('status','customer','revision'),
    'affiliate_partners':('status','rate_bps','revision'),
    'affiliate_payout_requests':('status',),
}
HELPERS = {'lock_staff_sale':'text'}
FUNCTIONS = {
    'commerce_owner_context':('p_company text','text','actor text',"""
    BEGIN
      IF NOT ({binding}) THEN RETURN; END IF;
      RETURN QUERY SELECT m.user_id FROM members m
        JOIN sessions s ON s.user_id=m.user_id JOIN users u ON u.id=m.user_id
        WHERE m.company=p_company AND m.role='owner' AND u.master=0
          AND s.token_hash=current_setting('madar.owner_session',true)
          AND s.expires>extract(epoch FROM clock_timestamp());
    END;
    """),
    'commerce_owner_email':('p_company text,p_target text','text,text','email text',"""
    BEGIN
      IF NOT EXISTS (SELECT 1 FROM commerce_owner_context(p_company)) THEN RETURN; END IF;
      RETURN QUERY SELECT u.email FROM users u JOIN commerce_identities i ON i.user_id=u.id
        WHERE i.company=p_company AND i.user_id=p_target;
    END;
    """),
    'commerce_owner_review_session':('p_company text,p_target text,p_revoke boolean','text,text,boolean','allowed boolean',"""
    DECLARE session_hash text;
    BEGIN
      IF NOT EXISTS(SELECT 1 FROM commerce_owner_context(p_company))
        OR NOT EXISTS(SELECT 1 FROM commerce_identities i JOIN users u ON u.id=i.user_id
          WHERE i.company=p_company AND i.user_id=p_target AND u.master=0
            AND NOT EXISTS(SELECT 1 FROM members m WHERE m.user_id=i.user_id))
      THEN RETURN QUERY SELECT false; RETURN; END IF;
      PERFORM pg_advisory_xact_lock(hashtextextended({schema}||':user-sessions:'||p_target,0));
      FOR session_hash IN SELECT s.token_hash FROM sessions s WHERE s.user_id=p_target ORDER BY s.token_hash LOOP
        PERFORM pg_advisory_xact_lock(hashtextextended({schema}||':'||session_hash,0));
      END LOOP;
      IF p_revoke THEN
        DELETE FROM sessions WHERE user_id=p_target
          AND NOT EXISTS(SELECT 1 FROM members m WHERE m.user_id=p_target)
          AND EXISTS(SELECT 1 FROM users u WHERE u.id=p_target AND u.master=0);
      END IF;
      RETURN QUERY SELECT true;
    END;
    """),
    'commerce_owner_event':('p_company text,p_id bigint,p_event text','text,bigint,text','present boolean',"""
    BEGIN
      RETURN QUERY SELECT EXISTS(SELECT 1 FROM audit a JOIN commerce_owner_context(p_company) o ON o.actor=a.actor
        WHERE a.company=p_company AND a.id=p_id AND a.action=p_event AND a.xmin=pg_current_xact_id()::text::xid);
    END;
    """),
}


def bind(dsn,schema,principal,company):
    _scope(dsn,schema)
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        pg.lock_schema_migrations(db,schema)
        role=postgres_tenant.eligible_role(db,schema,principal)
        if not pg.public_intents_available(db) or role is None or not _safe(db,schema,principal,{}):
            raise ValueError('Fresh restricted owner role and migration 041 required.')
        if pg.one(db,'SELECT 1 FROM tenant_bindings WHERE principal=%s',role['oid']) or not pg.one(db,'SELECT 1 FROM companies WHERE id=%s',company):
            raise ValueError('Unbound role and existing company required.')
        ns,login=sql.Identifier(schema),sql.Identifier(principal)
        db.execute('INSERT INTO tenant_bindings(principal,company) VALUES (%s,%s)',(role['oid'],company))
        db.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(ns,login))
        for name,(args,signature,returns,body) in FUNCTIONS.items():
            target=sql.Identifier(schema,name)
            body='#variable_conflict use_column\n'+body.format(binding=BINDING,schema=sql.Literal(schema).as_string(db))
            db.execute(sql.SQL('CREATE OR REPLACE FUNCTION {}({}) RETURNS TABLE ({}) LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path=pg_catalog,{},pg_temp AS {}').format(
                target,sql.SQL(args),sql.SQL(returns),ns,sql.Literal(body)))
            db.execute(sql.SQL('REVOKE ALL ON FUNCTION {}({}) FROM PUBLIC').format(target,sql.SQL(signature)))
        for name,signature in (HELPERS|{name:spec[1] for name,spec in FUNCTIONS.items()}).items():
            db.execute(sql.SQL('GRANT EXECUTE ON FUNCTION {}({}) TO {}').format(sql.Identifier(schema,name),sql.SQL(signature),login))
        owner=f'(SELECT actor FROM {schema}.commerce_owner_context(company))'
        base=f'{owner} IS NOT NULL'
        rules={
            'commands':f'actor={owner}',
            'audit':f"""actor={owner} AND action IN ('online.product.updated','price.updated','online.offer.updated',
                'affiliate.policy.updated','affiliate.payout.rejected','commerce.policy.updated',
                'commerce.identity.active','commerce.identity.disabled','customer.created')""",
            'commerce_store_policies':f'actor={owner}',
            'affiliate_payout_requests':"status='rejected'",
            'customers':'rep IS NULL',
            'outbox':f"(SELECT present FROM {schema}.commerce_owner_event(payload::jsonb->>'company',id,event))",
        }
        for operation,contract in (('SELECT',READ),('INSERT',INSERT),('UPDATE',UPDATE)):
            for table,columns in contract.items():
                target=sql.Identifier(schema,table)
                db.execute(sql.SQL('GRANT {} ({}) ON {} TO {}').format(
                    sql.SQL(operation),sql.SQL(', ').join(map(sql.Identifier,columns)),target,login))
                if table=='tenant_bindings':continue
                read_rule=f'({base}) AND ({rules[table]})' if table in ('commands','audit') else base
                guard=read_rule if operation=='SELECT' else f'({base}) AND ({rules.get(table,"true")})'
                if table=='outbox':guard=rules[table]
                condition=sql.SQL('USING ({})').format(sql.SQL(guard)) if operation=='SELECT' else sql.SQL('WITH CHECK ({})').format(sql.SQL(guard))
                if operation=='UPDATE':
                    old=f"({base}) AND status='pending'" if table=='affiliate_payout_requests' else base
                    condition=sql.SQL('USING ({}) ').format(sql.SQL(old))+condition
                for mode in ('PERMISSIVE','RESTRICTIVE'):
                    name=sql.Identifier(f'commerce_owner_{operation.lower()}_{mode[0].lower()}_{role["oid"]}')
                    db.execute(sql.SQL('CREATE POLICY {} ON {} AS {} FOR {} TO {} {}').format(
                        name,target,sql.SQL(mode),sql.SQL(operation),login,condition))


class OwnerExecutor(Executor):
    def check_role(self,db):
        require_role(db,self.schema,db.info.user,reads=READ,inserts=INSERT,updates=UPDATE,helpers=HELPERS,functions=FUNCTIONS)

    @contextmanager
    def owner_transaction(self,token,*,writable):
        with self.transaction(writable=writable) as db:
            digest=core.digest(token)
            pg.lock_session(db,digest,shared=True)
            db.execute("SELECT set_config('madar.owner_session',%s,true)",(digest,))
            row=pg.one(db,'SELECT * FROM commerce_owner_context(%s)',self.company)
            if not row:raise core.Problem(403,'forbidden')
            _owner(db,self.company,row['actor'])
            yield db,row['actor']
