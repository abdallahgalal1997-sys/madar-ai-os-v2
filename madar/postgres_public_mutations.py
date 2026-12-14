"""Session-bound ingress for checkout and partner commands in disposable staging.

The public database principal can admit only a short-lived fingerprint, never
modify business tables, prices, reservations, journals, or command results.
The existing trusted transaction engine consumes the authorization and executes
the original command under the same business lock and idempotency contract.
No queued command is automatically executed, and no credential/payload is stored.
"""
import json
from contextlib import closing
from uuid import UUID
from psycopg import sql
from madar import core, postgres_storage as pg, postgres_tenant
from madar.postgres_online_commerce import _scope
from madar.postgres_public_commerce import BINDING, PublicReader, _safe

OPERATIONS={'checkout','affiliate.apply','affiliate.payout'}

FUNCTIONS={
    'public_admit_mutation': ('p_company text,p_hash text,p_key text,p_operation text,p_fingerprint text',
      'text,text,text,text,text', '''
        DECLARE buyer text; linked text; proof text; prior public_mutation_intents%ROWTYPE;
        BEGIN
          IF NOT ({binding}) THEN RAISE EXCEPTION 'public mutation scope mismatch' USING ERRCODE='42501'; END IF;
          IF p_key IS NULL OR p_key !~ '^[0-9a-f]{{8}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{4}}-[0-9a-f]{{12}}$'
             OR p_operation IS NULL OR p_operation NOT IN ('checkout','affiliate.apply','affiliate.payout')
             OR p_fingerprint IS NULL OR p_fingerprint !~ '^[0-9a-f]{{64}}$'
          THEN RETURN QUERY SELECT 'invalid'::text,NULL::text,NULL::text; RETURN; END IF;
          IF NOT EXISTS(SELECT 1 FROM sessions WHERE token_hash=p_hash AND expires>extract(epoch FROM clock_timestamp()))
          THEN RETURN QUERY SELECT 'login'::text,NULL::text,NULL::text; RETURN; END IF;
          SELECT i.user_id,i.customer INTO buyer,linked FROM commerce_identities i
            JOIN sessions s ON s.user_id=i.user_id JOIN users u ON u.id=i.user_id
            WHERE i.company=p_company AND i.status='active' AND u.master=0
            AND s.token_hash=p_hash AND s.expires>extract(epoch FROM clock_timestamp())
            AND NOT EXISTS(SELECT 1 FROM members m WHERE m.user_id=i.user_id)
            AND ((p_operation='checkout' AND i.kind IN ('customer','both') AND i.customer IS NOT NULL)
              OR (p_operation IN ('affiliate.apply','affiliate.payout') AND i.kind IN ('partner','both')));
          IF buyer IS NULL THEN RETURN QUERY SELECT 'forbidden'::text,NULL::text,NULL::text; RETURN; END IF;
          proof := encode(sha256(convert_to('madar-public-intent:'||p_key||':'||p_hash,'UTF8')),'hex');
          PERFORM pg_advisory_xact_lock(hashtextextended('madar-public-intent:'||p_company||':'||buyer,0));
          DELETE FROM public_mutation_intents WHERE company=p_company AND actor=buyer AND expires_at<=clock_timestamp();
          SELECT * INTO prior FROM public_mutation_intents WHERE company=p_company AND command_key=p_key FOR UPDATE;
          IF NOT FOUND THEN
            IF (SELECT count(*) FROM public_mutation_intents WHERE company=p_company AND actor=buyer)>=100
            THEN RETURN QUERY SELECT 'limited'::text,NULL::text,NULL::text; RETURN; END IF;
            INSERT INTO public_mutation_intents(company,command_key,actor,customer,operation,fingerprint,session_proof,expires_at)
              VALUES(p_company,p_key,buyer,linked,p_operation,p_fingerprint,proof,clock_timestamp()+interval '15 minutes')
              ON CONFLICT(company,command_key) DO NOTHING;
            SELECT * INTO prior FROM public_mutation_intents WHERE company=p_company AND command_key=p_key FOR UPDATE;
          END IF;
          IF prior.actor IS DISTINCT FROM buyer OR prior.customer IS DISTINCT FROM linked
             OR prior.operation IS DISTINCT FROM p_operation OR prior.fingerprint IS DISTINCT FROM p_fingerprint
          THEN RETURN QUERY SELECT 'conflict'::text,NULL::text,NULL::text; RETURN; END IF;
          UPDATE public_mutation_intents SET session_proof=proof WHERE company=p_company AND command_key=p_key;
          RETURN QUERY SELECT 'accepted'::text,buyer,linked;
        END;
      ''','status text,actor text,customer text'),
}


def fingerprint(operation,data):
    return core.digest(json.dumps([operation,data],sort_keys=True,separators=(',',':')))


def validate_key(key):
    try:
        if not key or str(UUID(key))!=key:raise ValueError()
    except (TypeError,ValueError,AttributeError):
        raise core.Problem(400,'idempotency_key_required') from None


