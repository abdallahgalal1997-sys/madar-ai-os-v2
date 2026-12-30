"""One-time synthetic-only preview provisioning, never a production cutover.

The caller owns a new dedicated database. This module does not expose HTTP,
accept external snapshots, reset existing data, bind a runtime role or publish
a URL. The existing two-cluster staging preflight remains unchanged.
"""
from contextlib import closing
import os
import re

from psycopg import connect
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row

from madar import current_snapshot, postgres_migration, postgres_quotations, postgres_storage as pg
from preview.phone_seed import ACCOUNTS, MASTER, seed_snapshot, validate_credentials

DATABASE = "madar_phone_preview"
SCHEMA = "madar_pilot_phone_preview"
MARKER = "madar-phone-preview-synthetic-v1"
LOCK = 520260123001

def require_neon_address(values, *, operator):
    """Exact approved direct Neon endpoint; no owner secret in runtime address."""
    allowed = {"dbname", "host", "port", "sslmode", "sslrootcert", "channel_binding"}
    if operator:
        allowed |= {"user", "password"}
    host = os.environ.get("MADAR_PHONE_PREVIEW_APPROVED_DB_HOST", "")
    if (os.environ.get("MADAR_PHONE_PREVIEW_DB_PROVIDER") != "neon"
            or set(values) != allowed
            or values.get("dbname") != DATABASE or values.get("host") != host
            or not re.fullmatch(r"ep-[a-z0-9-]+(?:\.[a-z0-9-]+)+\.neon\.tech", host)
            or host.split(".")[0].endswith("-pooler")
            or values.get("port") != "5432" or values.get("sslmode") != "verify-full"
            or values.get("sslrootcert") != "system" or values.get("channel_binding") != "require"
            or (operator and (values.get("user") != "madar_preview_provisioner" or not values.get("password")))):
        raise ValueError("Explicit dedicated direct Neon address, verified TLS and scoped credentials required.")

def checked_dsn():
    if (os.environ.get("MADAR_ENV") != "test"
            or os.environ.get("MADAR_DATABASE_ENGINE", "sqlite") != "sqlite"
            or os.environ.get("MADAR_PHONE_PREVIEW_PROVISION") != "synthetic-new-database-only"):
        raise ValueError("Explicit synthetic preview provisioning authorization required.")
    dsn = os.environ.get("MADAR_PHONE_PREVIEW_DSN", "")
    try:
        values = conninfo_to_dict(dsn)
    except Exception:
        raise ValueError("Invalid dedicated preview database configuration.") from None
    if (set(values) - {"dbname", "host", "port", "user", "password", "sslmode", "sslrootcert", "channel_binding"}
            or values.get("dbname") != DATABASE
            or any(not values.get(key) for key in ("host", "port", "user", "password", "sslmode"))):
        raise ValueError("Dedicated named preview database and explicit connection fields required.")
    host = values["host"]
    if not re.fullmatch(r"[a-zA-Z0-9.-]+", host) or not values["port"].isdigit() or not 1 <= int(values["port"]) <= 65535:
        raise ValueError("Invalid dedicated preview database address.")
    mode = os.environ.get("MADAR_PHONE_PREVIEW_TARGET")
    if mode == "ci":
        from tools.run_staging_acceptance import preflight
        preflight()
        source = conninfo_to_dict(os.environ["MADAR_TEST_POSTGRES_DSN"])
        if (host != "127.0.0.1" or host != source.get("host")
                or values["port"] != source.get("port") or values["sslmode"] != "disable"):
            raise ValueError("CI preview must remain in the disposable local source cluster.")
    elif mode == "isolated-neon":
        require_neon_address(values, operator=True)
    elif mode == "isolated-hosted":
        if (host != os.environ.get("MADAR_PHONE_PREVIEW_APPROVED_DB_HOST")
                or host in ("localhost", "127.0.0.1") or values["sslmode"] != "verify-full"):
            raise ValueError("Hosted preview requires approved host and verified PostgreSQL TLS.")
    else:
        raise ValueError("Explicit preview target required.")
    return dsn

