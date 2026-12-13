from datetime import datetime, timezone
from uuid import UUID

from madar import core, fieldwork, followups, reports, treasury, procurement_storage as st

PREVIEW_SIZE = 5


def deliveries(db, params, *, postgres=False):
    sql = """
        SELECT o.id,c.name AS customer,c.rep,p.name AS product,o.qty,o.expected_delivery_on,
               a.created AS delivered_at,
               CASE WHEN o.stage='delivered' THEN 'delivered'
                    WHEN o.expected_delivery_on<:day THEN 'overdue' ELSE 'due' END AS delivery_status
          FROM orders o JOIN customers c ON c.company=o.company AND c.id=o.customer
          JOIN products p ON p.company=o.company AND p.id=o.product
          LEFT JOIN audit a ON a.company=o.company AND a.subject=o.id AND a.action='order.delivered'
         WHERE o.company=:company AND (:rep IS NULL OR c.rep=:rep)
           AND ((o.status='waiting' AND o.stage='shipped' AND o.expected_delivery_on<=:day)
                OR (o.status='invoiced' AND o.stage='delivered' AND a.created>=:begin AND a.created<:end
                    AND (:rep IS NULL OR a.actor=:rep)))
         ORDER BY CASE WHEN o.stage='shipped' THEN o.expected_delivery_on END,
                  CASE WHEN o.stage='shipped' THEN o.rowid END,
                  a.created DESC,a.id DESC"""
    return st.rows(db, reports.activity_sql(sql,postgres),reports.utc_bounds(params,postgres,'begin','end'),postgres=postgres)


def delivery_overview(db, company, role, *, postgres=False):
    core.require_role(role, 'owner', 'accountant')
    day = fieldwork.today().isoformat()
    begin, end = reports.cairo_period({'from':day})[2:]
    reps = st.rows(db, """SELECT u.id,u.email FROM members m JOIN users u ON u.id=m.user_id
                            WHERE m.company=? AND m.role='rep' ORDER BY u.email""", (company,),postgres=postgres)
    return {'date':day, 'reps':reps,
            'items':deliveries(db, dict(company=company, rep=None, day=day, begin=begin, end=end),postgres=postgres)}


def delivered_orders(db, company, begin, end, rep_filter=None, *, postgres=False):
    sql = """
        SELECT o.id,c.name AS customer,c.rep,u.email,o.expected_delivery_on,a.created AS delivered_at
          FROM audit a JOIN orders o ON o.company=a.company AND o.id=a.subject
          JOIN customers c ON c.company=o.company AND c.id=o.customer
          LEFT JOIN users u ON u.id=c.rep
         WHERE a.company=? AND a.action='order.delivered' AND a.created>=? AND a.created<?
           AND o.stage='delivered' AND o.status='invoiced'"""
    bounds=reports.utc_bounds(dict(begin=begin,end=end),postgres,'begin','end')
    params = (company,bounds['begin'],bounds['end'])
    if rep_filter is not None:
        sql += (' AND c.rep IS NOT DISTINCT FROM ?' if postgres else ' AND c.rep IS ?')+' ORDER BY a.created DESC,a.id DESC'
        params += (None if rep_filter == 'unassigned' else rep_filter,)
    for row in st.rows(db,sql,params,postgres=postgres):
        expected = row['expected_delivery_on']
        if not expected:
            yield row, 'unscheduled'
        else:
            delivered_at = datetime.fromisoformat(row['delivered_at']).replace(tzinfo=timezone.utc)
            delivered_on = delivered_at.astimezone(reports.CAIRO).date().isoformat()
            yield row, 'late' if delivered_on > expected else 'on_time'


def delivery_performance(db, company, role, query, *, postgres=False):
    core.require_role(role, 'owner', 'accountant')
    try:
        fields = reports.query_fields(query, ('from','to'))
        first, last, begin, end = reports.cairo_period(fields)
    except (ValueError, OverflowError):
        raise core.Problem(400, 'invalid_report_filter') from None
    by_rep = {}
    for row, kind in delivered_orders(db, company, begin, end,postgres=postgres):
        counts = by_rep.setdefault(row['rep'], {
            'rep':row['rep'], 'email':row['email'], 'on_time':0, 'late':0, 'unscheduled':0,
        })
        counts[kind] += 1
    rows = sorted(by_rep.values(), key=lambda row: (row['rep'] is None, row['email'] or ''))
    return {'from':first.isoformat(), 'to':last.isoformat(), 'items':rows}


