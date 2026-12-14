"""Company-bound BLANCA authentication without direct user/session table grants."""
import secrets
from contextlib import closing
from psycopg import sql
from madar import core,postgres_storage as pg,postgres_tenant
from madar.postgres_public_commerce import PublicReader,BINDING,_safe
from madar.postgres_online_commerce import _scope

# Restrict credentials to the company's reviewed public identities or owners.
# A disabled identity can verify its old password but cannot create a session.
SCOPE="""u.master=0 AND (EXISTS(SELECT 1 FROM commerce_identities i WHERE i.company=p_company AND i.user_id=u.id)
 OR EXISTS(SELECT 1 FROM members m WHERE m.company=p_company AND m.user_id=u.id AND m.role='owner'))"""
ELIGIBLE="""((EXISTS(SELECT 1 FROM commerce_identities i WHERE i.company=p_company AND i.user_id=u.id AND i.status<>'disabled')
 AND NOT EXISTS(SELECT 1 FROM members m WHERE m.user_id=u.id))
 OR (NOT EXISTS(SELECT 1 FROM commerce_identities i WHERE i.company=p_company AND i.user_id=u.id)
 AND EXISTS(SELECT 1 FROM members m WHERE m.company=p_company AND m.user_id=u.id AND m.role='owner')))"""
FUNCTIONS={
 'public_auth_lookup':('p_company text,p_email text','text,text','''
 BEGIN
   IF NOT ({binding}) THEN RAISE EXCEPTION 'authentication scope mismatch' USING ERRCODE='42501'; END IF;
   RETURN QUERY SELECT u.id,u.password FROM users u WHERE u.email=p_email AND ({scope});
 END;
 ''','id text,password text'),
 'public_auth_create':('p_company text,p_actor text,p_password text,p_hash text','text,text,text,text','''
 BEGIN
   IF NOT ({binding}) THEN RAISE EXCEPTION 'authentication scope mismatch' USING ERRCODE='42501'; END IF;
   PERFORM pg_advisory_xact_lock(hashtextextended({schema}||':user-sessions:'||p_actor,0));
   IF NOT EXISTS(SELECT 1 FROM users u WHERE u.id=p_actor AND u.password=p_password AND ({scope}) AND ({eligible}))
     OR p_hash IS NULL OR p_hash !~ '^[0-9a-f]{{64}}$' THEN RETURN QUERY SELECT false; RETURN; END IF;
   DELETE FROM sessions WHERE user_id=p_actor AND expires<=extract(epoch FROM clock_timestamp());
   INSERT INTO sessions(token_hash,user_id,expires) VALUES(p_hash,p_actor,floor(extract(epoch FROM clock_timestamp()))::bigint+28800);
   RETURN QUERY SELECT true;
 END;
 ''','applied boolean'),
 'public_auth_identity':('p_company text,p_hash text','text,text','''
 BEGIN
   IF NOT ({binding}) THEN RAISE EXCEPTION 'authentication scope mismatch' USING ERRCODE='42501'; END IF;
   RETURN QUERY SELECT u.id,i.status,i.kind,(i.customer IS NOT NULL AND i.status='active')
   FROM sessions s JOIN users u ON u.id=s.user_id LEFT JOIN commerce_identities i ON i.company=p_company AND i.user_id=u.id
   WHERE s.token_hash=p_hash AND s.expires>extract(epoch FROM clock_timestamp()) AND ({scope}) AND ({eligible});
 END;
 ''','actor text,identity_status text,identity_kind text,customer_linked boolean'),
 'public_auth_logout':('p_company text,p_hash text','text,text','''
 BEGIN
   IF NOT ({binding}) THEN RAISE EXCEPTION 'authentication scope mismatch' USING ERRCODE='42501'; END IF;
   PERFORM pg_advisory_xact_lock(hashtextextended({schema}||':'||p_hash,0));
   DELETE FROM sessions s USING users u WHERE s.user_id=u.id AND s.token_hash=p_hash AND ({scope});
   RETURN QUERY SELECT true;
 END;
 ''','applied boolean'),
}


def bind(dsn,schema,principal,company):
    _scope(dsn,schema)
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        pg.lock_schema_migrations(db,schema)
        role=postgres_tenant.eligible_role(db,schema,principal)
        if not pg.public_intents_available(db) or role is None or not _safe(db,schema,principal,FUNCTIONS):
            raise ValueError('Fresh scoped authentication role and migration 041 required.')
        if pg.one(db,'SELECT 1 AS bound FROM tenant_bindings WHERE principal=%s',role['oid']) or not pg.one(db,'SELECT id FROM companies WHERE id=%s',company):
            raise ValueError('Unbound authentication role and existing company required.')
        db.execute('INSERT INTO tenant_bindings(principal,company) VALUES (%s,%s)',(role['oid'],company))
        login=sql.Identifier(principal);ns=sql.Identifier(schema)
        db.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(ns,login))
        db.execute(sql.SQL('GRANT SELECT(principal,company) ON {} TO {}').format(sql.Identifier(schema,'tenant_bindings'),login))
        for name,(args,sig,body,returns) in FUNCTIONS.items():
            qualified=sql.Identifier(schema,name)
            # Schema is validated to C14 isolated lowercase alphanumeric/underscore.
            body=body.format(binding=BINDING,scope=SCOPE,eligible=ELIGIBLE,schema="'"+schema+"'")
            db.execute(sql.SQL('CREATE OR REPLACE FUNCTION {}({}) RETURNS TABLE ({}) LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path=pg_catalog,{},pg_temp AS {}').format(
                qualified,sql.SQL(args),sql.SQL(returns),ns,sql.Literal('#variable_conflict use_column\n'+body)))
            db.execute(sql.SQL('REVOKE ALL ON FUNCTION {}({}) FROM PUBLIC').format(qualified,sql.SQL(sig)))
            db.execute(sql.SQL('GRANT EXECUTE ON FUNCTION {}({}) TO {}').format(qualified,sql.SQL(sig),login))


class Authentication(PublicReader):
    functions=FUNCTIONS
    writable=True

    def login(self,data):
        with self.transaction() as db:
            user=pg.one(db,'SELECT * FROM public_auth_lookup(%s,%s)',self.company,core.email_address(data))
            core.verify_login(data,user)
            token=secrets.token_urlsafe(32)
            if not pg.one(db,'SELECT * FROM public_auth_create(%s,%s,%s,%s)',self.company,user['id'],user['password'],core.digest(token))['applied']:
                raise core.Problem(403,'blanca_identity_unavailable')
            return token

    def account(self,token):
        with self.transaction() as db:
            pg.lock_session(db,core.digest(token),shared=True)
            row=pg.one(db,'SELECT * FROM public_auth_identity(%s,%s)',self.company,core.digest(token))
            if row is None:raise core.Problem(401,'login_required')
            return row

    def logout(self,token):
        with self.transaction() as db:
            pg.one(db,'SELECT * FROM public_auth_logout(%s,%s)',self.company,core.digest(token))
