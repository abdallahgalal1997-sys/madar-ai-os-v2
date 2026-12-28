"""Restricted company-bound execution of the existing public business commands.

The service connection is distinct from ingress and staff roles. Only admitted
operations can access its narrow columns; stock reservation is a fixed routine,
not an UPDATE grant. Public clients never receive these credentials.
"""
from contextlib import closing,contextmanager
from psycopg import sql
from madar import core,postgres_storage as pg,postgres_tenant
from madar.postgres_account_reader import load_company_dsns
from madar.postgres_public_commerce import BINDING,_safe
from madar.postgres_online_commerce import _scope

READ={
 'tenant_bindings':('principal','company'),
 'members':('company','user_id','role'), 'access_releases':('company','version','config'),
 'customers':('company','id','rep'),'flows':('company','version','approval','fulfillment'),
 'products':('company','id','name'),'product_settings':('company','product','active'),
 'online_products':('company','product','published','online_price','collection','description','image_url','revision'),
 'online_offers':('company','code','published','quantity','fixed_total','collection','revision'),
 'sales_documents':('company','id','kind','number','customer','actor','receipt_id'),
 'sales_document_lines':('company','document','order_id'),
 'orders':('company','id','customer','product','actor','qty','total','status','stage','source_sequence'),
 'sales_team_members':('company','team','rep'),
 'online_orders':('company','document','acquisition_source','referral'),
 'affiliate_partners':('company','partner','status','code','rate_bps','revision'),
 'commerce_identities':('company','user_id','status','kind'),
 'affiliate_attributions':('company','document','partner','rate_bps'),
 'affiliate_order_receipts':('company','document','receipt'),
 'affiliate_payout_requests':('company','id','partner','amount','status','created'),
 'affiliate_finance_policies':('company','enabled','review_days','revision','automatic_reconciliation'),
 'affiliate_financial_entries':('company','document','partner','kind','amount'),
 'sales_returns':('company','id','order_id','status'),
 'receipts':('company','id','customer'),
 'journal':('company','ref','kind','amount','credit','debit','posted_at'),
 'customer_refunds':('company','customer'),
 'commands':('company','command_key','actor','fingerprint','result'),
 'audit':('company','id','actor','action','subject'),
}
INSERT={
 'sales_documents':('company','id','kind','number','customer','actor','source_quote'),
 'orders':('company','id','customer','product','actor','version','qty','total','status','stock_rep','expected_delivery_on','delivery_schedule_revision','source_sequence'),
 'order_sales_teams':('company','order_id','team'),
 'sales_document_lines':('company','document','position','order_id','quote_id','list_price','discount_per_unit','sale_unit','pack_size','paid_qty','bonus_qty','allocated_discount','price_tier'),
 'online_orders':('company','document','acquisition_source','referral','offer_code','offer_revision'),
 'affiliate_attributions':('company','document','partner','rate_bps'),
 'affiliate_partners':('company','partner','name','code','status'),
 'affiliate_payout_requests':('company','id','partner','amount','status'),
 'commands':('company','command_key','actor','fingerprint','result'),
 'audit':('company','actor','action','subject'),
 'outbox':('id','event','payload'),
}
HELPERS={'lock_staff_sale':'text','staff_sale_sequence':'text,text','staff_sale_stock':'text,text','staff_return_custody_matches':'text,text'}
FUNCTIONS={
 'public_exec_context':('p_company text','text','actor text,customer text,operation text,command_key text',"""
 BEGIN
   IF NOT ({binding}) THEN RETURN; END IF;
   RETURN QUERY SELECT i.user_id,i.customer,current_setting('madar.exec_op',true),current_setting('madar.exec_key',true)
   FROM commerce_identities i JOIN users u ON u.id=i.user_id JOIN sessions s ON s.user_id=i.user_id
   WHERE i.company=p_company AND i.status='active' AND u.master=0
     AND s.token_hash=current_setting('madar.exec_hash',true) AND s.expires>extract(epoch FROM clock_timestamp())
     AND NOT EXISTS(SELECT 1 FROM members m WHERE m.user_id=i.user_id)
     AND ((current_setting('madar.exec_op',true)='checkout' AND i.kind IN ('customer','both') AND i.customer IS NOT NULL)
       OR (current_setting('madar.exec_op',true) IN ('affiliate.apply','affiliate.payout','affiliate.dashboard') AND i.kind IN ('partner','both')))
     AND (current_setting('madar.exec_op',true)='affiliate.dashboard' OR EXISTS (
       SELECT 1 FROM public_mutation_intents a WHERE a.company=p_company AND a.actor=i.user_id
         AND a.customer IS NOT DISTINCT FROM i.customer AND a.command_key=current_setting('madar.exec_key',true)
         AND a.operation=current_setting('madar.exec_op',true) AND a.fingerprint=current_setting('madar.exec_fingerprint',true)
         AND a.expires_at>clock_timestamp()
         AND a.session_proof=encode(sha256(convert_to('madar-public-intent:'||a.command_key||':'||s.token_hash,'UTF8')),'hex')));
 END;
 """),
 'public_exec_authorize':('p_company text,p_hash text,p_key text,p_op text,p_fingerprint text','text,text,text,text,text','status text,actor text,customer text',"""
 DECLARE c record;
 BEGIN
   IF NOT ({binding}) THEN RAISE EXCEPTION 'execution scope mismatch' USING ERRCODE='42501'; END IF;
   PERFORM pg_advisory_xact_lock_shared(hashtextextended({schema}||':'||p_hash,0));
   IF NOT EXISTS(SELECT 1 FROM sessions WHERE token_hash=p_hash AND expires>extract(epoch FROM clock_timestamp()))
   THEN RETURN QUERY SELECT 'login'::text,NULL::text,NULL::text; RETURN; END IF;
   PERFORM set_config('madar.exec_hash',p_hash,true),set_config('madar.exec_key',p_key,true),
           set_config('madar.exec_op',p_op,true),set_config('madar.exec_fingerprint',p_fingerprint,true);
   IF p_op<>'affiliate.dashboard' THEN
     PERFORM 1 FROM public_mutation_intents a WHERE a.company=p_company AND a.command_key=p_key FOR UPDATE;
   END IF;
   SELECT * INTO c FROM public_exec_context(p_company);
   IF NOT FOUND THEN RETURN QUERY SELECT 'denied'::text,NULL::text,NULL::text; RETURN; END IF;
   RETURN QUERY SELECT 'accepted'::text,c.actor,c.customer;
 END;
 """),
 'public_exec_wholesale_price':('p_company text,p_product text','text,text','allowed boolean,price bigint',"""
 BEGIN
   IF NOT ({binding}) THEN RAISE EXCEPTION 'execution scope mismatch' USING ERRCODE='42501'; END IF;
   RETURN QUERY WITH admitted AS (
     SELECT EXISTS(SELECT 1 FROM public_exec_context(p_company) c
       JOIN commercial_customers cc ON cc.company=p_company AND cc.customer=c.customer
       WHERE c.operation='checkout' AND cc.price_tier='wholesale') AS eligible
   )
   SELECT a.eligible, p.wholesale_price
   FROM admitted a LEFT JOIN LATERAL (
     SELECT cp.wholesale_price FROM commercial_products cp
     JOIN online_products o ON o.company=cp.company AND o.product=cp.product
     LEFT JOIN product_settings ps ON ps.company=cp.company AND ps.product=cp.product
     WHERE a.eligible AND cp.company=p_company AND cp.product=p_product
       AND o.published AND COALESCE(ps.active,1)=1 AND cp.wholesale_price IS NOT NULL
   ) p ON true;
 END;
 """),
 'public_exec_complete':('p_company text,p_key text','text,text','applied boolean',"""
 BEGIN
   IF NOT EXISTS(SELECT 1 FROM public_exec_context(p_company) c WHERE c.command_key=p_key AND c.operation<>'affiliate.dashboard')
   THEN RETURN QUERY SELECT false; RETURN; END IF;
   UPDATE public_mutation_intents SET completed_at=COALESCE(completed_at,clock_timestamp())
   WHERE company=p_company AND command_key=p_key;
   RETURN QUERY SELECT FOUND;
 END;
 """),
 'public_exec_fresh':('p_company text,p_table text,p_id text','text,text,text','present boolean',"""
 DECLARE c record;
 BEGIN
   SELECT * INTO c FROM public_exec_context(p_company) WHERE operation='checkout';
   IF NOT FOUND THEN RETURN QUERY SELECT false; RETURN; END IF;
   IF p_table='orders' THEN
     RETURN QUERY SELECT EXISTS(SELECT 1 FROM orders o WHERE o.company=p_company AND o.id=p_id
       AND o.customer=c.customer AND o.xmin=pg_current_xact_id()::text::xid);
   ELSIF p_table='sales_documents' THEN
     RETURN QUERY SELECT EXISTS(SELECT 1 FROM sales_documents d WHERE d.company=p_company AND d.id=p_id
       AND d.customer=c.customer AND d.xmin=pg_current_xact_id()::text::xid);
   ELSE RETURN QUERY SELECT false; END IF;
 END;
 """),
 'public_exec_event':('p_company text,p_id bigint,p_event text','text,bigint,text','present boolean',"""
 BEGIN
   IF NOT (SELECT present FROM public_exec_pending(p_company)) OR NOT EXISTS(SELECT 1 FROM public_exec_context(p_company) WHERE operation<>'affiliate.dashboard')
   THEN RETURN QUERY SELECT false; RETURN; END IF;
   RETURN QUERY SELECT EXISTS(SELECT 1 FROM audit a WHERE a.company=p_company AND a.id=p_id
     AND a.action=p_event AND a.xmin=pg_current_xact_id()::text::xid);
 END;
 """),
 'public_exec_related':('p_company text,p_table text,p_id text,p_kind text','text,text,text,text','present boolean',"""
 DECLARE c record; allowed boolean;
 BEGIN
   SELECT * INTO c FROM public_exec_context(p_company) WHERE operation IN ('affiliate.payout','affiliate.dashboard');
   IF NOT FOUND THEN RETURN QUERY SELECT false; RETURN; END IF;
   CASE p_table
   WHEN 'document' THEN
     SELECT EXISTS(SELECT 1 FROM affiliate_attributions a WHERE a.company=p_company AND a.partner=c.actor AND a.document=p_id) INTO allowed;
   WHEN 'customer' THEN
     SELECT EXISTS(SELECT 1 FROM affiliate_attributions a JOIN sales_documents d ON d.company=a.company AND d.id=a.document WHERE a.company=p_company AND a.partner=c.actor AND d.customer=p_id) INTO allowed;
   WHEN 'return' THEN
     SELECT EXISTS(SELECT 1 FROM affiliate_attributions a JOIN sales_document_lines l ON l.company=a.company AND l.document=a.document JOIN sales_returns r ON r.company=l.company AND r.order_id=l.order_id WHERE a.company=p_company AND a.partner=c.actor AND r.id=p_id) INTO allowed;
   WHEN 'receipt' THEN
     SELECT EXISTS(SELECT 1 FROM affiliate_attributions a JOIN sales_documents d ON d.company=a.company AND d.id=a.document WHERE a.company=p_company AND a.partner=c.actor AND (d.receipt_id=p_id OR EXISTS(SELECT 1 FROM affiliate_order_receipts r WHERE r.company=a.company AND r.document=a.document AND r.receipt=p_id))) INTO allowed;
   WHEN 'journal' THEN
     IF p_kind='invoice' THEN
       SELECT EXISTS(SELECT 1 FROM affiliate_attributions a JOIN sales_document_lines l ON l.company=a.company AND l.document=a.document WHERE a.company=p_company AND a.partner=c.actor AND l.order_id=p_id) INTO allowed;
     ELSIF p_kind='sale_return' THEN SELECT present INTO allowed FROM public_exec_related(p_company,'return',p_id,'');
     ELSIF p_kind='receipt' THEN SELECT present INTO allowed FROM public_exec_related(p_company,'receipt',p_id,'');
     ELSE allowed:=false; END IF;
   ELSE allowed:=false;
   END CASE;
   RETURN QUERY SELECT allowed;
 END;
 """),
 'public_exec_pending':('p_company text','text','present boolean',"""
 BEGIN
   RETURN QUERY SELECT EXISTS(SELECT 1 FROM public_exec_context(p_company) c JOIN public_mutation_intents a
     ON a.company=p_company AND a.command_key=c.command_key WHERE a.completed_at IS NULL);
 END;
 """),
 'public_exec_reserve':('p_company text,p_order text','text,text','applied boolean',"""
 DECLARE line orders%ROWTYPE; c record;
 BEGIN
   SELECT * INTO c FROM public_exec_context(p_company) WHERE operation='checkout';
   IF NOT FOUND OR NOT (SELECT present FROM public_exec_pending(p_company)) THEN RETURN QUERY SELECT false; RETURN; END IF;
   PERFORM lock_staff_sale(p_company);
   SELECT * INTO line FROM orders o WHERE o.company=p_company AND o.id=p_order
     AND o.customer=c.customer AND o.status='waiting' AND o.stage IS NULL AND o.stock_rep IS NULL
     AND o.xmin=pg_current_xact_id()::text::xid FOR UPDATE;
   IF NOT FOUND THEN RETURN QUERY SELECT false; RETURN; END IF;
   -- The central engine checks the reconciled main/custody ledger before and
   -- after this storage operation. This routine cannot change stock quantity.
   UPDATE products SET reserved=reserved+line.qty WHERE company=p_company AND id=line.product
     AND stock>=reserved+line.qty AND EXISTS(SELECT 1 FROM sales_main_stock_check m
       WHERE m.company=p_company AND m.id=line.product AND m.stock-m.reserved>=line.qty)
     AND EXISTS(SELECT 1 FROM online_products o LEFT JOIN product_settings ps ON ps.company=o.company AND ps.product=o.product
       WHERE o.company=p_company AND o.product=line.product AND o.published AND COALESCE(ps.active,1)=1);
   IF NOT FOUND THEN RETURN QUERY SELECT false; RETURN; END IF;
   UPDATE orders SET stage='preparing' WHERE company=p_company AND id=p_order;
   RETURN QUERY SELECT true;
 END;
 """),
}
# The role has no table-level privileges, UPDATE, DELETE, direct sequence or
# credential grants. Compare exact allowed column / routine signatures.
def require_role(db,schema,principal,*,reads=READ,inserts=INSERT,updates=None,helpers=HELPERS,functions=FUNCTIONS,
                 invoker_views=()):
    updates = updates or {}
    if postgres_tenant.eligible_role(db,schema,principal) is None:raise PermissionError('Ineligible execution login')
    rows=pg.rows(db,"""SELECT c.relname,a.attname,
        has_column_privilege(c.oid,a.attnum,'SELECT') AS r,
        has_column_privilege(c.oid,a.attnum,'INSERT') AS w,
        has_column_privilege(c.oid,a.attnum,'UPDATE') AS u,
        has_column_privilege(c.oid,a.attnum,'REFERENCES') AS unsafe,
        (row_security_active(c.oid) OR (c.relkind='v' AND c.relname=ANY(%s::text[])
            AND COALESCE('security_invoker=true'=ANY(c.reloptions),false))) AS scoped
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace JOIN pg_attribute a ON a.attrelid=c.oid
        WHERE n.nspname=%s AND c.relkind IN ('r','p','v','m','f') AND a.attnum>0 AND NOT a.attisdropped""",
        list(invoker_views),schema)
    expected_r={(t,c) for t,cs in reads.items() for c in cs};expected_w={(t,c) for t,cs in inserts.items() for c in cs}
    expected_u={(t,c) for t,cs in updates.items() for c in cs}
    if ({(r['relname'],r['attname']) for r in rows if r['r']}!=expected_r or
        {(r['relname'],r['attname']) for r in rows if r['w']}!=expected_w or {(r['relname'],r['attname']) for r in rows if r['u']}!=expected_u
        or any(r['unsafe'] or ((r['r'] or r['w'] or r['u']) and not r['scoped']) for r in rows)):
        raise PermissionError('Unexpected execution column privileges')
    if pg.one(db,"""SELECT EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname=%s AND CASE WHEN c.relkind='S' THEN has_sequence_privilege(c.oid,'USAGE,SELECT,UPDATE')
        WHEN c.relkind IN ('r','p','v','m','f') THEN has_table_privilege(c.oid,'DELETE,TRUNCATE,TRIGGER,REFERENCES') ELSE false END) AS unsafe""",schema)['unsafe']:
        raise PermissionError('Unexpected execution relation privileges')
    routines=[name+'('+sig+')' for name,sig in helpers.items()]+[name+'('+sig+')' for name,(_,sig,_,_) in functions.items()]
    if not pg.one(db,"""SELECT COALESCE(bool_and(has_function_privilege(f,'EXECUTE')),true) AND
     NOT EXISTS(SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname=%s
     AND p.prosecdef AND has_function_privilege(p.oid,'EXECUTE')
     AND p.oid NOT IN(SELECT to_regprocedure(x) FROM unnest(%s::text[]) x)) AS safe FROM unnest(%s::text[]) f""",schema,routines,routines)['safe']:
        raise PermissionError('Unexpected execution routine privileges')


