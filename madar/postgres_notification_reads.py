"""Preserve per-user inbox state without changing notification audiences or delivery."""

from madar import postgres_migration

TABLE = postgres_migration.Table(
    'notification_reads', ('company','user_id','event_id','read_at'),
    ('company','user_id','event_id'), integers=('event_id',),
)


def markers(db, company, user_id, *, postgres=False):
    marker = '%s' if postgres else '?'
    return [dict(row) for row in db.execute(
        f"""SELECT event_id,read_at FROM notification_reads
            WHERE company={marker} AND user_id={marker} ORDER BY event_id""",
        (company,user_id),
    )]
