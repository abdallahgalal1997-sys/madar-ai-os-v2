CREATE TABLE product_categories (
    company TEXT NOT NULL REFERENCES companies(id),
    id TEXT NOT NULL,
    name TEXT NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 100),
    PRIMARY KEY(company,id)
);
-- SQLite NOCASE folds ASCII letters only. Preserve the display spelling.
CREATE UNIQUE INDEX product_categories_company_name ON product_categories
    (company, (translate(name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz') COLLATE "C"));

CREATE TABLE product_settings (
    company TEXT NOT NULL,
    product TEXT NOT NULL,
    category TEXT,
    active INTEGER NOT NULL CHECK (active IN (0,1)),
    revision BIGINT NOT NULL CHECK (revision>0),
    PRIMARY KEY(company,product),
    FOREIGN KEY(company,product) REFERENCES products(company,id),
    FOREIGN KEY(company,category) REFERENCES product_categories(company,id)
);
CREATE INDEX product_settings_category ON product_settings(company,category);

CREATE VIEW sales_product_catalog WITH (security_invoker=true) AS
    SELECT p.company,p.id,p.name,p.price,p.stock,p.reserved,
           p.stock-p.reserved-COALESCE(t.qty,0) AS available,
           COALESCE(t.qty,0) AS in_transit,COALESCE(d.qty,0) AS damaged,
           s.category,COALESCE(s.active,1) AS active,COALESCE(s.revision,0) AS revision
    FROM products p
    LEFT JOIN product_settings s ON s.company=p.company AND s.product=p.id
    LEFT JOIN sales_stock_transit_check t ON t.company=p.company AND t.product=p.id
    LEFT JOIN (
        SELECT company,product,SUM(damaged_qty) AS qty
        FROM sales_return_check WHERE status='received' GROUP BY company,product
    ) d ON d.company=p.company AND d.product=p.id;

DO $catalog$
DECLARE
    pilot_schema text := current_schema();
    relation text;
    login_name name;
BEGIN
    FOREACH relation IN ARRAY ARRAY['product_categories','product_settings']
    LOOP
        EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',pilot_schema,relation);
        EXECUTE format($policy$
            CREATE POLICY tenant_scope ON %I.%I USING (
                company = (SELECT b.company FROM %I.tenant_bindings b
                           WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                             AND b.company = pg_catalog.current_setting('madar.company', true))
            )
        $policy$,pilot_schema,relation,pilot_schema);
    END LOOP;
    REVOKE ALL ON product_categories,product_settings,sales_product_catalog FROM PUBLIC;
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT ON %I.product_categories,%I.product_settings,%I.sales_product_catalog TO %I',
                       pilot_schema,pilot_schema,pilot_schema,login_name);
    END LOOP;
END;
$catalog$;
