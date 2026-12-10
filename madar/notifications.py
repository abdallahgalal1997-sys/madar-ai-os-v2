from madar import core, reports

CATEGORIES = ('sales','finance','field','inventory')
PRIORITIES = ('high','normal')

PAGE_SIZE = 30

INBOX = """
WITH events AS (
    SELECT a.id,a.created,a.action AS kind,c.name AS detail,c.rep AS recipient,
           CASE a.action WHEN 'order.created' THEN 'office'
                WHEN 'order.preparing' THEN 'owner' WHEN 'order.ready' THEN 'owner' ELSE 'field' END AS audience,NULL AS transfer,NULL AS incident,1 AS active
      FROM audit a JOIN orders o ON o.company=a.company AND o.id=a.subject
      JOIN customers c ON c.company=o.company AND c.id=o.customer
     WHERE a.company=:company AND (
           (a.action='order.created' AND o.status='waiting' AND o.stage IS NULL)
        OR (a.action='order.preparing' AND o.stage='preparing')
        OR (a.action='order.ready' AND o.stage='ready')
        OR (a.action='order.shipped' AND o.stage='shipped')
        OR (a.action='invoice.posted' AND a.actor<>:user))
    UNION ALL
    SELECT a.id,a.created,a.action,NULL,h.rep,
           CASE WHEN a.action='handover.requested' THEN 'office' ELSE 'field' END,NULL,NULL,1
      FROM audit a JOIN cash_handovers h ON h.company=a.company AND h.id=a.subject
     WHERE a.company=:company AND (
           (a.action='handover.requested' AND h.status='pending')
        OR a.action IN ('handover.approved','handover.rejected'))
    UNION ALL
    SELECT a.id,a.created,a.action,NULL,e.actor,
           CASE WHEN a.action='expense.pending' THEN 'office' ELSE 'field' END,NULL,NULL,1
      FROM audit a JOIN expenses e ON e.company=a.company AND e.id=a.subject
     WHERE a.company=:company AND e.source='custody' AND (
           (a.action='expense.pending' AND e.status='pending')
        OR a.action IN ('expense.approved','expense.rejected'))
    UNION ALL
    SELECT a.id,a.created,a.action,NULL,p.rep,
           CASE WHEN a.action='plan.submit' THEN 'office' ELSE 'field' END,NULL,NULL,1
      FROM audit a JOIN weekly_plans p ON p.company=a.company AND p.id=a.subject
     WHERE a.company=:company AND (
           (a.action='plan.submit' AND p.status='submitted'
            AND a.id=(SELECT MAX(b.id) FROM audit b WHERE b.company=a.company AND b.action=a.action AND b.subject=a.subject))
        OR a.action IN ('plan.approve','plan.revise'))
    UNION ALL
    SELECT a.id,a.created,a.action,c.name,c.rep,
           CASE WHEN a.action IN ('sale_return.requested','sale_return.approved') THEN 'office' ELSE 'field' END,NULL,NULL,1
      FROM audit a JOIN sales_returns r ON r.company=a.company AND r.id=a.subject
      JOIN orders o ON o.company=r.company AND o.id=r.order_id
      JOIN customers c ON c.company=o.company AND c.id=o.customer
     WHERE a.company=:company AND (
           (a.action='sale_return.requested' AND r.status='pending')
        OR (a.action='sale_return.approved' AND r.status='approved')
        OR a.action IN ('sale_return.received','sale_return.rejected'))
    UNION ALL
    SELECT a.id,a.created,a.action,p.name || ' · ' || t.qty,t.rep,'field',t.id,NULL,1
      FROM audit a JOIN stock_transfers t ON t.company=a.company AND t.id=a.subject
      JOIN products p ON p.company=t.company AND p.id=t.product
     WHERE a.company=:company AND a.action='stock_dispatch.sent'
    UNION ALL
    SELECT a.id,a.created,a.action,
           CASE a.action WHEN 'stock_dispatch.incident_reported' THEN p.name || ' · ' || i.qty
                WHEN 'stock_dispatch.incident_approved' THEN p.name || ' · الكمية المسوّاة: ' || i.settled_qty
                ELSE p.name END,
           t.rep,CASE WHEN a.action='stock_dispatch.incident_reported' THEN 'owner' ELSE 'field' END,t.id,i.id,1
      FROM audit a JOIN stock_dispatch_incidents i ON i.company=a.company AND i.id=a.subject
      JOIN stock_transfers t ON t.company=i.company AND t.id=i.transfer
      JOIN products p ON p.company=t.company AND p.id=t.product
     WHERE a.company=:company AND a.action IN (
           'stock_dispatch.incident_reported','stock_dispatch.incident_approved','stock_dispatch.incident_dismissed')
    UNION ALL
    SELECT a.id,a.created,a.action,p.name || ' · المتبقي: ' || d.remaining,NULL,'office',t.id,NULL,
           d.remaining>0 AND t.schedule_revision=n.schedule_revision
      FROM stock_dispatch_overdue_alerts n
      JOIN audit a ON a.id=n.event_id AND a.company=n.company
      JOIN stock_dispatch_progress d ON d.company=n.company AND d.id=n.transfer
      JOIN stock_transfers t ON t.company=n.company AND t.id=n.transfer
      JOIN products p ON p.company=t.company AND p.id=t.product
     WHERE n.company=:company
    UNION ALL
    SELECT a.id,a.created,'automation.followup',c.name,c.rep,'field',NULL,NULL,1
      FROM audit a JOIN automation_runs r ON r.company=a.company AND r.followup=a.subject AND r.result='created'
      JOIN customer_followups f ON f.company=r.company AND f.id=r.followup
      JOIN customers c ON c.company=f.company AND c.id=f.customer
     WHERE a.company=:company AND a.action='followup.created' AND f.completed_at IS NULL
       AND c.rep IS NOT NULL
), visible AS (
    SELECT e.id,e.created,e.kind,e.detail,e.transfer,e.incident,e.active,m.read_at,
           a.subject, f.customer AS customer_id,p.week AS plan_week,
           CASE WHEN e.kind LIKE 'order.%' OR e.kind LIKE 'invoice.%' OR e.kind LIKE 'sale_return.%' THEN 'sales'
                WHEN e.kind LIKE 'handover.%' OR e.kind LIKE 'expense.%' THEN 'finance'
                WHEN e.kind LIKE 'stock_dispatch.%' THEN 'inventory' ELSE 'field' END AS category,
           CASE WHEN e.kind IN ('order.created','order.preparing','order.ready','order.shipped',
             'handover.requested','expense.pending','plan.submit','plan.revise','sale_return.requested',
             'sale_return.approved','stock_dispatch.overdue','stock_dispatch.incident_reported','stock_dispatch.sent')
             THEN 'high' ELSE 'normal' END AS priority
      FROM events e JOIN audit a ON a.company=:company AND a.id=e.id
      LEFT JOIN customer_followups f ON e.kind='automation.followup' AND f.company=:company AND f.id=a.subject
      LEFT JOIN weekly_plans p ON e.kind LIKE 'plan.%' AND p.company=:company AND p.id=a.subject
      LEFT JOIN notification_reads m ON m.company=:company AND m.user_id=:user AND m.event_id=e.id
     WHERE (:role IN ('accountant','owner') AND e.audience='office')
        OR (:role='owner' AND e.audience='owner')
        OR (:role='rep' AND e.audience='field' AND e.recipient=:user)
)
"""


