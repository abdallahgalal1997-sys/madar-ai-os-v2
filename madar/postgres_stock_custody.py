"""Direct stock transfers and custody reconciliation for PostgreSQL 015."""
from collections import defaultdict

from madar import postgres_migration


T = postgres_migration.Table
TABLES = (
    T('stock_custody', ('company','product','rep','stock','reserved'), ('company','product','rep'),
      integers=('stock','reserved')),
    T('stock_transfer_settings', ('company','approval'), ('company',), integers=('approval',)),
    T('stock_transfers', ('company','id','product','rep','direction','qty','status','actor','reviewer','created',
                          'reviewed_at','expected_on','schedule_revision','source_sequence'), ('company','id'),
      integers=('qty','schedule_revision','source_sequence'), timestamps=('created','reviewed_at'),
      nullable=('reviewer','reviewed_at','expected_on'), dates=('expected_on',), source_rowid=True),
)


def transfer_documents(db, *, includes_dispatch=False):
    documents = defaultdict(dict)
    if db.execute(f"""
        SELECT 1 FROM audit a JOIN stock_transfers t ON t.company=a.company AND t.id=a.subject
        WHERE (a.action='stock_dispatch.sent' AND NOT {includes_dispatch})
           OR (a.action='stock_transfer.posted' AND t.status<>'posted')
           OR (a.action='stock_transfer.rejected' AND t.status<>'rejected')
        LIMIT 1
    """).fetchone():
        raise ValueError('Stock transfer audit does not match a direct-transfer status.')
    for row in db.execute("""
        SELECT t.company,t.id,t.product,t.rep,t.direction,t.qty,t.status,t.actor,t.reviewer,t.expected_on,
               t.schedule_revision,m.role AS rep_role,a.role AS actor_role,r.role AS reviewer_role,
               t.reviewed_at IS NOT NULL AS reviewed,t.reviewed_at>=t.created AS review_ordered
        FROM stock_transfers t LEFT JOIN members m ON m.company=t.company AND m.user_id=t.rep
        LEFT JOIN members a ON a.company=t.company AND a.user_id=t.actor
        LEFT JOIN members r ON r.company=t.company AND r.user_id=t.reviewer
    """):
        company,identifier = row['company'],row['id']
        document = dict(row)
        allowed_actor = (document.pop('actor_role') in ('owner','accountant')
                         or (row['actor_role']=='rep' and row['actor']==row['rep'] and row['direction']=='return'))
        if not allowed_actor or document.pop('rep_role')!='rep' or not 1 <= row['qty'] <= 1_000_000_000:
            raise ValueError('A stock transfer has an invalid company representative, actor or quantity.')
        reviewed = document.pop('reviewed')
        reviewer_role = document.pop('reviewer_role')
        review_ordered = document.pop('review_ordered')
        if (row['status']=='pending' and (reviewed or row['reviewer'] is not None)
                or row['status']!='pending' and (not reviewed or not review_ordered or reviewer_role not in ('owner','accountant'))):
            raise ValueError('A stock transfer review does not match its status or company reviewer.')
        if row['direction']=='return' and (row['expected_on'] is not None or row['schedule_revision']):
            raise ValueError('A return cannot have a dispatch schedule.')
        if row['expected_on'] is not None:
            document['expected_on'] = str(row['expected_on'])
        document.pop('company')
        document.pop('id')
        documents[company][identifier] = document
    return documents


def metrics(db, company, transfers, *, postgres=False):
    marker = '%s' if postgres else '?'
    main = 'sales_main_stock_check' if postgres else 'main_stock'
    product = 'id' if postgres else 'product'
    custody = 'sales_stock_custody_check' if postgres else 'stock_custody'
    main_positions = {row[product]:{'stock':int(row['stock']),'reserved':int(row['reserved'])}
                      for row in db.execute(f'SELECT {product},stock,reserved FROM {main} WHERE company={marker}',(company,))}
    rep_positions = [dict(row) for row in db.execute(f"""
        SELECT product,rep,stock,reserved FROM {custody} WHERE company={marker} ORDER BY product,rep
    """,(company,))]
    for row in rep_positions:
        row['stock'] = int(row['stock'])
        row['reserved'] = int(row['reserved'])
    approval = db.execute(f'SELECT approval FROM stock_transfer_settings WHERE company={marker}',(company,)).fetchone()
    return {'main_stock':main_positions,'stock_custody':rep_positions,
            'stock_transfer_approval':bool(approval['approval']) if approval else True,
            'stock_transfers':transfers.get(company,{})}
