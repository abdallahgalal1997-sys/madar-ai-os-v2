"""Daily operational review; uses original journals and settlement commands.

Selected day applies only to posted activity. Open work and custody are current.
"""
from madar import core, reports, treasury, inventory_counts, fieldwork


def workspace(db, company, user, role, query):
    core.require_role(role, 'owner', 'accountant', 'rep')
    try:
        fields = reports.query_fields(query, ('date', 'rep'))
        day = reports.date_option(fields.get('date', str(fieldwork.today())))
        if day > fieldwork.today():
            raise ValueError()
        _, _, start, end = reports.cairo_period({'from': str(day)})
    except (ValueError, OverflowError):
        raise core.Problem(400, 'invalid_report_filter') from None
    rep = user['id'] if role == 'rep' else fields.get('rep') or None
    if role == 'rep' and fields.get('rep') not in (None, '', rep):
        raise core.Problem(404, 'rep_not_found')
    balances = treasury.balances(db, company, user['id'] if role == 'rep' else None)
    if rep is not None and not any(b['rep'] == rep for b in balances):
        raise core.Problem(404, 'rep_not_found')
    p = dict(company=company, rep=rep, start=start, end=end, day=str(day))
    def rows(sql):
        return [dict(r) for r in db.execute(sql, p)]
    activity = rows(reports.ACTIVITY + """SELECT kind,COUNT(*) AS count,COALESCE(SUM(amount),0) AS amount
        FROM visible WHERE kind IN ('invoice','sale_return','receipt','expense','handover') GROUP BY kind""")
    metrics = {k: {'count': 0, 'amount': 0} for k in ('invoice','sale_return','receipt','expense','handover')}
    for a in activity:
        metrics[a['kind']] = {'count': a['count'], 'amount': a['amount']}
    movements = rows(reports.ACTIVITY + """SELECT kind,ref,amount,posted_at,customer FROM visible
        WHERE kind IN ('invoice','sale_return','receipt','expense','handover') ORDER BY posted_at DESC,seq DESC""")
    visits = rows("""SELECT COUNT(*) AS count FROM visits v JOIN customers c ON c.company=v.company AND c.id=v.customer
        WHERE v.company=:company AND v.visit_date=:day AND (:rep IS NULL OR (v.rep=:rep AND c.rep=:rep))""")[0]['count']
    handovers = rows("""SELECT h.id,h.rep,u.email,h.amount,h.status,h.created FROM cash_handovers h JOIN users u ON u.id=h.rep
        WHERE h.company=:company AND (:rep IS NULL OR h.rep=:rep) AND (h.status='pending' OR (h.created>=:start AND h.created<:end) OR (h.reviewed_at>=:start AND h.reviewed_at<:end)) ORDER BY h.created DESC,h.id""")
    expenses = rows("""SELECT e.id,e.actor AS rep,u.email,e.amount,e.note,e.status,e.created FROM expenses e JOIN users u ON u.id=e.actor
        WHERE e.company=:company AND (:rep IS NULL OR e.actor=:rep) AND (e.status='pending' OR (e.created>=:start AND e.created<:end) OR (e.reviewed_at>=:start AND e.reviewed_at<:end)) ORDER BY e.created DESC,e.id""")
    returns = rows("""SELECT r.id,r.qty,r.amount,r.status,r.created,c.name AS customer,o.product,p.name AS product_name
        FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
        JOIN customers c ON c.company=o.company AND c.id=o.customer JOIN products p ON p.company=o.company AND p.id=o.product
        WHERE r.company=:company AND (:rep IS NULL OR c.rep=:rep) AND (r.status IN ('pending','approved') OR (r.created>=:start AND r.created<:end) OR (r.received_at>=:start AND r.received_at<:end)) ORDER BY r.created DESC,r.id""")
    transfers = rows("""SELECT t.id,t.rep,u.email,t.product,p.name AS product_name,t.direction,t.qty,t.status,t.created,COALESCE(d.remaining,0) AS remaining
        FROM stock_transfers t JOIN users u ON u.id=t.rep JOIN products p ON p.company=t.company AND p.id=t.product
        LEFT JOIN stock_dispatch_progress d ON d.company=t.company AND d.id=t.id
        WHERE t.company=:company AND (:rep IS NULL OR t.rep=:rep) AND (t.status='pending' OR d.remaining>0 OR (t.created>=:start AND t.created<:end) OR (t.reviewed_at>=:start AND t.reviewed_at<:end)) ORDER BY t.created DESC,t.id""")
    stock = rows("""SELECT s.rep,u.email,s.product,p.name AS product_name,s.stock,s.reserved,COALESCE(d.qty,0) AS transit
        FROM stock_custody s JOIN users u ON u.id=s.rep JOIN products p ON p.company=s.company AND p.id=s.product
        LEFT JOIN (SELECT company,rep,product,SUM(remaining) AS qty FROM stock_dispatch_progress WHERE remaining>0 GROUP BY company,rep,product) d
        ON d.company=s.company AND d.rep=s.rep AND d.product=s.product
        WHERE s.company=:company AND (:rep IS NULL OR s.rep=:rep) AND (s.stock>0 OR s.reserved>0 OR d.qty>0)
        UNION ALL SELECT d.rep,u.email,d.product,p.name,0,0,SUM(d.remaining) FROM stock_dispatch_progress d
        JOIN users u ON u.id=d.rep JOIN products p ON p.company=d.company AND p.id=d.product
        WHERE d.company=:company AND (:rep IS NULL OR d.rep=:rep) AND d.remaining>0 AND NOT EXISTS
        (SELECT 1 FROM stock_custody s WHERE s.company=d.company AND s.rep=d.rep AND s.product=d.product)
        GROUP BY d.rep,d.product ORDER BY email,product_name""")
    counts = rows(f"""SELECT c.id,c.stock_rep AS rep,u.email,c.product,p.name AS product_name,c.expected,c.counted,c.counted-c.expected AS difference,c.created,c.note
        FROM inventory_counts c JOIN users u ON u.id=c.stock_rep JOIN products p ON p.company=c.company AND p.id=c.product
        LEFT JOIN inventory_count_reviews r ON r.company=c.company AND r.count_id=c.id
        WHERE c.company=:company AND (:rep IS NULL OR c.stock_rep=:rep) AND c.expected<>c.counted AND r.decision IS NULL AND {inventory_counts.LATEST}
        ORDER BY c.created DESC,c.id""")
    return {'date': str(day), 'today': str(fieldwork.today()), 'rep':rep, 'reps': [{'id':b['rep'],'email':b['email']} for b in balances],
            'balances':[b for b in balances if rep is None or b['rep']==rep], 'metrics':metrics, 'visits':visits,
            'movements':movements, 'handovers':handovers,'expenses':expenses,'returns':returns,'transfers':transfers,'stock':stock,'counts':counts}
