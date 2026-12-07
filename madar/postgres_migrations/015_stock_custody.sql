CREATE TABLE stock_custody (
    company TEXT NOT NULL, product TEXT NOT NULL, rep TEXT NOT NULL,
    stock BIGINT NOT NULL CHECK(stock>=0), reserved BIGINT NOT NULL CHECK(reserved=0),
    PRIMARY KEY(company,product,rep),
    FOREIGN KEY(company,product) REFERENCES products(company,id),
    FOREIGN KEY(company,rep) REFERENCES members(company,user_id)
);
CREATE INDEX stock_custody_rep ON stock_custody(company,rep,product);

CREATE TABLE stock_transfer_settings (
    company TEXT PRIMARY KEY REFERENCES companies(id), approval INTEGER NOT NULL CHECK(approval IN (0,1))
);

CREATE TABLE stock_transfers (
    company TEXT NOT NULL, id TEXT NOT NULL, product TEXT NOT NULL, rep TEXT NOT NULL,
    direction TEXT NOT NULL CHECK(direction IN ('issue','return')),
    qty BIGINT NOT NULL CHECK(qty BETWEEN 1 AND 1000000000),
    status TEXT NOT NULL CHECK(status IN ('pending','posted','rejected')),
    actor TEXT NOT NULL, reviewer TEXT, created TIMESTAMPTZ NOT NULL, reviewed_at TIMESTAMPTZ,
    expected_on DATE, schedule_revision BIGINT NOT NULL CHECK(schedule_revision>=0),
    source_sequence BIGINT NOT NULL UNIQUE,
    CHECK((status='pending' AND reviewer IS NULL AND reviewed_at IS NULL)
        OR (status<>'pending' AND reviewer IS NOT NULL AND reviewed_at>=created AND reviewed_at IS NOT NULL)),
    CHECK(direction='issue' OR (expected_on IS NULL AND schedule_revision=0)),
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,product) REFERENCES products(company,id),
    FOREIGN KEY(company,rep) REFERENCES members(company,user_id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id),
    FOREIGN KEY(company,reviewer) REFERENCES members(company,user_id)
);
CREATE INDEX stock_transfers_product ON stock_transfers(company,product,status,rep);

CREATE VIEW sales_stock_custody_check WITH (security_invoker=true) AS
    SELECT company,product,rep,
           SUM(CASE WHEN direction='issue' THEN qty ELSE -qty END) AS stock,
           0::bigint AS reserved
    FROM stock_transfers WHERE status='posted'
    GROUP BY company,product,rep;

CREATE VIEW sales_main_stock_check WITH (security_invoker=true) AS
    WITH custody AS (
        SELECT company,product,SUM(stock) AS stock,SUM(reserved) AS reserved
        FROM sales_stock_custody_check GROUP BY company,product
    )
    SELECT s.company,s.id,s.stock-COALESCE(c.stock,0) AS stock,s.reserved-COALESCE(c.reserved,0) AS reserved
    FROM sales_stock_check s LEFT JOIN custody c ON c.company=s.company AND c.product=s.id;

DO $policies$
DECLARE
    pilot_schema text := current_schema();
    table_name text;
    login_name name;
BEGIN
    FOREACH table_name IN ARRAY ARRAY['stock_custody','stock_transfer_settings','stock_transfers']
    LOOP
        EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',pilot_schema,table_name);
        EXECUTE format('CREATE POLICY tenant_scope ON %I.%I USING (company = (
            SELECT b.company FROM %I.tenant_bindings b
            WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
              AND b.company=pg_catalog.current_setting(%L,true)))',
            pilot_schema,table_name,pilot_schema,'madar.company');
        EXECUTE format('REVOKE ALL ON %I.%I FROM PUBLIC',pilot_schema,table_name);
    END LOOP;
    REVOKE ALL ON sales_stock_custody_check,sales_main_stock_check FROM PUBLIC;
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT ON %I.stock_custody,%I.stock_transfer_settings,
                       %I.sales_stock_custody_check,%I.sales_main_stock_check TO %I',
                       pilot_schema,pilot_schema,pilot_schema,pilot_schema,login_name);
        EXECUTE format('GRANT SELECT(company,id,product,rep,direction,qty,status,expected_on,schedule_revision)
                        ON %I.stock_transfers TO %I',pilot_schema,login_name);
    END LOOP;
END;
$policies$;