ITEM_FIELDS = 'id,created,kind,detail,transfer,incident,read_at,subject,customer_id,plan_week,category,priority,active'

def workspace(db, company, user, role, query):
    try:
        fields = reports.query_fields(query, ('page','status','category','priority'))
        page = int(fields.get('page', '1'))
        status = fields.get('status', 'all')
        category = fields.get('category', 'all')
        priority = fields.get('priority', 'all')
        if not 1 <= page <= 1_000_000 or status not in ('all','unread') or category not in ('all',*CATEGORIES) or priority not in ('all',*PRIORITIES):
            raise ValueError()
    except ValueError:
        raise core.Problem(400, 'invalid_inbox_filter') from None
    params = dict(company=company,user=user['id'],role=role,unread_only=status=='unread',
                  size=PAGE_SIZE,offset=(page-1)*PAGE_SIZE,category_filter=category,priority_filter=priority)
    counts = db.execute(INBOX + 'SELECT COUNT(*) AS total,COUNT(CASE WHEN read_at IS NULL THEN 1 END) AS unread,COUNT(CASE WHEN read_at IS NULL AND priority=\'high\' THEN 1 END) AS high_unread FROM visible WHERE active',
                        params).fetchone()
    condition = "active AND (NOT :unread_only OR read_at IS NULL) AND (:category_filter='all' OR category=:category_filter) AND (:priority_filter='all' OR priority=:priority_filter)"
    count = db.execute(INBOX + 'SELECT COUNT(*) FROM visible WHERE '+condition,params).fetchone()[0]
    items = [dict(row) for row in db.execute(INBOX + 'SELECT '+ITEM_FIELDS+' FROM visible WHERE '+condition+" ORDER BY id DESC LIMIT :size OFFSET :offset",params)]
    return {'items': items,'unread': counts['unread'],'high_unread':counts['high_unread'],'total':counts['total'],
            'count':count,'page':page,'page_size':PAGE_SIZE}


def unread_count(db, company, user, role):
    """Same authorized, active inbox as workspace, without fetching message payloads."""
    return db.execute(INBOX + 'SELECT COUNT(*) FROM visible WHERE active AND read_at IS NULL',
                      dict(company=company,user=user['id'],role=role)).fetchone()[0]


def event(db, company, user, role, event_id):
    row = db.execute(INBOX + 'SELECT '+ITEM_FIELDS+' FROM visible WHERE id=:item',
                     dict(company=company,user=user['id'],role=role,item=event_id)).fetchone()
    if row is None:
        raise core.Problem(404, 'notification_not_found')
    return dict(row)


def mark(db, company, user, role, event_id=None):
    params = dict(company=company,user=user['id'],role=role,item=event_id)
    if event_id is not None and not db.execute(INBOX + 'SELECT id FROM visible WHERE id=:item',params).fetchone():
        raise core.Problem(404,'notification_not_found')
    db.execute(INBOX + """
        INSERT OR IGNORE INTO notification_reads(company,user_id,event_id)
        SELECT :company,:user,id FROM visible WHERE read_at IS NULL AND ((:item IS NULL AND active) OR id=:item)
    """,params)
    return {'ok':True}