def bind(dsn,schema,principal,company):
    _scope(dsn,schema)
    if not schema.startswith('madar_pilot_c14_'):raise ValueError('Public mutation scope requires C14.')
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        pg.lock_schema_migrations(db,schema)
        role=postgres_tenant.eligible_role(db,schema,principal)
        if not pg.public_intents_available(db) or role is None or not _safe(db,schema,principal,FUNCTIONS):
            raise ValueError('Fresh restricted mutation role and migration 041 required.')
        if pg.one(db,'SELECT 1 AS bound FROM tenant_bindings WHERE principal=%s',role['oid']) or not pg.one(db,'SELECT id FROM companies WHERE id=%s',company):
            raise ValueError('Unbound mutation role and existing company required.')
        db.execute('INSERT INTO tenant_bindings(principal,company) VALUES (%s,%s)',(role['oid'],company))
        login=sql.Identifier(principal)
        db.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(sql.Identifier(schema),login))
        db.execute(sql.SQL('GRANT SELECT(principal,company) ON {} TO {}').format(sql.Identifier(schema,'tenant_bindings'),login))
        for name,(args,signature,body,returns) in FUNCTIONS.items():
            qualified=sql.Identifier(schema,name)
            db.execute(sql.SQL('CREATE OR REPLACE FUNCTION {}({}) RETURNS TABLE ({}) LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path=pg_catalog,{},pg_temp AS {}').format(
                qualified,sql.SQL(args),sql.SQL(returns),sql.Identifier(schema),sql.Literal('#variable_conflict use_column\n'+body.format(binding=BINDING))))
            db.execute(sql.SQL('REVOKE ALL ON FUNCTION {}({}) FROM PUBLIC').format(qualified,sql.SQL(signature)))
            db.execute(sql.SQL('GRANT EXECUTE ON FUNCTION {}({}) TO {}').format(qualified,sql.SQL(signature),login))


class IntentWriter(PublicReader):
    functions=FUNCTIONS
    writable=True

    def admit(self,token,key,operation,data):
        validate_key(key)
        if operation not in OPERATIONS:raise core.Problem(400,'invalid_public_operation')
        with self.transaction() as db:
            row=pg.one(db,'SELECT * FROM public_admit_mutation(%s,%s,%s,%s,%s)',self.company,core.digest(token),key,operation,fingerprint(operation,data))
        if row['status']=='accepted':return row
        code,error={'login':(401,'login_required'),'forbidden':(403,'commerce_identity_pending'),
                    'conflict':(409,'idempotency_conflict'),'limited':(429,'commerce_rate_limited'),
                    'invalid':(400,'invalid_public_operation')}[row['status']]
        raise core.Problem(code,error)


def authorize(db,company,actor,customer,key,operation,data,token,*,scoped=False):
    """Called after session and shared business locks, before command replay."""
    validate_key(key)
    if scoped:
        row=pg.one(db,'SELECT * FROM public_exec_authorize(%s,%s,%s,%s,%s)',company,core.digest(token),key,operation,fingerprint(operation,data))
        if row['status']=='login':raise core.Problem(401,'login_required')
        if row['status']!='accepted':raise core.Problem(409,'public_mutation_not_admitted')
        if row['actor']!=actor or (operation=='checkout' and row['customer']!=customer):raise core.Problem(403,'blanca_identity_unavailable')
        return
    current=core.identity(db,token,backend=pg)
    if current['id']!=actor or current['master']:
        raise core.Problem(403,'blanca_identity_unavailable')
    identity=pg.one(db,"""SELECT i.customer,i.kind FROM commerce_identities i
        WHERE i.company=%s AND i.user_id=%s AND i.status='active'
          AND NOT EXISTS(SELECT 1 FROM members m WHERE m.user_id=i.user_id)""",company,actor)
    if not identity or (operation=='checkout' and (identity['kind'] not in ('customer','both') or not customer or identity['customer']!=customer)) or (
            operation!='checkout' and identity['kind'] not in ('partner','both')):
        raise core.Problem(403,'blanca_identity_unavailable')
    intent=pg.one(db,"""SELECT actor,customer,operation,fingerprint,session_proof FROM public_mutation_intents
        WHERE company=%s AND command_key=%s AND expires_at>clock_timestamp() FOR UPDATE""",company,key)
    if (not intent or intent['actor']!=actor or intent['customer']!=identity['customer']
        or intent['operation']!=operation or intent['fingerprint']!=fingerprint(operation,data)
        or intent['session_proof']!=core.digest('madar-public-intent:'+key+':'+core.digest(token))):
        raise core.Problem(409,'public_mutation_not_admitted')


def complete(db,company,key,*,scoped=False):
    if scoped:
        if not pg.one(db,'SELECT * FROM public_exec_complete(%s,%s)',company,key)['applied']:
            raise core.Problem(409,'public_mutation_not_admitted')
        return
    result=db.execute('UPDATE public_mutation_intents SET completed_at=COALESCE(completed_at,clock_timestamp()) WHERE company=%s AND command_key=%s',(company,key))
    if result.rowcount!=1:raise core.Problem(409,'public_mutation_not_admitted')