def delivery_performance_orders(db, company, role, query, *, postgres=False):
    core.require_role(role, 'owner', 'accountant')
    try:
        fields = reports.query_fields(query, ('from','to','rep','kind','page'))
        _, _, begin, end = reports.cairo_period(fields)
        rep = fields.get('rep', '')
        kind = fields.get('kind')
        page = int(fields.get('page','1'))
        if rep != 'unassigned' and str(UUID(rep)) != rep:
            raise ValueError()
        if kind not in ('on_time','late','unscheduled') or not 1 <= page <= 1_000_000:
            raise ValueError()
    except (ValueError, OverflowError):
        raise core.Problem(400, 'invalid_report_filter') from None
    offset = (page-1)*reports.PAGE_SIZE
    count = 0
    items = []
    for row, category in delivered_orders(db, company, begin, end, rep,postgres=postgres):
        if category == kind:
            if offset <= count < offset+reports.PAGE_SIZE:
                items.append({key:row[key] for key in ('id','customer','expected_delivery_on','delivered_at')})
            count += 1
    return {'items':items, 'page':page, 'page_size':reports.PAGE_SIZE, 'count':count}


def workspace(db, company, user, *, postgres=False):
    day = fieldwork.today().isoformat()
    begin, end = reports.cairo_period({'from':day})[2:]
    params = dict(company=company, rep=user['id'], day=day, begin=begin, end=end)
    planned = st.rows(db,"""
        SELECT i.id,i.customer AS customer_id,c.name AS customer,v.id IS NOT NULL AS completed
          FROM plan_items i JOIN weekly_plans p ON p.company=i.company AND p.id=i.plan
          JOIN customers c ON c.company=i.company AND c.id=i.customer
          LEFT JOIN visits v ON v.company=i.company AND v.plan_item=i.id
         WHERE i.company=:company AND p.rep=:rep AND c.rep=:rep
           AND p.status='approved' AND i.visit_date=:day ORDER BY c.name,i.id""", params,postgres=postgres)
    actual = st.scalar(db,"""SELECT COUNT(*) FROM visits v JOIN customers c
                            ON c.company=v.company AND c.id=v.customer
                           WHERE v.company=:company AND v.rep=:rep AND c.rep=:rep AND v.visit_date=:day""",
                        params,postgres=postgres)
    due = [task for task in followups.workspace(db, company, user, 'rep', '',postgres=postgres)['items'] if task['due_date'] <= day]
    collected = st.scalar(db,"""SELECT COALESCE(SUM(j.amount),0) FROM receipts r JOIN customers c
                              ON c.company=r.company AND c.id=r.customer
                              JOIN journal j ON j.company=r.company AND j.kind='receipt' AND j.ref=r.id
                             WHERE r.company=:company AND r.actor=:rep AND c.rep=:rep
                               AND r.created>=:begin AND r.created<:end""", reports.utc_bounds(params,postgres,'begin','end'),postgres=postgres)
    custody, = treasury.balances(db, company, user['id'],postgres=postgres)
    shipments = deliveries(db, params,postgres=postgres)
    pending = [{**item, 'overdue':int(item['delivery_status'] == 'overdue')}
               for item in shipments if item['delivery_status'] != 'delivered']
    delivered = [item for item in shipments if item['delivery_status'] == 'delivered']
    return {'date':day, 'visits':actual, 'planned_count':len(planned),
            'completed_planned':sum(visit['completed'] for visit in planned),
            'pending_planned':[visit for visit in planned if not visit['completed']][:PREVIEW_SIZE],
            'followups_due':len(due), 'followup_preview':due[:PREVIEW_SIZE],
            'deliveries_due':pending,
            'delivered_today':delivered,
            'collected':collected, 'custody':custody['custody'],
            'available_custody':custody['custody']-custody['pending']}
