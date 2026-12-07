"""Evidence and reconciliation of inventory counts and custody positions for PostgreSQL."""
from collections import defaultdict

from madar import postgres_migration, postgres_stock_dispatch


T = postgres_migration.Table
TABLES = (
    T('inventory_counts', ('company','id','product','actor','expected','counted','movement_revision',
                           'note','created','stock_rep','source_sequence'), ('company','id'),
      integers=('expected','counted','movement_revision','source_sequence'), timestamps=('created',),
      nullable=('stock_rep',), source_rowid=True),
    T('inventory_count_reviews', ('company','count_id','reviewer','decision','reason','created','source_sequence'),
      ('company','count_id'), integers=('source_sequence',), timestamps=('created',), source_rowid=True),
)

# The audited event sequence also disambiguates operations posted in the same second.
EVENTS = """
WITH items AS (
    SELECT DISTINCT company,product FROM inventory_counts {transfer_items}
), orders_in_scope AS (
    SELECT o.company,o.id,o.product,o.qty,o.stage,o.stock_rep
    FROM orders o JOIN items i ON i.company=o.company AND i.product=o.product
), receipts_in_scope AS (
    SELECT r.company,r.id,r.product,r.qty FROM supplier_receipts r
    JOIN items i ON i.company=r.company AND i.product=r.product
), events AS (
    SELECT o.company,o.product,o.id AS ref,'invoice.posted' AS action,m.qty AS stock,
           CASE WHEN o.stage='delivered' THEN -o.qty ELSE 0 END AS reserved,1 AS movement,o.stock_rep AS stock_rep
    FROM moves m JOIN orders_in_scope o ON o.company=m.company AND o.id=m.order_id
    UNION ALL
    SELECT o.company,o.product,o.id,'order.preparing',0,o.qty,0,o.stock_rep FROM orders_in_scope o
    WHERE o.stage IN ('preparing','ready','shipped','delivered') OR EXISTS (
        SELECT 1 FROM audit a WHERE a.company=o.company AND a.subject=o.id AND a.action='order.preparing'
    )
    UNION ALL
    SELECT o.company,o.product,o.id,'order.cancelled',0,
           CASE WHEN EXISTS (SELECT 1 FROM audit a WHERE a.company=o.company
                 AND a.subject=o.id AND a.action='order.preparing') THEN -o.qty ELSE 0 END,0,o.stock_rep
    FROM orders_in_scope o WHERE o.stage='cancelled'
    UNION ALL
    SELECT o.company,o.product,r.id,'sale_return.received',r.sellable_qty,0,1,r.stock_rep
    FROM sales_returns r JOIN orders_in_scope o ON o.company=r.company AND o.id=r.order_id
    WHERE r.status='received'
    UNION ALL
    SELECT company,product,id,'supplier_receipt.posted',qty,0,1,NULL FROM receipts_in_scope
    UNION ALL
    SELECT r.company,r.product,t.id,'supplier_return.posted',-t.qty,0,1,NULL
    FROM supplier_returns t JOIN receipts_in_scope r ON r.company=t.company AND r.id=t.receipt
    UNION ALL
    SELECT r.company,r.product,t.id,'unbilled_supplier_return.posted',-t.qty,0,1,NULL
    FROM unbilled_supplier_returns t JOIN receipts_in_scope r ON r.company=t.company AND r.id=t.receipt
    UNION ALL
    SELECT company,product,id,'inventory_count.recorded',0,0,0,stock_rep FROM inventory_counts
    UNION ALL
    SELECT c.company,c.product,c.id,CASE WHEN r.decision='adjust' THEN 'inventory_count.adjusted'
                                       ELSE 'inventory_count.closed' END,
           CASE WHEN r.decision='adjust' THEN c.counted-c.expected ELSE 0 END,0,
           CASE WHEN r.decision='adjust' THEN 1 ELSE 0 END,c.stock_rep
    FROM inventory_counts c JOIN inventory_count_reviews r ON r.company=c.company AND r.count_id=c.id
    {transfer_events}
)
SELECT e.company,e.product,e.ref,e.action,e.stock,e.reserved,e.movement,e.stock_rep,
       MIN(a.id) AS sequence,MIN(a.actor) AS audit_actor,COUNT(a.id) AS evidence
FROM events e LEFT JOIN audit a ON a.company=e.company AND a.subject=e.ref AND a.action=e.action
GROUP BY e.company,e.product,e.ref,e.action,e.stock,e.reserved,e.movement,e.stock_rep
ORDER BY MIN(a.id)
"""


