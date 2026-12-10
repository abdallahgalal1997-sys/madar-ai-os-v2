"""Preserve workflow drafts, published history and the version pinned to open orders."""

from datetime import datetime, timezone

from madar import core, postgres_migration

TABLE = postgres_migration.Table(
    'workflow_drafts', ('company','id','base_version','approval','fulfillment','actor'),
    ('company',), integers=('base_version','approval','fulfillment'),
)


def state(db, company):
    history = list(db.execute("""
        SELECT version,approval,fulfillment,created FROM flows WHERE company=%s ORDER BY version DESC
    """, (company,)))
    draft = db.execute("""
        SELECT id,base_version,approval,fulfillment FROM workflow_drafts WHERE company=%s
    """, (company,)).fetchone()
    open_orders = db.execute("""
        SELECT COUNT(*) AS total FROM sales_order_workflow_check WHERE company=%s
    """, (company,)).fetchone()['total']
    if not history:
        raise ValueError('The migrated company has no published workflow.')
    active = {field:history[0][field] for field in ('version','approval','fulfillment')}
    return {'active':active,'draft':draft,'history':history,'open_orders':open_orders}


def normalize(info):
    def created(value):
        stamp = datetime.fromisoformat(value) if isinstance(value,str) else value
        return stamp.replace(tzinfo=timezone.utc).isoformat() if stamp.tzinfo is None else stamp.astimezone(timezone.utc).isoformat()

    return {**info,'history':[{**row,'created':created(row['created'])} for row in info['history']]}


def validate_source(db):
    if db.execute("""
        SELECT 1 FROM workflow_drafts d JOIN users u ON u.id=d.actor WHERE u.master<>1 LIMIT 1
    """).fetchone():
        raise ValueError('A workflow draft was saved by a user without master authority.')


def metrics(db, company, *, postgres=False):
    if postgres:
        info = state(db,company)
        orders = list(db.execute("""
            SELECT id,version,stage,approval,fulfillment FROM sales_order_workflow_check
            WHERE company=%s ORDER BY source_sequence
        """, (company,)))
    else:
        info = core.workflow_state(db,company)
        orders = core.rows(db, """
            SELECT o.id,o.version,o.stage,f.approval,f.fulfillment
            FROM orders o JOIN flows f ON f.company=o.company AND f.version=o.version
            WHERE o.company=? AND o.status='waiting' AND (o.stage IS NULL OR o.stage<>'cancelled')
            ORDER BY o.rowid
        """, company)
    return {'workflow':{**normalize(info),'pinned_orders':orders}}
