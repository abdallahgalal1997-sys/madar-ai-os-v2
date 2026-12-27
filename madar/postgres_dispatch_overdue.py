"""Isolated overdue worker with historical fixture collector and restricted runtime."""
import json
import logging
from contextlib import closing
from datetime import datetime

from madar import dispatch_overdue, reports

DUE = """SELECT t.company,t.id,t.schedule_revision
  FROM stock_transfers t
  JOIN sales_dispatch_progress d ON d.company=t.company AND d.id=t.id
 WHERE t.expected_on < %s::date AND d.remaining>0
   AND NOT EXISTS (SELECT 1 FROM stock_dispatch_overdue_alerts a
      WHERE a.company=t.company AND a.transfer=t.id AND a.schedule_revision=t.schedule_revision)
 ORDER BY t.expected_on,t.company,t.id LIMIT %s"""


def collect(dsn, schema):
    from madar import postgres_storage as pg, postgres_transactions as tx
    tx._test_scope(dsn, schema)
    with closing(pg.connect(dsn, schema)) as db, pg.write(db):
        # Same lock order as the scoped staff writer, including schedule changes,
        # receipts and incident settlements. Recheck due rows after locking.
        tx._lock_runtime(db, schema)
        today = datetime.now(reports.CAIRO).date().isoformat()
        due = pg.rows(db, DUE, today, dispatch_overdue.BATCH_SIZE)
        for row in due:
            event = pg.record_audit(db, row['company'], dispatch_overdue.SYSTEM_ACTOR,
                                    'stock_dispatch.overdue', row['id'])
            db.execute('INSERT INTO stock_dispatch_overdue_alerts(company,transfer,schedule_revision,event_id) VALUES (%s,%s,%s,%s)',
                       (row['company'], row['id'], row['schedule_revision'], event))
            pg.record_event(db, event, 'stock_dispatch.overdue', json.dumps({
                'company': row['company'], 'transfer': row['id'], 'schedule_revision': row['schedule_revision']}))
        return len(due)


def run(dsn, schema, stop):
    from madar import postgres_storage as pg
    while not stop.is_set():
        try:
            count = collect(dsn, schema)
        except (pg.DatabaseError, RuntimeError):
            logging.exception('Isolated PostgreSQL overdue worker failed')
            count = 0
        stop.wait(0.1 if count == dispatch_overdue.BATCH_SIZE else dispatch_overdue.CHECK_INTERVAL)

# Dedicated company worker: no direct business table or sequence grants.
# The fixed routine performs the same due-row, audit and outbox transaction.
from psycopg import sql
from madar import core, postgres_storage as pg, postgres_tenant
from madar.postgres_account_reader import load_company_dsns
from madar.postgres_online_commerce import _scope
from madar.postgres_public_commerce import BINDING, PublicReader, _safe

FUNCTIONS = {
    'stock_dispatch_collect_overdue': ('p_company text','text', """
        DECLARE due_row record; audit_id bigint; processed bigint := 0;
        BEGIN
          IF NOT ({binding}) THEN
            RAISE EXCEPTION 'overdue worker scope mismatch' USING ERRCODE='42501';
          END IF;
          PERFORM lock_staff_sale(p_company);
          FOR due_row IN
            SELECT t.id,t.schedule_revision
            FROM stock_transfers t
            JOIN sales_dispatch_progress d ON d.company=t.company AND d.id=t.id
            WHERE t.company=p_company
              AND t.expected_on < timezone('Africa/Cairo',statement_timestamp())::date
              AND d.remaining>0
              AND NOT EXISTS (SELECT 1 FROM stock_dispatch_overdue_alerts a
                  WHERE a.company=t.company AND a.transfer=t.id AND a.schedule_revision=t.schedule_revision)
            ORDER BY t.expected_on,t.id LIMIT 100
          LOOP
            INSERT INTO audit(company,actor,action,subject)
              VALUES (p_company,'system:dispatch-overdue','stock_dispatch.overdue',due_row.id)
              RETURNING id INTO audit_id;
            INSERT INTO stock_dispatch_overdue_alerts(company,transfer,schedule_revision,event_id)
              VALUES (p_company,due_row.id,due_row.schedule_revision,audit_id);
            INSERT INTO outbox(id,event,payload) VALUES (audit_id,'stock_dispatch.overdue',
              json_build_object('company',p_company,'transfer',due_row.id,
                                'schedule_revision',due_row.schedule_revision)::text);
            processed := processed + 1;
          END LOOP;
          RETURN QUERY SELECT processed;
        END;
    """,'processed bigint'),
}


