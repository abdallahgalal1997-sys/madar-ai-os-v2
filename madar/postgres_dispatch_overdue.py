"""Isolated staging worker; preserve legacy one-alert-per-schedule contract."""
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
