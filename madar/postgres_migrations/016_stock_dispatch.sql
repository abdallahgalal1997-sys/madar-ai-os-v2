CREATE TABLE stock_dispatches (
    company TEXT NOT NULL, transfer TEXT NOT NULL,
    PRIMARY KEY(company,transfer),
    FOREIGN KEY(company,transfer) REFERENCES stock_transfers(company,id)
);
CREATE TABLE stock_dispatch_movements (
    company TEXT NOT NULL, id TEXT NOT NULL, transfer TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('receive','recover')),
    qty BIGINT NOT NULL CHECK(qty BETWEEN 1 AND 1000000000),
    actor TEXT NOT NULL, note TEXT NOT NULL CHECK(length(note)<=250 AND (kind='receive' OR length(btrim(note))>0)),
    created TIMESTAMPTZ NOT NULL, source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,transfer) REFERENCES stock_dispatches(company,transfer),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE INDEX stock_dispatch_movements_transfer ON stock_dispatch_movements(company,transfer,kind);

CREATE TABLE stock_dispatch_incidents (
    company TEXT NOT NULL, id TEXT NOT NULL, transfer TEXT NOT NULL,
    qty BIGINT NOT NULL CHECK(qty BETWEEN 1 AND 1000000000),
    reason TEXT NOT NULL CHECK(length(btrim(reason)) BETWEEN 1 AND 250),
    reporter TEXT NOT NULL, created TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending','approved','dismissed')),
    settled_qty BIGINT NOT NULL CHECK(settled_qty BETWEEN 0 AND qty),
    review_reason TEXT CHECK(length(btrim(review_reason)) BETWEEN 1 AND 250), reviewer TEXT, reviewed_at TIMESTAMPTZ,
    source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,transfer) REFERENCES stock_dispatches(company,transfer),
    FOREIGN KEY(company,reporter) REFERENCES members(company,user_id),
    FOREIGN KEY(company,reviewer) REFERENCES members(company,user_id),
    CHECK((status='approved' AND settled_qty>0) OR (status<>'approved' AND settled_qty=0)),
    CHECK((status='pending' AND reviewer IS NULL AND review_reason IS NULL AND reviewed_at IS NULL)
       OR (status<>'pending' AND reviewer IS NOT NULL AND review_reason IS NOT NULL AND reviewed_at IS NOT NULL
           AND reviewed_at>=created))
);
CREATE UNIQUE INDEX stock_dispatch_incident_pending ON stock_dispatch_incidents(company,transfer) WHERE status='pending';
CREATE INDEX stock_dispatch_incident_history ON stock_dispatch_incidents(company,transfer,status);

CREATE TABLE stock_dispatch_overdue_alerts (
    company TEXT NOT NULL, transfer TEXT NOT NULL,
    schedule_revision BIGINT NOT NULL CHECK(schedule_revision>=0), event_id BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,transfer,schedule_revision),
    FOREIGN KEY(company,transfer) REFERENCES stock_dispatches(company,transfer),
    FOREIGN KEY(company,event_id) REFERENCES audit(company,id)
);

CREATE VIEW sales_dispatch_progress WITH (security_invoker=true) AS
    WITH movements AS (
        SELECT company,transfer,SUM(qty) FILTER (WHERE kind='receive') AS received,
               SUM(qty) FILTER (WHERE kind='recover') AS recovered
        FROM stock_dispatch_movements GROUP BY company,transfer
    ), losses AS (
        SELECT company,transfer,SUM(settled_qty) AS lost
        FROM stock_dispatch_incidents WHERE status='approved' GROUP BY company,transfer
    )
    SELECT t.company,t.id,t.rep,t.product,t.qty,
           COALESCE(m.received,0) AS received,COALESCE(m.recovered,0) AS recovered,COALESCE(l.lost,0) AS lost,
           t.qty-COALESCE(m.received,0)-COALESCE(m.recovered,0)-COALESCE(l.lost,0) AS remaining
    FROM stock_dispatches d JOIN stock_transfers t ON t.company=d.company AND t.id=d.transfer
    LEFT JOIN movements m ON m.company=d.company AND m.transfer=d.transfer
    LEFT JOIN losses l ON l.company=d.company AND l.transfer=d.transfer;

CREATE VIEW sales_stock_transit_check WITH (security_invoker=true) AS
    SELECT company,product,SUM(remaining) AS qty
    FROM sales_dispatch_progress WHERE remaining>0 GROUP BY company,product;

