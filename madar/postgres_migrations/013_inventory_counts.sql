CREATE TABLE inventory_counts (
    company TEXT NOT NULL, id TEXT NOT NULL, product TEXT NOT NULL, actor TEXT NOT NULL,
    expected BIGINT NOT NULL CHECK(expected>=0),
    counted BIGINT NOT NULL CHECK(counted BETWEEN 0 AND 1000000000),
    movement_revision BIGINT NOT NULL CHECK(movement_revision>=0),
    note TEXT NOT NULL CHECK(length(note)<=250),
    created TIMESTAMPTZ NOT NULL, stock_rep TEXT CHECK(stock_rep IS NULL),
    source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,product) REFERENCES products(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE INDEX inventory_counts_product ON inventory_counts(company,product);

CREATE TABLE inventory_count_reviews (
    company TEXT NOT NULL, count_id TEXT NOT NULL, reviewer TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('adjust','close')),
    reason TEXT NOT NULL CHECK(length(btrim(reason)) BETWEEN 1 AND 250),
    created TIMESTAMPTZ NOT NULL, source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,count_id),
    FOREIGN KEY(company,count_id) REFERENCES inventory_counts(company,id),
    FOREIGN KEY(company,reviewer) REFERENCES members(company,user_id)
);

CREATE VIEW sales_inventory_count_check WITH (security_invoker=true) AS
    SELECT c.company,c.id,c.product,c.expected,c.counted,c.movement_revision,
           c.counted-c.expected AS difference,r.decision,
           CASE WHEN r.decision='adjust' THEN c.counted-c.expected ELSE 0 END AS adjustment,
           CASE WHEN r.decision='adjust' THEN 'adjusted'
                WHEN r.decision='close' THEN 'closed'
                WHEN c.counted=c.expected THEN 'matched' ELSE 'pending' END AS status
    FROM inventory_counts c LEFT JOIN inventory_count_reviews r ON r.company=c.company AND r.count_id=c.id;

CREATE OR REPLACE VIEW sales_stock_check WITH (security_invoker=true) AS
    WITH sold AS (
        SELECT o.company,o.product,SUM(m.qty) AS qty
        FROM moves m JOIN orders o ON o.company=m.company AND o.id=m.order_id GROUP BY o.company,o.product
    ), returned AS (
        SELECT o.company,o.product,SUM(r.sellable_qty) AS qty
        FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id GROUP BY o.company,o.product
    ), purchased AS (
        SELECT company,product,SUM(remaining_qty) AS qty FROM sales_purchase_receipt_check GROUP BY company,product
    ), adjustments AS (
        SELECT company,product,SUM(adjustment) AS qty FROM sales_inventory_count_check GROUP BY company,product
    ), pending AS (
        SELECT company,product,SUM(qty) AS qty FROM orders
        WHERE status='waiting' AND stage IN ('preparing','ready','shipped') GROUP BY company,product
    )
    SELECT p.company,p.id,o.quantity+COALESCE(s.qty,0)+COALESCE(t.qty,0)+COALESCE(v.qty,0)+COALESCE(a.qty,0) AS stock,
           COALESCE(r.qty,0) AS reserved
    FROM products p JOIN inventory_openings o ON o.company=p.company AND o.product=p.id
    LEFT JOIN sold s ON s.company=p.company AND s.product=p.id
    LEFT JOIN returned t ON t.company=p.company AND t.product=p.id
    LEFT JOIN purchased v ON v.company=p.company AND v.product=p.id
    LEFT JOIN adjustments a ON a.company=p.company AND a.product=p.id
    LEFT JOIN pending r ON r.company=p.company AND r.product=p.id;

DO $policies$
DECLARE
    pilot_schema text := current_schema();
    table_name text;
    login_name name;
BEGIN
    FOREACH table_name IN ARRAY ARRAY['inventory_counts','inventory_count_reviews']
    LOOP
        EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',pilot_schema,table_name);
        EXECUTE format('CREATE POLICY tenant_scope ON %I.%I USING (company = (
            SELECT b.company FROM %I.tenant_bindings b
            WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
              AND b.company=pg_catalog.current_setting(%L,true)))',
            pilot_schema,table_name,pilot_schema,'madar.company');
        EXECUTE format('REVOKE ALL ON %I.%I FROM PUBLIC',pilot_schema,table_name);
    END LOOP;
    REVOKE ALL ON sales_inventory_count_check FROM PUBLIC;
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT(company,id,product,expected,counted,movement_revision)
                       ON %I.inventory_counts TO %I',pilot_schema,login_name);
        EXECUTE format('GRANT SELECT(company,count_id,decision)
                       ON %I.inventory_count_reviews TO %I',pilot_schema,login_name);
        EXECUTE format('GRANT SELECT ON %I.sales_inventory_count_check TO %I',pilot_schema,login_name);
    END LOOP;
END;
$policies$;
