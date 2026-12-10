CREATE TABLE sales_returns (
    company TEXT NOT NULL, id TEXT NOT NULL, order_id TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES users(id), qty INTEGER NOT NULL CHECK(qty > 0),
    amount INTEGER NOT NULL CHECK(amount > 0),
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected','received')),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, received_at TEXT,
    PRIMARY KEY(company,id), FOREIGN KEY(company,order_id) REFERENCES orders(company,id),
    CHECK((status='received') = (received_at IS NOT NULL))
);
CREATE INDEX sales_returns_order ON sales_returns(company,order_id,status);
DROP VIEW account_entries;
ALTER TABLE journal RENAME TO journal_previous;
CREATE TABLE journal (
    company TEXT NOT NULL REFERENCES companies(id),
    kind TEXT NOT NULL CHECK(kind IN ('invoice','receipt','handover','sale_return')),
    ref TEXT NOT NULL, debit TEXT NOT NULL, credit TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK(amount > 0), CHECK(debit <> credit),
    CHECK(kind <> 'handover' OR (debit='CASH' AND credit='REP_CUSTODY')),
    CHECK(kind <> 'sale_return' OR (debit='SALES_RETURNS' AND credit='AR')),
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
      JOIN journal j ON j.company=r.company AND j.kind='sale_return' AND j.ref=r.id;