CREATE OR REPLACE VIEW sales_stock_custody_check WITH (security_invoker=true) AS
    WITH changes AS (
        SELECT t.company,t.product,t.rep,CASE WHEN t.direction='issue' THEN t.qty ELSE -t.qty END AS qty
        FROM stock_transfers t LEFT JOIN stock_dispatches d ON d.company=t.company AND d.transfer=t.id
        WHERE t.status='posted' AND d.transfer IS NULL
        UNION ALL
        SELECT t.company,t.product,t.rep,m.qty
        FROM stock_dispatch_movements m JOIN stock_transfers t ON t.company=m.company AND t.id=m.transfer
        WHERE m.kind='receive'
    )
    SELECT company,product,rep,SUM(qty) AS stock,0::bigint AS reserved FROM changes GROUP BY company,product,rep;

CREATE OR REPLACE VIEW sales_main_stock_check WITH (security_invoker=true) AS
    WITH custody AS (
        SELECT company,product,SUM(stock) AS stock,SUM(reserved) AS reserved
        FROM sales_stock_custody_check GROUP BY company,product
    )
    SELECT s.company,s.id,s.stock-COALESCE(c.stock,0)-COALESCE(t.qty,0) AS stock,
           s.reserved-COALESCE(c.reserved,0) AS reserved
    FROM sales_stock_check s LEFT JOIN custody c ON c.company=s.company AND c.product=s.id
    LEFT JOIN sales_stock_transit_check t ON t.company=s.company AND t.product=s.id;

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
    ), lost AS (
        SELECT company,product,SUM(lost) AS qty FROM sales_dispatch_progress GROUP BY company,product
    ), pending AS (
        SELECT company,product,SUM(qty) AS qty FROM orders
        WHERE status='waiting' AND stage IN ('preparing','ready','shipped') GROUP BY company,product
    )
    SELECT p.company,p.id,o.quantity+COALESCE(s.qty,0)+COALESCE(t.qty,0)+COALESCE(v.qty,0)+COALESCE(a.qty,0)-COALESCE(l.qty,0) AS stock,
           COALESCE(r.qty,0) AS reserved
    FROM products p JOIN inventory_openings o ON o.company=p.company AND o.product=p.id
    LEFT JOIN sold s ON s.company=p.company AND s.product=p.id
    LEFT JOIN returned t ON t.company=p.company AND t.product=p.id
    LEFT JOIN purchased v ON v.company=p.company AND v.product=p.id
    LEFT JOIN adjustments a ON a.company=p.company AND a.product=p.id
    LEFT JOIN lost l ON l.company=p.company AND l.product=p.id
    LEFT JOIN pending r ON r.company=p.company AND r.product=p.id;

DO $policies$
DECLARE
    pilot_schema text := current_schema();
    table_name text;
    login_name name;
BEGIN
    FOREACH table_name IN ARRAY ARRAY['stock_dispatches','stock_dispatch_movements','stock_dispatch_incidents','stock_dispatch_overdue_alerts']
    LOOP
        EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',pilot_schema,table_name);
        EXECUTE format('CREATE POLICY tenant_scope ON %I.%I USING (company = (
            SELECT b.company FROM %I.tenant_bindings b
            WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
              AND b.company=pg_catalog.current_setting(%L,true)))',
            pilot_schema,table_name,pilot_schema,'madar.company');
        EXECUTE format('REVOKE ALL ON %I.%I FROM PUBLIC',pilot_schema,table_name);
    END LOOP;
    REVOKE ALL ON sales_dispatch_progress,sales_stock_transit_check FROM PUBLIC;
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT ON %I.stock_dispatches,%I.stock_dispatch_overdue_alerts,
                       %I.sales_dispatch_progress,%I.sales_stock_transit_check TO %I',
                       pilot_schema,pilot_schema,pilot_schema,pilot_schema,login_name);
        EXECUTE format('GRANT SELECT(company,id,transfer,kind,qty) ON %I.stock_dispatch_movements TO %I',
                       pilot_schema,login_name);
        EXECUTE format('GRANT SELECT(company,id,transfer,qty,status,settled_qty) ON %I.stock_dispatch_incidents TO %I',
                       pilot_schema,login_name);
    END LOOP;
END;
$policies$;
