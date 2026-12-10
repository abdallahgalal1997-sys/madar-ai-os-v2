CREATE TABLE posting_period_locks (
    company TEXT PRIMARY KEY REFERENCES companies(id),
    closed_through TEXT,
    cutoff_utc TEXT,
    revision INTEGER NOT NULL CHECK(revision>0),
    reason TEXT NOT NULL,
    changed_by TEXT NOT NULL,
    changed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(company,changed_by) REFERENCES members(company,user_id),
    CHECK((closed_through IS NULL) = (cutoff_utc IS NULL))
);
ALTER TABLE journal ADD COLUMN posted_at TEXT;
DROP VIEW account_entries;
CREATE VIEW account_entries AS
    SELECT j.company,o.customer,j.rowid AS sequence,j.ref,j.kind,j.amount AS debit,0 AS credit,
           COALESCE(j.posted_at,(SELECT MIN(a.created) FROM audit a WHERE a.company=j.company
             AND a.action='invoice.posted' AND a.subject=j.ref)) AS posted_at
      FROM orders o JOIN journal j ON j.company=o.company AND j.kind='invoice' AND j.ref=o.id
    UNION ALL
    SELECT j.company,r.customer,j.rowid,j.ref,j.kind,0,j.amount,COALESCE(j.posted_at,r.created)
      FROM receipts r JOIN journal j ON j.company=r.company AND j.kind='receipt' AND j.ref=r.id
    UNION ALL
    SELECT j.company,o.customer,j.rowid,j.ref,j.kind,0,j.amount,COALESCE(j.posted_at,r.received_at)
      FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
      JOIN journal j ON j.company=r.company AND j.kind='sale_return' AND j.ref=r.id
    UNION ALL
    SELECT j.company,r.customer,j.rowid,j.ref,j.kind,j.amount,0,COALESCE(j.posted_at,r.created)
      FROM customer_refunds r
      JOIN journal j ON j.company=r.company AND j.kind='customer_refund' AND j.ref=r.id;
