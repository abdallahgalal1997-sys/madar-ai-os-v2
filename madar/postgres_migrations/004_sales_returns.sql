CREATE TABLE sales_returns (
    company TEXT NOT NULL, id TEXT NOT NULL, order_id TEXT NOT NULL,
    actor TEXT NOT NULL REFERENCES users(id),
    qty BIGINT NOT NULL CHECK (qty>0), amount BIGINT NOT NULL CHECK (amount>0),
    status TEXT NOT NULL CHECK (status='received'),
    created TIMESTAMPTZ NOT NULL, received_at TIMESTAMPTZ NOT NULL,
    sellable_qty BIGINT NOT NULL CHECK (sellable_qty BETWEEN 0 AND qty),
    stock_rep TEXT CHECK (stock_rep IS NULL), source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,order_id) REFERENCES orders(company,id)
);
CREATE INDEX sales_returns_order ON sales_returns(company,order_id);

ALTER TABLE journal DROP CONSTRAINT journal_kind_check, DROP CONSTRAINT journal_check;
ALTER TABLE journal ADD CONSTRAINT journal_accounts_by_kind CHECK (
       (kind='invoice' AND debit='AR' AND credit='SALES')
    OR (kind='receipt' AND debit='CASH' AND credit='AR')
    OR (kind='sale_return' AND debit='SALES_RETURNS' AND credit='AR')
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
    SELECT j.company,o.customer,j.source_sequence,j.ref,j.kind,0::BIGINT,j.amount,
           COALESCE(j.posted_at,r.received_at)
    FROM journal j JOIN sales_returns r ON r.company=j.company AND r.id=j.ref
    JOIN orders o ON o.company=r.company AND o.id=r.order_id WHERE j.kind='sale_return';

CREATE OR REPLACE VIEW sales_stock_check WITH (security_invoker=true) AS
    WITH sold AS (
        SELECT o.company,o.product,SUM(m.qty) AS qty
        FROM moves m JOIN orders o ON o.company=m.company AND o.id=m.order_id GROUP BY o.company,o.product
    ), returned AS (
        SELECT o.company,o.product,SUM(r.sellable_qty) AS qty
        FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id GROUP BY o.company,o.product
    ), pending AS (
        SELECT company,product,SUM(qty) AS qty FROM orders
        WHERE status='waiting' AND stage IN ('preparing','ready','shipped') GROUP BY company,product
    )
    SELECT p.company,p.id,o.quantity+COALESCE(s.qty,0)+COALESCE(t.qty,0) AS stock,
           COALESCE(r.qty,0) AS reserved
    FROM products p JOIN inventory_openings o ON o.company=p.company AND o.product=p.id
    LEFT JOIN sold s ON s.company=p.company AND s.product=p.id
    LEFT JOIN returned t ON t.company=p.company AND t.product=p.id
    LEFT JOIN pending r ON r.company=p.company AND r.product=p.id;

CREATE VIEW sales_return_check WITH (security_invoker=true) AS
    SELECT r.company,r.id,r.order_id,o.customer,o.product,r.qty,r.sellable_qty,
           r.qty-r.sellable_qty AS damaged_qty,r.amount,j.amount AS journal_amount
    FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
    JOIN journal j ON j.company=r.company AND j.kind='sale_return' AND j.ref=r.id;

ALTER TABLE sales_returns ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON sales_returns USING (
    company = (SELECT b.company FROM tenant_bindings b
                WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                  AND b.company = pg_catalog.current_setting('madar.company', true))
);

REVOKE ALL ON sales_returns, sales_return_check FROM PUBLIC;
DO $grants$
DECLARE
    login_name name;
    pilot_schema text := current_schema();
BEGIN
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT ON %I.sales_returns, %I.sales_return_check TO %I',
                       pilot_schema, pilot_schema, login_name);
    END LOOP;
END;
$grants$;
