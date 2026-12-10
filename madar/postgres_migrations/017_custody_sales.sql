ALTER TABLE orders DROP CONSTRAINT orders_stock_rep_check,
    ADD FOREIGN KEY(company,stock_rep) REFERENCES members(company,user_id);
ALTER TABLE sales_returns DROP CONSTRAINT sales_returns_stock_rep_check,
    DROP CONSTRAINT sales_returns_status_check,
    ALTER COLUMN received_at DROP NOT NULL, ALTER COLUMN sellable_qty DROP NOT NULL,
    ADD FOREIGN KEY(company,stock_rep) REFERENCES members(company,user_id),
    ADD CHECK(status IN ('pending','approved','rejected','received')),
    ADD CHECK((status='received' AND received_at IS NOT NULL AND sellable_qty IS NOT NULL)
        OR (status<>'received' AND received_at IS NULL AND sellable_qty IS NULL AND stock_rep IS NULL));
ALTER TABLE inventory_counts DROP CONSTRAINT inventory_counts_stock_rep_check,
    ADD FOREIGN KEY(company,stock_rep) REFERENCES members(company,user_id);
ALTER TABLE stock_custody DROP CONSTRAINT stock_custody_reserved_check,
    ADD CHECK(reserved BETWEEN 0 AND stock);

CREATE OR REPLACE VIEW sales_return_check WITH (security_invoker=true) AS
    SELECT r.company,r.id,r.order_id,o.customer,o.product,r.qty,r.sellable_qty,
           r.qty-r.sellable_qty AS damaged_qty,r.amount,j.amount AS journal_amount,r.status,r.stock_rep
    FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
    LEFT JOIN journal j ON j.company=r.company AND j.kind='sale_return' AND j.ref=r.id;

CREATE OR REPLACE VIEW sales_stock_custody_check WITH (security_invoker=true) AS
    WITH changes AS (
        SELECT t.company,t.product,t.rep,CASE WHEN t.direction='issue' THEN t.qty ELSE -t.qty END AS qty
        FROM stock_transfers t LEFT JOIN stock_dispatches d ON d.company=t.company AND d.transfer=t.id
        WHERE t.status='posted' AND d.transfer IS NULL
        UNION ALL
        SELECT t.company,t.product,t.rep,m.qty
        FROM stock_dispatch_movements m JOIN stock_transfers t ON t.company=m.company AND t.id=m.transfer
        WHERE m.kind='receive'
        UNION ALL
        SELECT o.company,o.product,o.stock_rep,m.qty FROM orders o
        JOIN moves m ON m.company=o.company AND m.order_id=o.id WHERE o.stock_rep IS NOT NULL
        UNION ALL
        SELECT o.company,o.product,r.stock_rep,r.sellable_qty FROM sales_returns r
        JOIN orders o ON o.company=r.company AND o.id=r.order_id
        WHERE r.status='received' AND r.stock_rep IS NOT NULL AND r.sellable_qty>0
        UNION ALL
        SELECT c.company,c.product,c.stock_rep,c.counted-c.expected FROM inventory_counts c
        JOIN inventory_count_reviews r ON r.company=c.company AND r.count_id=c.id
        WHERE c.stock_rep IS NOT NULL AND r.decision='adjust'
    ), custody AS (
        SELECT company,product,rep,SUM(qty) AS stock FROM changes GROUP BY company,product,rep
    ), pending AS (
        SELECT company,product,stock_rep,SUM(qty) AS reserved FROM orders
        WHERE status='waiting' AND stage IN ('preparing','ready','shipped') AND stock_rep IS NOT NULL
        GROUP BY company,product,stock_rep
    )
    SELECT c.company,c.product,c.rep,c.stock,COALESCE(p.reserved,0)::bigint AS reserved
    FROM custody c LEFT JOIN pending p ON p.company=c.company AND p.product=c.product AND p.stock_rep=c.rep;

-- The existing sales_main_stock_check subtracts the reconstructed custody position and transit from company totals.
DO $grants$
DECLARE
    pilot_schema text := current_schema();
    login_name name;
BEGIN
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT(stock_rep) ON %I.inventory_counts TO %I',pilot_schema,login_name);
    END LOOP;
END;
$grants$;
