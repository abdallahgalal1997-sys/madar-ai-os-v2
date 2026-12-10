CREATE TABLE customer_refunds (
    company TEXT NOT NULL, id TEXT NOT NULL, customer TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES users(id),
    amount BIGINT NOT NULL CHECK (amount BETWEEN 1 AND 10000000000000),
    reason TEXT NOT NULL CHECK (length(btrim(reason)) BETWEEN 1 AND 250),
    created TIMESTAMPTZ NOT NULL, source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id)
);
CREATE INDEX customer_refunds_customer ON customer_refunds(company,customer);

ALTER TABLE journal DROP CONSTRAINT journal_accounts_by_kind;
ALTER TABLE journal ADD CONSTRAINT journal_accounts_by_kind CHECK (
       (kind='invoice' AND debit='AR' AND credit='SALES')
    OR (kind='receipt' AND debit='CASH' AND credit='AR')
    OR (kind='sale_return' AND debit='SALES_RETURNS' AND credit='AR')
    OR (kind='customer_refund' AND debit='AR' AND credit='CASH')
);

CREATE OR REPLACE VIEW sales_account_entries WITH (security_invoker=true) AS
    SELECT j.company,o.customer,j.source_sequence,j.ref,j.kind,j.amount AS debit,0::BIGINT AS credit,
           COALESCE(j.posted_at,(SELECT MIN(a.created) FROM audit a WHERE a.company=j.company
                     AND a.action='invoice.posted' AND a.subject=j.ref)) AS posted_at
    FROM journal j JOIN orders o ON o.company=j.company AND o.id=j.ref WHERE j.kind='invoice'
    UNION ALL
    SELECT j.company,r.customer,j.source_sequence,j.ref,j.kind,0::BIGINT,j.amount,COALESCE(j.posted_at,r.created)
    FROM journal j JOIN receipts r ON r.company=j.company AND r.id=j.ref WHERE j.kind='receipt'
    UNION ALL
    SELECT j.company,o.customer,j.source_sequence,j.ref,j.kind,0::BIGINT,j.amount,COALESCE(j.posted_at,r.received_at)
    FROM journal j JOIN sales_returns r ON r.company=j.company AND r.id=j.ref
    JOIN orders o ON o.company=r.company AND o.id=r.order_id WHERE j.kind='sale_return'
    UNION ALL
    SELECT j.company,r.customer,j.source_sequence,j.ref,j.kind,j.amount,0::BIGINT,COALESCE(j.posted_at,r.created)
    FROM journal j JOIN customer_refunds r ON r.company=j.company AND r.id=j.ref WHERE j.kind='customer_refund';

CREATE VIEW sales_refund_check WITH (security_invoker=true) AS
    WITH cash_positions AS (
        SELECT company,source_sequence,SUM(CASE WHEN debit='CASH' THEN amount ELSE -amount END) OVER (
            PARTITION BY company ORDER BY source_sequence ROWS UNBOUNDED PRECEDING) AS cash_after
        FROM journal WHERE debit='CASH' OR credit='CASH'
    ), customer_positions AS (
        SELECT company,customer,source_sequence,SUM(debit-credit) OVER (
            PARTITION BY company,customer ORDER BY source_sequence ROWS UNBOUNDED PRECEDING) AS customer_after
        FROM sales_account_entries
    )
    SELECT r.company,r.id,r.customer,r.amount,j.amount AS journal_amount,
           c.cash_after+j.amount AS cash_before,c.cash_after,
           a.customer_after-j.amount AS customer_before,a.customer_after
    FROM customer_refunds r JOIN journal j ON j.company=r.company AND j.kind='customer_refund' AND j.ref=r.id
    JOIN cash_positions c ON c.company=j.company AND c.source_sequence=j.source_sequence
    JOIN customer_positions a ON a.company=r.company AND a.customer=r.customer AND a.source_sequence=j.source_sequence;

ALTER TABLE customer_refunds ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON customer_refunds USING (
    company = (SELECT b.company FROM tenant_bindings b
                WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                  AND b.company = pg_catalog.current_setting('madar.company', true))
);

REVOKE ALL ON customer_refunds, sales_refund_check FROM PUBLIC;
DO $grants$
DECLARE
    login_name name;
    pilot_schema text := current_schema();
BEGIN
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT (company,id,customer,amount,created) ON %I.customer_refunds TO %I',
                       pilot_schema, login_name);
        EXECUTE format('GRANT SELECT ON %I.sales_refund_check TO %I', pilot_schema, login_name);
    END LOOP;
END;
$grants$;