TRANSFER_ITEMS = "UNION SELECT company,product FROM stock_transfers"
TRANSFER_EVENTS = """
    UNION ALL
    SELECT company,product,id,'stock_transfer.requested',0,0,0,NULL FROM stock_transfers
    UNION ALL
    SELECT company,product,id,'stock_transfer.rejected',0,0,0,NULL FROM stock_transfers WHERE status='rejected'
    UNION ALL
    SELECT company,product,id,'stock_transfer.posted',
           CASE WHEN direction='issue' THEN -qty ELSE qty END,0,1,NULL FROM stock_transfers WHERE status='posted'
"""


def _transfer_event(event, document, position, custody, custody_rows):
    action = event['action']
    key = event['company'],event['product'],document['rep']
    rep_position = custody[key]
    before = rep_position[0]
    if action == 'stock_transfer.requested':
        if event['audit_actor'] != document['actor']:
            raise ValueError('Stock transfer request actor does not match its audit event.')
        document['requested_at_sequence'] = event['sequence']
    elif ('requested_at_sequence' not in document or event['audit_actor'] != document['reviewer']):
        raise ValueError('Stock transfer review precedes its request or has a different reviewer.')
    else:
        document['reviewed_at_sequence'] = event['sequence']
    if action != 'stock_transfer.rejected':
        available = position[0]-position[1] if document['direction']=='issue' else before-rep_position[1]
        if document['qty'] > available:
            raise ValueError('Stock transfer exceeds historical available stock.')
    if action == 'stock_transfer.posted':
        after = before if document.get('dispatched') else before-event['stock']
        if not document.get('dispatched'):
            custody_rows.add(key)
            rep_position[0] = after
            rep_position[2] += 1
        document.update(main_before=position[0],main_after=position[0]+event['stock'],main_reserved=position[1],
                        custody_before=before,custody_after=after)