def require_empty_owner_database(db):
    info = db.execute("""
        SELECT current_database() AS name, session_user AS login, current_user AS effective,
               d.datdba = r.oid AS owns_database, r.rolsuper, r.rolbypassrls, r.rolreplication
        FROM pg_catalog.pg_database d JOIN pg_catalog.pg_roles r ON r.rolname = session_user
        WHERE d.datname = current_database()
    """).fetchone()
    if (info is None or info["name"] != DATABASE or info["login"] != info["effective"]
            or not info["owns_database"] or any(info[k] for k in ("rolsuper","rolbypassrls","rolreplication"))):
        raise ValueError("Dedicated non-superuser database owner required.")
    # No migration or reset of a pre-existing database, even if a preview schema already exists.
    occupied = db.execute("""
        SELECT EXISTS (
            SELECT 1 FROM pg_catalog.pg_namespace
            WHERE nspname NOT IN ('public','information_schema') AND left(nspname,3) <> 'pg_'
        ) OR EXISTS (
            SELECT 1 FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f','S')
        ) AS occupied
    """).fetchone()["occupied"]
    if occupied:
        raise ValueError("Preview database is not empty; refusing all changes.")

def provision(credentials):
    """Import a newly generated seed using the existing C14 mapping and verify all rows."""
    validate_credentials(credentials)
    dsn = checked_dsn()
    # Session lock survives the separate transactions used by the migration/import engine.
    # A failed/partial provisioning remains blocked; no automatic cleanup or reset is permitted.
    with closing(connect(dsn, connect_timeout=5, autocommit=True, row_factory=dict_row)) as guard:
        if not guard.execute("SELECT pg_try_advisory_lock(%s) AS locked", (LOCK,)).fetchone()["locked"]:
            raise ValueError("Another preview provisioning operation is active.")
        require_empty_owner_database(guard)
        with seed_snapshot(credentials) as snapshot:
            with postgres_migration.open_snapshot(snapshot, current_snapshot.TABLES,
                    supported_versions=(current_snapshot.SOURCE_VERSION,)) as original:
                plan = current_snapshot.report_open(original)
                if plan["excluded_sessions"] != 0:
                    raise ValueError("Seed includes stale authentication sessions.")
                expected_users = set(ACCOUNTS.values()) | {MASTER, "system:dispatch-overdue"}
                if {row[0] for row in original.execute("SELECT email FROM users")} != expected_users:
                    raise ValueError("Unexpected synthetic identity in seed.")
                if pg.initialize_affiliate(dsn, SCHEMA) != current_snapshot.TARGET_VERSION:
                    raise RuntimeError("Unexpected migration version.")
                def verify(target):
                    if pg.one(target, "SELECT count(*) AS n FROM sessions")["n"]:
                        raise ValueError("Target sessions must be empty.")
                    if {row["email"] for row in pg.rows(target, "SELECT email FROM users")} != expected_users:
                        raise ValueError("Target contains unexpected identities.")
                    postgres_quotations.validate(target, postgres=True, commercial_totals=True)
                    return {"mapped_fingerprints_equal": True, "sessions_empty": True}
                result = postgres_migration.import_tables(
                    original, dsn, SCHEMA, tables=current_snapshot.TABLES,
                    target_version=current_snapshot.TARGET_VERSION, verify=verify,
                    allow_mapped_location=True, row_order={"sales_documents": current_snapshot.ordered_documents})
                if result["status"] != "imported":
                    raise RuntimeError("Fresh synthetic import did not complete.")
        with closing(pg.connect(dsn, SCHEMA)) as db, pg.write(db):
            db.execute("CREATE TABLE phone_preview_marker (scope text PRIMARY KEY CHECK(scope='madar-phone-preview-synthetic-v1'))")
            db.execute("INSERT INTO phone_preview_marker(scope) VALUES (%s)", (MARKER,))
            db.execute("REVOKE ALL ON phone_preview_marker FROM PUBLIC")
        return {"status": "synthetic_database_provisioned", "schema": SCHEMA,
                "mapped_tables": plan["mapped_tables"], "schema_version": current_snapshot.TARGET_VERSION,
                "sessions_empty": True, "runtime_enabled": False, "production_approved": False}
