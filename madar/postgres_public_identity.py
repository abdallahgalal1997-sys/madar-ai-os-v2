"""Constrained isolated public identity creation/throttling; no credential reads.

The application reuses core's credential encoder and commerce registration
validation. Definer functions only create a new pending identity and increment
rate buckets. No update to established users, accounts, sessions or finances.
"""
from contextlib import closing
from psycopg import sql
import json
from madar import core, master_access, postgres_storage as pg, postgres_tenant
from madar.postgres_online_commerce import _scope
from madar.postgres_public_commerce import BINDING, PublicReader, _safe

FUNCTIONS={
    'public_identity_owner_access': ('p_company text,p_actor text','text,text', """
        BEGIN
          IF NOT ({binding}) THEN RAISE EXCEPTION 'public identity scope mismatch' USING ERRCODE='42501'; END IF;
          PERFORM lock_staff_sale(p_company);
          IF NOT EXISTS(SELECT 1 FROM members WHERE company=p_company AND user_id=p_actor AND role='owner')
          THEN RETURN; END IF;
          RETURN QUERY SELECT COALESCE(a.version,0)::bigint,a.config FROM (SELECT 1) seed
            LEFT JOIN LATERAL (SELECT r.version,r.config FROM access_releases r WHERE r.company=p_company ORDER BY r.version DESC LIMIT 1) a ON true;
        END;
    """,'version bigint,config text'),
    'public_identity_throttle': ('p_company text,p_peer text,p_email text','text,text,text', '''
        DECLARE win bigint; peer_count integer; email_count integer;
        BEGIN
          IF NOT ({binding}) THEN RAISE EXCEPTION 'public identity scope mismatch' USING ERRCODE='42501'; END IF;
          IF p_peer !~ '^[0-9a-f]{{64}}$' OR p_email !~ '^[0-9a-f]{{64}}$' OR p_peer=p_email THEN
            RAISE EXCEPTION 'invalid rate bucket' USING ERRCODE='22023';
          END IF;
          win := floor(extract(epoch FROM statement_timestamp())/900)::bigint*900;
          INSERT INTO commerce_auth_limits(company,bucket,window_start,attempts) VALUES (p_company,p_peer,win,1)
          ON CONFLICT(company,bucket,window_start) DO UPDATE SET attempts=LEAST(commerce_auth_limits.attempts+1,10000)
          RETURNING attempts INTO peer_count;
          INSERT INTO commerce_auth_limits(company,bucket,window_start,attempts) VALUES (p_company,p_email,win,1)
          ON CONFLICT(company,bucket,window_start) DO UPDATE SET attempts=LEAST(commerce_auth_limits.attempts+1,10000)
          RETURNING attempts INTO email_count;
          DELETE FROM commerce_auth_limits WHERE company=p_company AND window_start<win-900;
          RETURN QUERY SELECT peer_count<=60 AND email_count<=8;
        END;
    ''','allowed boolean'),
    'public_identity_register': ('p_company text,p_actor text,p_uid text,p_email text,p_password text,p_name text,p_phone text,p_address text,p_kind text','text,text,text,text,text,text,text,text,text', '''
        DECLARE new_id text;
        BEGIN
          IF NOT ({binding}) THEN RAISE EXCEPTION 'public identity scope mismatch' USING ERRCODE='42501'; END IF;
          PERFORM lock_staff_sale(p_company);
          IF NOT EXISTS(SELECT 1 FROM members WHERE company=p_company AND user_id=p_actor AND role='owner')
             OR NOT EXISTS(SELECT 1 FROM commerce_store_policies WHERE company=p_company AND signup_enabled)
          THEN RETURN QUERY SELECT 'disabled'::text; RETURN; END IF;
          IF p_uid !~ '^[0-9a-f-]{{36}}$' OR p_password !~ '^[0-9a-f]{{32}}:[0-9a-f]{{128}}$'
             OR length(p_email)>254 OR p_email<>lower(p_email) OR p_email !~ '^[^@[:space:]]+@[^@[:space:]]+[.][^@[:space:]]+$'
             OR p_kind NOT IN ('customer','partner','both') OR (p_kind<>'partner' AND btrim(p_address)='')
          THEN RAISE EXCEPTION 'invalid public identity' USING ERRCODE='22023'; END IF;
          INSERT INTO users(id,email,password,master) VALUES (p_uid,p_email,p_password,0)
          ON CONFLICT(email) DO NOTHING RETURNING id INTO new_id;
          IF new_id IS NOT NULL THEN
            INSERT INTO commerce_identities(company,user_id,kind,name,phone,address)
            VALUES (p_company,new_id,p_kind,p_name,p_phone,p_address);
            INSERT INTO audit(company,actor,action,subject) VALUES (p_company,p_actor,'commerce.identity.requested',new_id);
          END IF;
          RETURN QUERY SELECT 'received'::text;
        END;
    ''','status text'),
}


def bind(dsn,schema,principal,company):
    _scope(dsn,schema)
    if not schema.startswith('madar_pilot_c14_'):raise ValueError('Public identity requires C14.')
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        pg.lock_schema_migrations(db,schema)
        role=postgres_tenant.eligible_role(db,schema,principal)
        if not pg.commerce_identity_available(db) or role is None or not _safe(db,schema,principal,FUNCTIONS):
            raise ValueError('Fresh restricted identity login required.')
        if pg.one(db,'SELECT 1 AS bound FROM tenant_bindings WHERE principal=%s',role['oid']) or not pg.one(db,'SELECT id FROM companies WHERE id=%s',company):
            raise ValueError('Unbound identity role and existing company required.')
        # Reuse the existing shared business lock. No execute grant to identity role.
        if not pg.one(db,"SELECT to_regprocedure('lock_staff_sale(text)') IS NOT NULL AS ready")['ready']:
            raise ValueError('Bind the scoped staff service before the identity writer.')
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


class IdentityWriter(PublicReader):
    functions=FUNCTIONS
    writable=True

    def throttle(self,peer_bucket,email_bucket):
        with self.transaction() as db:
            allowed=pg.one(db,'SELECT * FROM public_identity_throttle(%s,%s,%s)',self.company,peer_bucket,email_bucket)['allowed']
        # Commit even when limit is exceeded.
        if not allowed:raise core.Problem(429,'commerce_rate_limited')

    def register(self,actor,data):
        stored=core.encoded_password(data['password'])
        with self.transaction() as db:
            release=pg.one(db,'SELECT * FROM public_identity_owner_access(%s,%s)',self.company,actor)
            if release is None:raise core.Problem(403,'forbidden')
            release['config']=json.loads(release['config']) if release['config'] is not None else master_access.defaults()
            master_access.require_command(master_access.effective_release(release,actor,'owner'),'/online/products',{})
            result=pg.one(db,'SELECT * FROM public_identity_register(%s,%s,%s,%s,%s,%s,%s,%s,%s)',
                          self.company,actor,core.identifier(),data['email'],stored,data['name'],data['phone'],data['address'],data['kind'])
        if result['status']!='received':raise core.Problem(403,'commerce_signup_disabled')
        return result
