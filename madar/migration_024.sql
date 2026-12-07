DROP VIEW account_entries;
ALTER TABLE journal RENAME TO journal_previous;
CREATE TABLE journal (
    company TEXT NOT NULL REFERENCES companies(id),
    kind TEXT NOT NULL CHECK(kind IN ('invoice','receipt','handover','sale_return','customer_refund','expense','cash_shortage','cash_surplus')),
    ref TEXT NOT NULL, debit TEXT NOT NULL, credit TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK(amount > 0), posted_at TEXT, CHECK(debit <> credit),
    CHECK(kind <> 'handover' OR (debit='CASH' AND credit='REP_CUSTODY')),
    CHECK(kind <> 'sale_return' OR (debit='SALES_RETURNS' AND credit='AR')),
    CHECK(kind <> 'customer_refund' OR (debit='AR' AND credit='CASH')),
    CHECK(kind <> 'expense' OR (debit='OPERATING_EXPENSE' AND credit IN ('CASH','REP_CUSTODY'))),
    CHECK(kind <> 'cash_shortage' OR (debit='CASH_SHORTAGE' AND credit='CASH')),
    CHECK(kind <> 'cash_surplus' OR (debit='CASH' AND credit='CASH_SURPLUS')),
    PRIMARY KEY(company,kind,ref)
);
INSERT INTO journal(rowid,company,kind,ref,debit,credit,amount,posted_at)
    SELECT rowid,company,kind,ref,debit,credit,amount,posted_at FROM journal_previous;
DROP TABLE journal_previous;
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

INSERT INTO operating_accounts VALUES
    ('CASH_SHORTAGE','عجز الخزينة','expense','debit',70),
    ('CASH_SURPLUS','زيادة الخزينة','revenue','credit',80);
CREATE TABLE cash_count_reviews (
    company TEXT NOT NULL,
    count_id TEXT NOT NULL,
    reviewer TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('adjust','close')),
    reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 250),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,count_id),
    FOREIGN KEY(company,count_id) REFERENCES cash_counts(company,id),
    FOREIGN KEY(company,reviewer) REFERENCES members(company,user_id)
);
