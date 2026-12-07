CREATE TABLE expense_categories (
    company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL,
    name TEXT NOT NULL COLLATE NOCASE CHECK(length(trim(name)) BETWEEN 1 AND 100),
    parent TEXT, PRIMARY KEY(company,id),
    FOREIGN KEY(company,parent) REFERENCES expense_categories(company,id)
);
CREATE UNIQUE INDEX expense_category_siblings ON expense_categories(company,COALESCE(parent,''),name);
CREATE TABLE expenses (
    company TEXT NOT NULL, id TEXT NOT NULL, category TEXT NOT NULL,
    actor TEXT NOT NULL, source TEXT NOT NULL CHECK(source IN ('cash','custody')),
    amount INTEGER NOT NULL CHECK(amount > 0),
    note TEXT NOT NULL CHECK(length(trim(note)) BETWEEN 1 AND 250),
    status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected')),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_by TEXT, reviewed_at TEXT,
    PRIMARY KEY(company,id), FOREIGN KEY(company,category) REFERENCES expense_categories(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id),
    FOREIGN KEY(company,reviewed_by) REFERENCES members(company,user_id),
    CHECK((status='pending' AND reviewed_by IS NULL AND reviewed_at IS NULL)
       OR (status<>'pending' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)),
    CHECK(source='custody' OR status='approved')
);
CREATE INDEX expenses_actor ON expenses(company,actor,source,status);
DROP VIEW account_entries;
ALTER TABLE journal RENAME TO journal_previous;
CREATE TABLE journal (
    company TEXT NOT NULL REFERENCES companies(id),
    kind TEXT NOT NULL CHECK(kind IN ('invoice','receipt','handover','sale_return','customer_refund','expense')),
    ref TEXT NOT NULL, debit TEXT NOT NULL, credit TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK(amount > 0), CHECK(debit <> credit),
    CHECK(kind <> 'handover' OR (debit='CASH' AND credit='REP_CUSTODY')),
    CHECK(kind <> 'sale_return' OR (debit='SALES_RETURNS' AND credit='AR')),
    CHECK(kind <> 'customer_refund' OR (debit='AR' AND credit='CASH')),
    CHECK(kind <> 'expense' OR (debit='OPERATING_EXPENSE' AND credit IN ('CASH','REP_CUSTODY'))),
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
