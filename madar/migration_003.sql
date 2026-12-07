CREATE TABLE customer_receipts (
    company TEXT NOT NULL, id TEXT NOT NULL, customer TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES users(id), amount INTEGER NOT NULL CHECK(amount > 0),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,id), FOREIGN KEY(company,customer) REFERENCES customers(company,id)
);
INSERT INTO customer_receipts(company,id,customer,actor,amount,created)
    SELECT r.company,r.id,o.customer,r.actor,r.amount,r.created FROM receipts r
    JOIN orders o ON o.company=r.company AND o.id=r.order_id;
DROP TABLE receipts;
ALTER TABLE customer_receipts RENAME TO receipts;
UPDATE orders SET status='invoiced' WHERE status='paid';
CREATE INDEX receipts_customer ON receipts(company,customer);
CREATE INDEX orders_customer ON orders(company,customer);
CREATE INDEX audit_subject ON audit(company,action,subject);
CREATE VIEW account_entries AS
    SELECT j.company,o.customer,j.rowid AS sequence,j.ref,j.kind,j.amount AS debit,0 AS credit,
           (SELECT MIN(a.created) FROM audit a WHERE a.company=j.company
             AND a.action='invoice.posted' AND a.subject=j.ref) AS posted_at
      FROM orders o JOIN journal j ON j.company=o.company AND j.kind='invoice' AND j.ref=o.id
    UNION ALL
    SELECT j.company,r.customer,j.rowid,j.ref,j.kind,0,j.amount,r.created
      FROM receipts r JOIN journal j ON j.company=r.company AND j.kind='receipt' AND j.ref=r.id;