def historical_metrics(db, *, postgres=False, transfers=None, transit=None, receives=None, custody_sales=False):
    sequence = 'source_sequence' if postgres else 'rowid'
    counts = {}
    for row in db.execute(f"""
        SELECT c.company,c.id,c.product,c.actor,c.expected,c.counted,c.movement_revision,
               c.stock_rep,c.{sequence} AS source_sequence,c.counted-c.expected AS difference,
               r.reviewer,r.decision,m.role,u.role AS review_role,v.role AS location_role
        FROM inventory_counts c LEFT JOIN inventory_count_reviews r ON r.company=c.company AND r.count_id=c.id
        LEFT JOIN members m ON c.company=m.company AND c.actor=m.user_id
        LEFT JOIN members u ON r.company=u.company AND r.reviewer=u.user_id
        LEFT JOIN members v ON c.company=v.company AND c.stock_rep=v.user_id
    """):
        count = dict(row)
        rep = count['stock_rep']
        if rep is not None and not custody_sales:
            raise ValueError('Inventory count migration only supports the main warehouse.')
        role = count.pop('role')
        location_role = count.pop('location_role')
        if ((rep is not None and location_role!='rep')
                or not (role in ('owner','accountant') or (rep is not None and role=='rep' and count['actor']==rep))
                or (count['decision'] is not None and (count['review_role']!='owner' or not count['difference']))):
            raise ValueError('An inventory count has an invalid actor, reviewer or location.')
        if not (0 <= count['counted'] <= 1_000_000_000 and count['expected'] >= 0 and count['movement_revision'] >= 0):
            raise ValueError('An inventory count has an invalid quantity or movement revision.')
        count.pop('review_role')
        company,identifier = count.pop('company'),count.pop('id')
        counts[company,identifier] = count

    transfer_items = TRANSFER_ITEMS if transfers is not None else ''
    if custody_sales:
        transfer_items += """
            UNION SELECT company,product FROM orders WHERE stock_rep IS NOT NULL
            UNION SELECT o.company,o.product FROM sales_returns r JOIN orders o
                ON o.company=r.company AND o.id=r.order_id WHERE r.stock_rep IS NOT NULL
        """
    transfer_events = TRANSFER_EVENTS if transfers is not None else ''
    if receives is not None:
        transfer_events += postgres_stock_dispatch.MOVEMENT_EVENTS
    openings = {(row['company'],row['product']):row['quantity'] for row in db.execute(f"""
        SELECT o.company,o.product,o.quantity FROM inventory_openings o
        JOIN (SELECT DISTINCT company,product FROM inventory_counts {transfer_items}) i
          ON i.company=o.company AND i.product=o.product
    """)}
    positions = {key:[stock,0,0] for key,stock in openings.items()}
    latest = {}
    result = defaultdict(dict)
    custody = defaultdict(lambda:[0,0,0])
    custody_rows = set()
    for row in db.execute(EVENTS.format(transfer_items=transfer_items,transfer_events=transfer_events)):
        event = dict(row)
        if event['evidence'] != 1:
            raise ValueError('Inventory count history requires one audit event for each count, review and movement.')
        company,product,ref,action = (event[k] for k in ('company','product','ref','action'))
        key = company,product
        rep = event['stock_rep']
        location = company,product,rep
        if key not in positions:
            raise ValueError('Inventory count history requires a documented opening balance.')
        position = positions[key] if rep is None else custody[location]
        count_key = company,ref
        if action == 'inventory_count.recorded':
            count = counts[count_key]
            if event['audit_actor'] != count['actor']:
                raise ValueError('Inventory count actor does not match the audit record.')
            if (count['expected'],count['movement_revision']) != (position[0],position[2]):
                raise ValueError('Historical inventory count position or movement revision differs.')
            prior = latest.get(location)
            if prior is not None and counts[company,prior]['source_sequence'] >= count['source_sequence']:
                raise ValueError('Inventory count source and audit order differ.')
            latest[location] = ref
            result[company][ref] = {k:count[k] for k in
                                    ('product','expected','counted','movement_revision','difference','decision')}
            if custody_sales:
                result[company][ref]['stock_rep'] = rep
            result[company][ref].update(
                reserved_at_count=position[1], reserved_at_review=None,
                stock_before_review=None, stock_after_review=None, movement_revision_at_review=None,
                adjustment=0, status='matched' if not count['difference'] else 'pending',
            )
        elif action in ('inventory_count.adjusted','inventory_count.closed'):
            evidence = result[company].get(ref)
            if evidence is None:
                raise ValueError('Inventory count review precedes the count.')
            count = counts[count_key]
            if event['audit_actor'] != count['reviewer']:
                raise ValueError('Inventory count reviewer does not match the audit record.')
            adjustment = event['stock']
            if action == 'inventory_count.adjusted':
                if (latest[location] != ref or (count['expected'],count['movement_revision']) != (position[0],position[2])
                        or count['counted'] < position[1]):
                    raise ValueError('Inventory adjustment is stale or would consume historical reservations.')
            evidence.update(reserved_at_review=position[1],stock_before_review=position[0],
                            stock_after_review=position[0]+adjustment,movement_revision_at_review=position[2],
                            adjustment=adjustment,status='adjusted' if action=='inventory_count.adjusted' else 'closed')
        elif action.startswith('stock_transfer.'):
            _transfer_event(event,transfers[company][ref],position,custody,custody_rows)
        elif action=='stock_dispatch.receive':
            rep,quantity = receives[company,ref]
            custody_key = company,product,rep
            custody_rows.add(custody_key)
            custody[custody_key][0] += quantity
            custody[custody_key][2] += 1
        if event['stock_rep'] is not None:
            if event['stock'] > 0:
                custody_rows.add(location)
            if action in ('invoice.posted','sale_return.received'):
                # SQLite's main revision also tracks the company's sales and returns of the product.
                positions[key][2] += 1
        position[0] += event['stock']
        position[1] += event['reserved']
        position[2] += event['movement']
        if not 0 <= position[1] <= position[0]:
            raise ValueError('Historical main stock is below reservations or reservations are negative.')
    custody_totals = defaultdict(lambda:[0,0])
    if transfers is not None:
        stored = {(row['company'],row['product'],row['rep']):[row['stock'],row['reserved']]
                  for row in db.execute('SELECT company,product,rep,stock,reserved FROM stock_custody')}
        if stored != {location:custody[location][:2] for location in custody_rows}:
            raise ValueError('Stored custody stock or reservations differ from the location history.')
        for (company,product,_),(stock,reserved) in stored.items():
            custody_totals[company,product][0] += stock
            custody_totals[company,product][1] += reserved
    for row in db.execute(f"""
        SELECT p.company,p.id,p.stock,p.reserved FROM products p
        JOIN (SELECT DISTINCT company,product FROM inventory_counts {transfer_items}) i
          ON i.company=p.company AND i.product=p.id
    """):
        key = row['company'],row['id']
        stock,reserved = custody_totals[key]
        if positions[key][:2] != [row['stock']-stock-(transit or {}).get(key,0),row['reserved']-reserved]:
            raise ValueError('Audited stock and reservations differ from the stored main stock.')
    return result


def target_documents(db, company, history, *, custody_sales=False):
    extra = ",c.stock_rep" if custody_sales else ""
    documents = {}
    for row in db.execute(f"""
        SELECT v.id,v.product,v.expected,v.counted,v.movement_revision,v.difference,v.decision,v.adjustment,v.status{extra}
        FROM sales_inventory_count_check v JOIN inventory_counts c ON c.company=v.company AND c.id=v.id
        WHERE v.company=%s
    """, (company,)):
        identifier = row.pop('id')
        evidence = history.get(identifier)
        if evidence is None or any(row[key] != evidence[key] for key in row):
            raise ValueError('PostgreSQL inventory count documents differ from their audited history.')
        documents[identifier] = evidence
    if documents.keys() != history.keys():
        raise ValueError('PostgreSQL inventory count documents are missing from the reconciliation view.')
    return documents
