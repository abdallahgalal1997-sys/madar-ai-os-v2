ALTER TABLE sales_returns ADD COLUMN sellable_qty INTEGER
    CHECK(sellable_qty IS NULL OR (status='received' AND sellable_qty BETWEEN 0 AND qty));
UPDATE sales_returns SET sellable_qty=qty WHERE status='received';
CREATE TABLE customer_refunds (
    company TEXT NOT NULL, id TEXT NOT NULL, customer TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES users(id), amount INTEGER NOT NULL CHECK(amount > 0),
    reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 250),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,id), FOREIGN KEY(company,customer) REFERENCES customers(company,id)
);
CREATE INDEX customer_refunds_customer ON customer_refunds(company,customer);
DROP VIEW account_entries;
ALTER TABLE journal RENAME TO journal_previous;
CREATE TABLE journal (
    company TEXT NOT NULL REFERENCES companies(id),
    kind TEXT NOT NULL CHECK(kind IN ('invoice','receipt','handover','sale_return','customer_refund')),
    ref TEXT NOT NULL, debit TEXT NOT NULL, credit TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK(amount > 0), CHECK(debit <> credit),
    CHECK(kind <> 'handover' OR (debit='CASH' AND credit='REP_CUSTODY')),
    CHECK(kind <> 'sale_return' OR (debit='SALES_RETURNS' AND credit='AR')),
    CHECK(kind <> 'customer_refund' OR (debit='AR' AND credit='CASH')),
    PRIMARY KEY(company,kind,ref)
);
INSERT INTO journal(rowid,company,kind,ref,debit,credit,amount)
    SELECT rowid,company,kind,ref,debit,credit,amount FROM journal_previous;
DROP TABLE journal_previous;
CREATE VIEW account_entries AS
    SELECT j.company,o.customer,j.rowid AS sequence,j.ref,j.kind,j.amount AS debit,0 AS credit,
           (SELECT MIN(a.created) FROM audit a WHERE a.company=j.company
             AND a.action='invoice.posted' AND a.subject=j.ref) AS posted_at
      FROM orders o JOIN journal j ON j.company=o.company AND j.kind='invoice' AND j.ref=o.id
    UNION ALL
    SELECT j.company,r.customer,j.rowid,j.ref,j.kind,0,j.amount,r.created
      FROM receipts r JOIN journal j ON j.company=r.company AND j.kind='receipt' AND j.ref=r.id
    UNION ALL
    SELECT j.company,o.customer,j.rowid,j.ref,j.kind,0,j.amount,r.received_at
      FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
      JOIN journal j ON j.company=r.company AND j.kind='sale_return' AND j.ref=r.id
    UNION ALL
    SELECT j.company,r.customer,j.rowid,j.ref,j.kind,j.amount,0,r.created
      FROM customer_refunds r
      JOIN journal j ON j.company=r.company AND j.kind='customer_refund' AND j.ref=r.id;