def bind(dsn, schema, principal, company):
    """Provision one fresh isolated worker credential; no general data access."""
    _scope(dsn,schema)
    if not schema.startswith('madar_pilot_c14_'):
        raise ValueError('Overdue worker requires C14 staging.')
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        pg.lock_schema_migrations(db,schema)
        role=postgres_tenant.eligible_role(db,schema,principal)
        if role is None or not _safe(db,schema,principal,FUNCTIONS):
            raise ValueError('Fresh restricted overdue worker login required.')
        if pg.one(db,'SELECT 1 AS bound FROM tenant_bindings WHERE principal=%s',role['oid']) or not pg.one(
                db,'SELECT id FROM companies WHERE id=%s',company):
            raise ValueError('Unbound worker role and existing company required.')
        if not pg.one(db,"SELECT to_regprocedure('lock_staff_sale(text)') IS NOT NULL AS ready")['ready']:
            raise ValueError('Bind scoped staff service before overdue worker.')
        db.execute('INSERT INTO tenant_bindings(principal,company) VALUES (%s,%s)',(role['oid'],company))
        login=sql.Identifier(principal)
        db.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(sql.Identifier(schema),login))
        db.execute(sql.SQL('GRANT SELECT(principal,company) ON {} TO {}').format(sql.Identifier(schema,'tenant_bindings'),login))
        for name,(args,signature,body,returns) in FUNCTIONS.items():
            qualified=sql.Identifier(schema,name)
            db.execute(sql.SQL('CREATE OR REPLACE FUNCTION {}({}) RETURNS TABLE ({}) LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path=pg_catalog,{},pg_temp AS {}').format(
                qualified,sql.SQL(args),sql.SQL(returns),sql.Identifier(schema),
                sql.Literal('#variable_conflict use_column\n'+body.format(binding=BINDING))))
            db.execute(sql.SQL('REVOKE ALL ON FUNCTION {}({}) FROM PUBLIC').format(qualified,sql.SQL(signature)))
            db.execute(sql.SQL('GRANT EXECUTE ON FUNCTION {}({}) TO {}').format(qualified,sql.SQL(signature),login))


class CompanyOverdueWorker(PublicReader):
    functions=FUNCTIONS
    writable=True

    def collect(self):
        with self.transaction() as db:
            return pg.one(db,'SELECT * FROM stock_dispatch_collect_overdue(%s)',self.company)['processed']


class ScopedOverdueWorker:
    """Explicit immutable company bindings; the runtime never polls with admin DSN."""

    def __init__(self, dsn, schema, filename):
        _scope(dsn,schema)
        try:
            companies=load_company_dsns(dsn,filename)
            self.workers=tuple(CompanyOverdueWorker(dsn,schema,company,filename)
                               for company in sorted(companies))
        except (OSError,ValueError,PermissionError,pg.DatabaseError,core.Problem):
            raise ValueError('Invalid or unavailable scoped overdue worker configuration.') from None

    def run(self, stop):
        while not stop.is_set():
            count=0
            for worker in self.workers:
                if stop.is_set():
                    break
                try:
                    count += worker.collect()
                except (core.Problem, pg.DatabaseError, RuntimeError):
                    logging.getLogger(__name__).warning('Scoped overdue worker pass failed')
            stop.wait(0.1 if count>=dispatch_overdue.BATCH_SIZE else dispatch_overdue.CHECK_INTERVAL)
