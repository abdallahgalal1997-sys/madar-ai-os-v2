"""Dedicated PostgreSQL roles for a provisioned synthetic phone preview.

This is an operator-only one-time binding phase. It returns generated role
credentials to the caller in memory; never prints them or starts HTTP.
"""
from contextlib import closing
import secrets
import os

from psycopg import sql
from madar import postgres_storage as pg, postgres_auth, postgres_account_reader
from madar import postgres_receipt_writer, postgres_sales_writer
from preview.phone_postgres import DATABASE, SCHEMA, MARKER, LOCK, checked_dsn
from preview.phone_seed import ACCOUNTS, MASTER

def bind_roles():
    dsn = checked_dsn()
    with closing(pg.connect(dsn, SCHEMA)) as db, pg.write(db):
        if not pg.one(db, "SELECT pg_try_advisory_xact_lock(%s) AS locked", LOCK)["locked"]:
            raise ValueError("Preview provisioning or binding is active.")
        owner = pg.one(db, """
            SELECT current_database() AS name, current_user = session_user AS same_login,
                   d.datdba=r.oid AS owns, r.rolsuper, r.rolbypassrls, r.rolreplication, r.rolcreaterole
            FROM pg_catalog.pg_database d JOIN pg_catalog.pg_roles r ON r.rolname=session_user
            WHERE d.datname=current_database()
        """)
        if (owner is None or owner["name"] != DATABASE or not owner["same_login"] or not owner["owns"]
                or not owner["rolcreaterole"] or any(owner[k] for k in ("rolsuper","rolbypassrls","rolreplication"))):
            raise ValueError("Dedicated preview database owner with role creation permission required.")
        if pg.one(db, "SELECT to_regclass('phone_preview_marker') IS NOT NULL AS ok")["ok"] is not True:
            raise ValueError("Verified synthetic marker required.")
        if pg.rows(db, "SELECT scope FROM phone_preview_marker") != [{"scope":MARKER}]:
            raise ValueError("Unexpected synthetic marker.")
        if pg.one(db, "SELECT to_regclass('phone_preview_role_marker') IS NOT NULL AS ok")["ok"]:
            raise ValueError("Preview roles already bound; refusing reconfiguration.")
        users = {r["email"] for r in pg.rows(db,"SELECT email FROM users")}
        if users != set(ACCOUNTS.values()) | {MASTER, "system:dispatch-overdue"}:
            raise ValueError("Unexpected synthetic identities.")
        labels = {r["id"]:r["name"] for r in pg.rows(db,"SELECT id,name FROM companies ORDER BY id")}
        companies = list(labels)
        if len(companies) != 2 or pg.one(db,"SELECT count(*) AS n FROM tenant_bindings")["n"]:
            raise ValueError("Fresh synthetic company scope required.")
        if pg.one(db,"SELECT count(*) AS n FROM sessions")["n"]:
            raise ValueError("Preview sessions must be empty during binding.")
        def create():
            name = "madar_phone_" + secrets.token_hex(12)
            password = secrets.token_urlsafe(32)
            db.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS").format(
                sql.Identifier(name), sql.Literal(password)))
            return {"user":name,"password":password}
        auth = create()
        postgres_auth._bind_in_transaction(db, SCHEMA, auth["user"])
        accounts, workspace, receipts, sales = {}, {}, {}, {}
        for company in companies:
            for bindings, binder, options in (
                (accounts, postgres_account_reader._bind_in_transaction, {}),
                (workspace, postgres_account_reader._bind_in_transaction, {"workspace":True}),
                (receipts, postgres_receipt_writer._bind_in_transaction, {}),
                (sales, postgres_receipt_writer._bind_in_transaction, {"extend":postgres_sales_writer._extend}),
            ):
                info = create()
                binder(db, SCHEMA, info["user"], company, **options)
                bindings[company] = info
        db.execute("CREATE TABLE phone_preview_role_marker (scope text PRIMARY KEY CHECK(scope='synthetic-phone-role-bindings-v1'))")
        db.execute("INSERT INTO phone_preview_role_marker VALUES ('synthetic-phone-role-bindings-v1')")
        db.execute("REVOKE ALL ON phone_preview_role_marker FROM PUBLIC")
        return {"auth":auth,"accounts":accounts,"workspace":workspace,"receipts":receipts,"sales":sales,"company_labels":labels}


def bind_return_readers():
    """Fresh return-read bindings for the existing synthetic database."""
    return _bind_reader_extension('returns')