def bind(dsn,schema,principal,company):
    _scope(dsn,schema)
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        pg.lock_schema_migrations(db,schema)
        role=postgres_tenant.eligible_role(db,schema,principal)
        if not pg.public_intents_available(db) or role is None or not _safe(db,schema,principal,{}):
            raise ValueError('Fresh restricted execution role and migration 041 required.')
        if pg.one(db,'SELECT 1 AS bound FROM tenant_bindings WHERE principal=%s',role['oid']) or not pg.one(db,'SELECT id FROM companies WHERE id=%s',company):
            raise ValueError('Unbound execution role and existing company required.')
        ns=sql.Identifier(schema);login=sql.Identifier(principal);oid=str(role['oid'])
        db.execute('INSERT INTO tenant_bindings(principal,company) VALUES (%s,%s)',(role['oid'],company))
        db.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(ns,login))
        for name,(args,sig,returns,body) in FUNCTIONS.items():
            qualified=sql.Identifier(schema,name)
            db.execute(sql.SQL('CREATE OR REPLACE FUNCTION {}({}) RETURNS TABLE ({}) LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path=pg_catalog,{},pg_temp AS {}').format(
                qualified,sql.SQL(args),sql.SQL(returns),ns,sql.Literal('#variable_conflict use_column\n'+body.format(binding=BINDING,schema="'"+schema+"'"))))
            db.execute(sql.SQL('REVOKE ALL ON FUNCTION {}({}) FROM PUBLIC').format(qualified,sql.SQL(sig)))
        for name,sig in (HELPERS|{n:v[1] for n,v in FUNCTIONS.items()}).items():
            db.execute(sql.SQL('GRANT EXECUTE ON FUNCTION {}({}) TO {}').format(sql.Identifier(schema,name),sql.SQL(sig),login))
        for privilege,contract in (('SELECT',READ),('INSERT',INSERT)):
            for table,columns in contract.items():
                db.execute(sql.SQL('GRANT {} ({}) ON {} TO {}').format(sql.SQL(privilege),sql.SQL(',').join(map(sql.Identifier,columns)),sql.Identifier(schema,table),login))
        # Some commerce tables are deny-by-default. Make a role-specific
        # permissive and restrictive pair, so existing generic tenant policies
        # cannot bypass the live admission predicate.
        context=lambda field: f'(SELECT {field} FROM {schema}.public_exec_context(company))'
        op=context('operation');actor=context('actor');customer=context('customer');key=context('command_key')
        base=f'{actor} IS NOT NULL'
        checkout=f"{op}='checkout'"
        related=lambda kind,column,extra="''": f"(SELECT present FROM {schema}.public_exec_related(company,'{kind}',{column},{extra}))"
        read_rules={
            'commands':f'command_key={key} AND {op}<>\'affiliate.dashboard\'',
            'audit':f"(({op}='checkout' AND action IN ('order.created','order.preparing','sales_document.created','online.order.created','inventory.reserved','affiliate.commission.updated')) OR ({op} IN ('affiliate.apply','affiliate.payout') AND actor={actor} AND action IN ('affiliate.applied','affiliate.payout.requested')))",
            'affiliate_partners':f"({op}='checkout' OR partner={actor})",
            'affiliate_attributions':f"({op}='checkout' OR partner={actor})",
            'affiliate_financial_entries':f'partner={actor}',
            'affiliate_payout_requests':f'partner={actor}',
            'commerce_identities':f"({checkout} OR user_id={actor})",
            'sales_documents':f"({checkout} OR {related('document','id')})",
            'sales_document_lines':f"({checkout} OR {related('document','document')})",
            'affiliate_order_receipts':related('document','document'),
            'sales_returns':related('return','id'),
            'receipts':related('receipt','id'),
            'journal':related('journal','ref','kind'),
            'customer_refunds':related('customer','customer'),
            'affiliate_finance_policies':f"{op} IN ('affiliate.dashboard','affiliate.payout')",
        
        }
        for table in ('members','access_releases','customers','flows','products','product_settings','online_products','online_offers','orders','sales_team_members','online_orders'):
            read_rules[table]=checkout
        for table in READ:
            if table=='tenant_bindings':continue
            rule=f'({base}) AND ({read_rules.get(table,"true")})'
            for mode in ('PERMISSIVE','RESTRICTIVE'):
                db.execute(sql.SQL('CREATE POLICY {} ON {} AS {} FOR SELECT TO {} USING ({})').format(
                    sql.Identifier('public_exec_read_'+mode.lower()+'_'+oid),sql.Identifier(schema,table),sql.SQL(mode),login,sql.SQL(rule)))
        checkout=f"{op}='checkout'"
        document=lambda table: f"(SELECT present FROM {schema}.public_exec_fresh({table}.company,'sales_documents',{table}.document))"
        order=lambda table: f"(SELECT present FROM {schema}.public_exec_fresh({table}.company,'orders',{table}.order_id))"
        # Context expressions refer to the INSERT target's company, not subquery columns.
        checks={
            'sales_documents':f"{checkout} AND kind='orders' AND customer={customer} AND source_quote IS NULL AND receipt_id IS NULL AND EXISTS(SELECT 1 FROM {schema}.members m WHERE m.company=sales_documents.company AND m.user_id=sales_documents.actor AND m.role='owner')",
            'orders':f"{checkout} AND customer={customer} AND status='waiting' AND stage IS NULL AND stock_rep IS NULL AND EXISTS(SELECT 1 FROM {schema}.members m WHERE m.company=orders.company AND m.user_id=orders.actor AND m.role='owner')",
            'order_sales_teams':f"{checkout} AND {order('order_sales_teams')}",
            'sales_document_lines':f"{checkout} AND quote_id IS NULL AND {document('sales_document_lines')} AND {order('sales_document_lines')}",
            'online_orders':f"{checkout} AND acquisition_source IN ('ORGANIC','AFFILIATE') AND {document('online_orders')}",
            'affiliate_attributions':f"{checkout} AND partner<>{actor} AND {document('affiliate_attributions')}",
            'affiliate_partners':f"{op}='affiliate.apply' AND partner={actor} AND status='pending' AND rate_bps=0",
            'affiliate_payout_requests':f"{op}='affiliate.payout' AND partner={actor} AND status='pending'",
            'commands':f"command_key={key} AND (({checkout} AND EXISTS(SELECT 1 FROM {schema}.members m WHERE m.company=commands.company AND m.user_id=commands.actor AND m.role='owner')) OR ({op} IN ('affiliate.apply','affiliate.payout') AND actor={actor}))",
            'audit':f"(({checkout} AND action IN ('order.created','order.preparing','sales_document.created','online.order.created','inventory.reserved','affiliate.commission.updated') AND EXISTS(SELECT 1 FROM {schema}.members m WHERE m.company=audit.company AND m.user_id=audit.actor AND m.role='owner')) OR ({op}='affiliate.apply' AND action='affiliate.applied' AND actor={actor}) OR ({op}='affiliate.payout' AND action='affiliate.payout.requested' AND actor={actor}))",
            'outbox':f"(SELECT present FROM {schema}.public_exec_event(outbox.payload::jsonb->>'company',outbox.id,outbox.event))"
        }
        for table,rule in checks.items():
            if table!='outbox':rule=f'({base}) AND (SELECT present FROM {schema}.public_exec_pending(company)) AND ({rule})'
            for mode in ('PERMISSIVE','RESTRICTIVE'):
                db.execute(sql.SQL('CREATE POLICY {} ON {} AS {} FOR INSERT TO {} WITH CHECK ({})').format(
                    sql.Identifier('public_exec_insert_'+mode.lower()+'_'+oid),sql.Identifier(schema,table),sql.SQL(mode),login,sql.SQL(rule)))


class Executor:
    def __init__(self,dsn,schema,company,config):
        _scope(dsn,schema);self.schema=schema;self.company=company
        try:
            self.dsn=load_company_dsns(dsn,config)[company]
            with self.transaction():pass
        except (OSError,ValueError,KeyError,core.Problem,pg.DatabaseError):
            raise ValueError('Invalid restricted public execution configuration') from None

    def check_role(self,db):
        require_role(db,self.schema,db.info.user)

    @contextmanager
    def transaction(self,*,writable=True):
        try:
            with closing(pg.connect(self.dsn,self.schema)) as db,postgres_tenant.tenant_transaction(db,self.schema,self.company,writable=writable):
                self.check_role(db)
                yield db
        except (PermissionError,pg.DatabaseError):
            raise core.Problem(503,'commerce_execution_scope_unavailable') from None
