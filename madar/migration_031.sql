DROP VIEW account_entries;
ALTER TABLE journal RENAME TO journal_previous;
CREATE TABLE journal (
    company TEXT NOT NULL REFERENCES companies(id),
    kind TEXT NOT NULL CHECK(kind IN ('invoice','receipt','handover','sale_return','customer_refund','expense','cash_shortage','cash_surplus','supplier_invoice','supplier_payment')),
    ref TEXT NOT NULL, debit TEXT NOT NULL, credit TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK(amount > 0), posted_at TEXT, CHECK(debit <> credit),
    CHECK(kind <> 'handover' OR (debit='CASH' AND credit='REP_CUSTODY')),
    CHECK(kind <> 'sale_return' OR (debit='SALES_RETURNS' AND credit='AR')),
    CHECK(kind <> 'customer_refund' OR (debit='AR' AND credit='CASH')),
    CHECK(kind <> 'expense' OR (debit='OPERATING_EXPENSE' AND credit IN ('CASH','REP_CUSTODY'))),
    CHECK(kind <> 'cash_shortage' OR (debit='CASH_SHORTAGE' AND credit='CASH')),
    CHECK(kind <> 'cash_surplus' OR (debit='CASH' AND credit='CASH_SURPLUS')),
    CHECK(kind <> 'supplier_invoice' OR (debit='PURCHASES_CLEARING' AND credit='AP')),
    CHECK(kind <> 'supplier_payment' OR (debit='AP' AND credit='CASH')),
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

ALTER TABLE company_account_names RENAME TO previous_company_account_names;
ALTER TABLE operating_accounts RENAME TO previous_operating_accounts;
CREATE TABLE operating_accounts (
    code TEXT PRIMARY KEY,
    standard_name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('asset','liability','revenue','contra_revenue','expense')),
    normal_side TEXT NOT NULL CHECK (normal_side IN ('debit','credit')),
    display_order INTEGER NOT NULL UNIQUE
);
CREATE TABLE company_account_names (
    company TEXT NOT NULL REFERENCES companies(id),
    account TEXT NOT NULL REFERENCES operating_accounts(code),
    display_name TEXT CHECK (display_name IS NULL OR length(trim(display_name)) BETWEEN 1 AND 80),
    revision INTEGER NOT NULL CHECK (revision>0),
    PRIMARY KEY (company,account)
);
INSERT INTO operating_accounts SELECT * FROM previous_operating_accounts;
INSERT INTO company_account_names SELECT * FROM previous_company_account_names;
DROP TABLE previous_company_account_names;
DROP TABLE previous_operating_accounts;

INSERT INTO operating_accounts VALUES
    ('AP','مستحقات الموردين','liability','credit',90),
    ('PURCHASES_CLEARING','مشتريات مخزنية قيد التقييم','asset','debit',100);
CREATE TABLE supplier_invoices (
    company TEXT NOT NULL,
    receipt TEXT NOT NULL,
    actor TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK(amount>0),
    invoice_ref TEXT NOT NULL CHECK(length(trim(invoice_ref)) BETWEEN 1 AND 120),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,receipt),
    FOREIGN KEY(company,receipt) REFERENCES supplier_receipts(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE TABLE supplier_payments (
    company TEXT NOT NULL,
    id TEXT NOT NULL,
    supplier TEXT NOT NULL,
    actor TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK(amount>0),
    note TEXT NOT NULL CHECK(length(note)<=250),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,supplier) REFERENCES suppliers(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE INDEX supplier_receipts_supplier ON supplier_receipts(company,supplier);
CREATE INDEX supplier_payments_supplier ON supplier_payments(company,supplier);