def bind_finance_readers():
    """Fresh receivable-read bindings after the verified return roles."""
    return _bind_reader_extension('finance')


def bind_operational_readers():
    return _bind_reader_extension('operational')


def _bind_reader_extension(kind):
    if kind not in ('returns','finance','operational'):
        raise ValueError("Unknown preview reader extension.")
    finance=kind=='finance'
    operational=kind=='operational'
    slug='return' if kind=='returns' else kind
    env="MADAR_PHONE_PREVIEW_"+slug.upper()+"_READ_BIND"
    required="synthetic-"+slug+"-read-only"
    if os.environ.get(env)!=required:
        raise ValueError("Explicit preview reader binding authorization required.")
    marker="phone_preview_"+slug+"_read_marker"
    marker_value="synthetic-phone-"+slug+"-read-v1"
    dsn = checked_dsn()
    with closing(pg.connect(dsn, SCHEMA)) as db, pg.write(db):
        if not pg.one(db, "SELECT pg_try_advisory_xact_lock(%s) AS locked", LOCK)["locked"]:
            raise ValueError("Preview provisioning or binding is active.")
        owner = pg.one(db, """
            SELECT current_database() AS name, current_user=session_user AS same_login,
                   d.datdba=r.oid AS owns,r.rolsuper,r.rolbypassrls,r.rolreplication,r.rolcreaterole
            FROM pg_catalog.pg_database d JOIN pg_catalog.pg_roles r ON r.rolname=session_user
            WHERE d.datname=current_database()
        """)
        if (owner is None or owner["name"]!=DATABASE or not owner["same_login"] or not owner["owns"]
                or not owner["rolcreaterole"] or any(owner[k] for k in ("rolsuper","rolbypassrls","rolreplication"))):
            raise ValueError("Dedicated preview operator required.")
        if pg.rows(db,"SELECT scope FROM phone_preview_marker") != [{"scope":MARKER}]:
            raise ValueError("Verified synthetic marker required.")
        if pg.rows(db,"SELECT scope FROM phone_preview_role_marker") != [{"scope":"synthetic-phone-role-bindings-v1"}]:
            raise ValueError("Existing synthetic role binding required.")
        if pg.one(db,"SELECT to_regclass(%s) IS NOT NULL AS ok",marker)["ok"]:
            raise ValueError("Preview reader roles already bound.")
        if operational and pg.rows(db,"SELECT scope FROM phone_preview_finance_read_marker") != [{"scope":"synthetic-phone-finance-read-v1"}]:
            raise ValueError("Existing finance reader binding required.")
        if finance and pg.rows(db,"SELECT scope FROM phone_preview_return_read_marker") != [{"scope":"synthetic-phone-return-read-v1"}]:
            raise ValueError("Existing return reader binding required.")
        if {r["email"] for r in pg.rows(db,"SELECT email FROM users")} != set(ACCOUNTS.values()) | {MASTER,"system:dispatch-overdue"}:
            raise ValueError("Unexpected synthetic identities.")
        labels = {r["id"]:r["name"] for r in pg.rows(db,"SELECT id,name FROM companies")}
        if len(labels)!=2 or set(labels.values())!={"شركة مدار التجريبية","شركة اختبار العزل"}:
            raise ValueError("Exact synthetic company scope required.")
        if pg.one(db,"SELECT count(*) AS n FROM tenant_bindings")["n"]!=(12 if operational else 10 if finance else 8):
            raise ValueError("Unexpected existing tenant bindings.")
        bindings={}
        for company in labels:
            name=("madar_phone_"+slug+"_")+secrets.token_hex(12)
            password=secrets.token_urlsafe(32)
            db.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS").format(
                sql.Identifier(name),sql.Literal(password)))
            postgres_account_reader._bind_in_transaction(db,SCHEMA,name,company,workspace=True,returns_read=kind=="returns",finance_read=finance,operational_read=operational)
            bindings[company]={"user":name,"password":password}
        ident=sql.Identifier(SCHEMA,marker)
        db.execute(sql.SQL("CREATE TABLE {} (scope text PRIMARY KEY CHECK(scope={}))").format(ident,sql.Literal(marker_value)))
        db.execute(sql.SQL("INSERT INTO {} VALUES (%s)").format(ident),(marker_value,))
        db.execute(sql.SQL("REVOKE ALL ON {} FROM PUBLIC").format(ident))
        return bindings
