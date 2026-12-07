import logging
from contextlib import closing
from datetime import datetime

from madar import core, reports, storage

CHECK_INTERVAL = 30
BATCH_SIZE = 100
SYSTEM_ACTOR = 'system:dispatch-overdue'

DUE = """
SELECT t.company,t.id,t.schedule_revision
  FROM stock_transfers t
  JOIN stock_dispatch_progress d ON d.company=t.company AND d.id=t.id
 WHERE t.expected_on < ? AND d.remaining>0
   AND NOT EXISTS (
       SELECT 1 FROM stock_dispatch_overdue_alerts a
        WHERE a.company=t.company AND a.transfer=t.id AND a.schedule_revision=t.schedule_revision
   )
 ORDER BY t.expected_on,t.company,t.id LIMIT ?
"""


def collect(db, *, now=None):
    today = (now.astimezone(reports.CAIRO) if now is not None else datetime.now(reports.CAIRO)).date().isoformat()
    if not core.one(db, DUE, today, 1):
        return 0
    with core.write(db):
        due = core.rows(db, DUE, today, BATCH_SIZE)
        for row in due:
            event = storage.insert_id(db, """INSERT INTO audit(company,actor,action,subject)
                                             VALUES(?,?,'stock_dispatch.overdue',?)""",
                                      row['company'], SYSTEM_ACTOR, row['id'])
            db.execute('INSERT INTO stock_dispatch_overdue_alerts VALUES (?,?,?,?)',
                       (row['company'], row['id'], row['schedule_revision'], event))
    return len(due)


def run(database, stop):
    while not stop.is_set():
        try:
            with closing(core.connect(database)) as db:
                count = collect(db)
        except storage.DatabaseError:
            logging.exception('Could not check overdue stock dispatches')
            count = 0
        # Catch up in short batches so other writers can use the database.
        stop.wait(0.1 if count == BATCH_SIZE else CHECK_INTERVAL)
