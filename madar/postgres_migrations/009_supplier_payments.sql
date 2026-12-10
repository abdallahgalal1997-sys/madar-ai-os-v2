CREATE TABLE supplier_payments (
    company TEXT NOT NULL, id TEXT NOT NULL, supplier TEXT NOT NULL, actor TEXT NOT NULL,
    amount BIGINT NOT NULL CHECK(amount BETWEEN 1 AND 10000000000000),
    note TEXT NOT NULL CHECK(length(note)<=250),
    created TIMESTAMPTZ NOT NULL, source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,supplier) REFERENCES suppliers(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE INDEX supplier_payments_supplier ON supplier_payments(company,supplier);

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
);

CREATE VIEW sales_supplier_payment_check WITH (security_invoker=true) AS
    WITH cash_positions AS (
        SELECT company,source_sequence,SUM(CASE WHEN debit='CASH' THEN amount ELSE -amount END) OVER (
            PARTITION BY company ORDER BY source_sequence ROWS UNBOUNDED PRECEDING) AS cash_after
        FROM journal WHERE debit='CASH' OR credit='CASH'
    ), supplier_movements AS (
        SELECT r.company,r.supplier,j.source_sequence,j.amount AS delta
        FROM supplier_invoices i JOIN supplier_receipts r ON r.company=i.company AND r.id=i.receipt
        JOIN journal j ON j.company=i.company AND j.kind='supplier_invoice' AND j.ref=i.receipt
        UNION ALL
        SELECT p.company,p.supplier,j.source_sequence,-j.amount
        FROM supplier_payments p JOIN journal j ON j.company=p.company AND j.kind='supplier_payment' AND j.ref=p.id
    ), supplier_positions AS (
        SELECT company,supplier,source_sequence,SUM(delta) OVER (
            PARTITION BY company,supplier ORDER BY source_sequence ROWS UNBOUNDED PRECEDING) AS supplier_after
        FROM supplier_movements
    )
    SELECT p.company,p.id,p.supplier,p.amount,j.amount AS posted_amount,
           c.cash_after+j.amount AS cash_before,c.cash_after,
           s.supplier_after+j.amount AS supplier_before,s.supplier_after
    FROM supplier_payments p JOIN journal j ON j.company=p.company AND j.kind='supplier_payment' AND j.ref=p.id
    JOIN cash_positions c ON c.company=j.company AND c.source_sequence=j.source_sequence
    JOIN supplier_positions s ON s.company=p.company AND s.supplier=p.supplier AND s.source_sequence=j.source_sequence;

ALTER TABLE supplier_payments ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON supplier_payments USING (
    company = (SELECT b.company FROM tenant_bindings b
                WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                  AND b.company = pg_catalog.current_setting('madar.company', true))
);
REVOKE ALL ON supplier_payments,sales_supplier_payment_check FROM PUBLIC;
DO $grants$
DECLARE
    login_name name;
    pilot_schema text := current_schema();
BEGIN
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT(company,id,supplier,amount,created) ON %I.supplier_payments TO %I',
                       pilot_schema, login_name);
        EXECUTE format('GRANT SELECT ON %I.sales_supplier_payment_check TO %I', pilot_schema, login_name);
    END LOOP;
END;
$grants$;
