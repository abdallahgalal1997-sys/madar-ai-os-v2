CREATE TABLE unbilled_supplier_returns (
    company TEXT NOT NULL,
    id TEXT NOT NULL,
    receipt TEXT NOT NULL,
    actor TEXT NOT NULL,
    qty INTEGER NOT NULL CHECK(qty>0),
    reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 250),
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,receipt) REFERENCES supplier_receipts(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE INDEX unbilled_supplier_returns_receipt ON unbilled_supplier_returns(company,receipt);
CREATE VIEW supplier_receipt_quantities AS
WITH returned AS (
    SELECT r.company,r.id,r.qty,
           (SELECT COALESCE(SUM(t.qty),0) FROM unbilled_supplier_returns t
             WHERE t.company=r.company AND t.receipt=r.id) AS unbilled_returned,
           (SELECT COALESCE(SUM(t.qty),0) FROM supplier_returns t
             WHERE t.company=r.company AND t.receipt=r.id) AS billed_returned
      FROM supplier_receipts r
)
SELECT company,id,unbilled_returned+billed_returned AS returned_qty,
       qty-unbilled_returned AS invoiceable_qty,
       qty-unbilled_returned-billed_returned AS remaining_qty
  FROM returned;
