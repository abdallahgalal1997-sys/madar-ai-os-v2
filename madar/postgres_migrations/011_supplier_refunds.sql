CREATE TABLE supplier_refunds (
    company TEXT NOT NULL, id TEXT NOT NULL, supplier TEXT NOT NULL, actor TEXT NOT NULL,
    amount BIGINT NOT NULL CHECK(amount BETWEEN 1 AND 10000000000000),
    note TEXT NOT NULL CHECK(length(note)<=250),
    created TIMESTAMPTZ NOT NULL, source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,supplier) REFERENCES suppliers(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE INDEX supplier_refunds_supplier ON supplier_refunds(company,supplier);

ALTER TABLE journal DROP CONSTRAINT journal_accounts_by_kind;
ALTER TABLE journal ADD CONSTRAINT journal_accounts_by_kind CHECK (
       (kind='invoice' AND debit='AR' AND credit='SALES')
    OR (kind='receipt' AND debit IN ('CASH','REP_CUSTODY') AND credit='AR')
    OR (kind='sale_return' AND debit='SALES_RETURNS' AND credit='AR')
    OR (kind='customer_refund' AND debit='AR' AND credit='CASH')
    OR (kind='handover' AND debit='CASH' AND credit='REP_CUSTODY')
    OR (kind='expense' AND debit='OPERATING_EXPENSE' AND credit IN ('CASH','REP_CUSTODY'))
    OR (kind='supplier_invoice' AND debit='PURCHASES_CLEARING' AND credit='AP')
    OR (kind='supplier_payment' AND debit='AP' AND credit='CASH')
    OR (kind='supplier_return' AND debit='AP' AND credit='PURCHASES_CLEARING')
    OR (kind='supplier_refund' AND debit='CASH' AND credit='AP')
);

CREATE VIEW sales_supplier_cash_check WITH (security_invoker=true) AS
    WITH cash_documents AS (
        SELECT company,id,supplier,amount,'supplier_payment'::text AS kind FROM supplier_payments
        UNION ALL
        SELECT company,id,supplier,amount,'supplier_refund'::text FROM supplier_refunds
    ), posted AS (
        SELECT d.company,d.id,d.supplier,d.kind,d.amount,j.amount AS posted_amount,j.source_sequence,
               CASE WHEN d.kind='supplier_refund' THEN j.amount ELSE -j.amount END AS delta
        FROM cash_documents d JOIN journal j ON j.company=d.company AND j.kind=d.kind AND j.ref=d.id
    ), cash_positions AS (
        SELECT company,source_sequence,SUM(CASE WHEN debit='CASH' THEN amount ELSE -amount END) OVER (
            PARTITION BY company ORDER BY source_sequence ROWS UNBOUNDED PRECEDING) AS cash_after
        FROM journal WHERE debit='CASH' OR credit='CASH'
    ), supplier_movements AS (
        SELECT r.company,r.supplier,j.source_sequence,j.amount AS delta
        FROM supplier_invoices i JOIN supplier_receipts r ON r.company=i.company AND r.id=i.receipt
        JOIN journal j ON j.company=i.company AND j.kind='supplier_invoice' AND j.ref=i.receipt
        UNION ALL
        SELECT company,supplier,source_sequence,delta FROM posted
        UNION ALL
        SELECT t.company,t.supplier,j.source_sequence,-j.amount
        FROM sales_supplier_return_check t JOIN journal j
          ON j.company=t.company AND j.kind='supplier_return' AND j.ref=t.id WHERE t.state='billed'
    ), supplier_positions AS (
        SELECT company,supplier,source_sequence,SUM(delta) OVER (
            PARTITION BY company,supplier ORDER BY source_sequence ROWS UNBOUNDED PRECEDING) AS supplier_after
        FROM supplier_movements
    )
    SELECT p.company,p.id,p.supplier,p.kind,p.amount,p.posted_amount,
           c.cash_after-p.delta AS cash_before,c.cash_after,
           s.supplier_after-p.delta AS supplier_before,s.supplier_after
    FROM posted p JOIN cash_positions c ON c.company=p.company AND c.source_sequence=p.source_sequence
    JOIN supplier_positions s ON s.company=p.company AND s.supplier=p.supplier AND s.source_sequence=p.source_sequence;

CREATE OR REPLACE VIEW sales_supplier_payment_check WITH (security_invoker=true) AS
    SELECT company,id,supplier,amount,posted_amount,cash_before,cash_after,supplier_before,supplier_after
    FROM sales_supplier_cash_check WHERE kind='supplier_payment';

CREATE VIEW sales_supplier_refund_check WITH (security_invoker=true) AS
    SELECT company,id,supplier,amount,posted_amount,cash_before,cash_after,supplier_before,supplier_after
    FROM sales_supplier_cash_check WHERE kind='supplier_refund';

ALTER TABLE supplier_refunds ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON supplier_refunds USING (
    company = (SELECT b.company FROM tenant_bindings b
                WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                  AND b.company = pg_catalog.current_setting('madar.company', true))
);
REVOKE ALL ON supplier_refunds,sales_supplier_cash_check,sales_supplier_refund_check FROM PUBLIC;
DO $grants$
DECLARE
    login_name name;
    pilot_schema text := current_schema();
BEGIN
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT(company,id,supplier,amount,created) ON %I.supplier_refunds TO %I',
                       pilot_schema,login_name);
        EXECUTE format('GRANT SELECT ON %I.sales_supplier_cash_check,%I.sales_supplier_refund_check TO %I',
                       pilot_schema,pilot_schema,login_name);
    END LOOP;
END;
$grants$;
