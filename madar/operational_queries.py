"""Fixed shared operational read projections for custody and live summary."""

POSITIONS = """SELECT s.rep,s.product,p.name AS product_name,u.email,
                        s.stock::bigint AS stock,s.reserved::bigint AS reserved
                        FROM stock_custody s JOIN products p ON p.company=s.company AND p.id=s.product
                        JOIN users u ON u.id=s.rep WHERE s.company=%s AND (%s::text IS NULL OR s.rep=%s)
                        ORDER BY p.name,p.id,s.rep LIMIT 100"""

MAIN_INVENTORY = '''SELECT p.name,COALESCE(s.stock,0)::bigint AS stock,COALESCE(s.reserved,0)::bigint AS reserved
                        FROM sales_main_stock_check s JOIN products p ON p.company=s.company AND p.id=s.id
                        WHERE s.company=%s ORDER BY p.name,p.id LIMIT 10'''

REP_INVENTORY = '''SELECT p.name,s.stock,s.reserved FROM stock_custody s JOIN products p ON p.company=s.company AND p.id=s.product
                        WHERE s.company=%s AND s.rep=%s ORDER BY p.name,p.id LIMIT 10'''

TRANSFERS = """SELECT t.id,t.rep,t.product,p.name AS product_name,t.direction,t.qty,
               COALESCE(d.received,CASE WHEN t.status='posted' AND t.direction='issue' THEN t.qty ELSE 0 END)::bigint AS received,
               COALESCE(d.recovered,0)::bigint AS recovered,COALESCE(d.lost,0)::bigint AS lost,
               COALESCE(d.remaining,0)::bigint AS remaining,t.expected_on::text,t.schedule_revision,
               EXISTS(SELECT 1 FROM stock_dispatch_incidents i WHERE i.company=t.company AND i.transfer=t.id) AS has_incidents,
               EXISTS(SELECT 1 FROM stock_dispatch_incidents i WHERE i.company=t.company AND i.transfer=t.id AND i.status='pending') AS pending_incident,
               CASE WHEN d.remaining>0 AND d.remaining=d.qty THEN 'in_transit'
                    WHEN d.remaining>0 THEN 'partial' WHEN d.recovered>0 OR d.lost>0 THEN 'closed'
                    ELSE t.status END AS status
        FROM stock_transfers t JOIN products p ON p.company=t.company AND p.id=t.product
        LEFT JOIN sales_dispatch_progress d ON d.company=t.company AND d.id=t.id
        WHERE t.company=%s AND (%s::text IS NULL OR t.rep=%s)
        ORDER BY t.source_sequence DESC LIMIT 100"""

BALANCES = """WITH collected AS (
        SELECT r.company,r.actor,SUM(j.amount) AS total FROM receipts r JOIN journal j
            ON j.company=r.company AND j.kind='receipt' AND j.ref=r.id AND j.debit='REP_CUSTODY'
        WHERE r.company=? GROUP BY r.company,r.actor
    ), debit_custody AS (
        SELECT h.company,h.rep,j.amount FROM cash_handovers h JOIN journal j
            ON j.company=h.company AND j.kind='handover' AND j.ref=h.id
        WHERE h.company=?
        UNION ALL
        SELECT e.company,e.actor,j.amount FROM expenses e JOIN journal j
            ON j.company=e.company AND j.kind='expense' AND j.ref=e.id AND j.credit='REP_CUSTODY'
        WHERE e.company=?
    ), transferred AS (
        SELECT company,rep,SUM(amount) AS total FROM debit_custody GROUP BY company,rep
    ), pending_items AS (
        SELECT company,rep,amount FROM cash_handovers WHERE company=? AND status='pending'
        UNION ALL
        SELECT company,actor,amount FROM expenses WHERE company=? AND source='custody' AND status='pending'
    ), pending AS (
        SELECT company,rep,SUM(amount) AS total FROM pending_items GROUP BY company,rep
    )
    SELECT m.user_id AS rep,u.email,COALESCE(c.total,0)-COALESCE(t.total,0) AS custody,
           COALESCE(p.total,0) AS pending
      FROM members m JOIN users u ON u.id=m.user_id
      LEFT JOIN collected c ON c.company=m.company AND c.actor=m.user_id
      LEFT JOIN transferred t ON t.company=m.company AND t.rep=m.user_id
      LEFT JOIN pending p ON p.company=m.company AND p.rep=m.user_id
     WHERE m.company=? AND m.role='rep'"""

HANDOVERS = """SELECT h.id,h.amount,h.status,h.created,h.reviewed_at,
                                            u.email,reviewer.email AS reviewer
                                       FROM cash_handovers h JOIN users u ON u.id=h.rep
                                       LEFT JOIN users reviewer ON reviewer.id=h.reviewed_by
                                      WHERE h.company=?"""

CASH = """SELECT COALESCE(SUM(CASE WHEN debit='CASH' THEN amount ELSE -amount END),0) AS expected,
                                      COALESCE(MAX(rowid),0) AS journal_revision
                               FROM journal WHERE company=? AND (debit='CASH' OR credit='CASH')"""
