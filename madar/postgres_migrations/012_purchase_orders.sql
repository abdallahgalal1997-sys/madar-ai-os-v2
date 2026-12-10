CREATE TABLE purchase_orders (
    company TEXT NOT NULL, id TEXT NOT NULL, supplier TEXT NOT NULL, product TEXT NOT NULL, actor TEXT NOT NULL,
    qty BIGINT NOT NULL CHECK(qty>0),
    note TEXT NOT NULL CHECK(length(note)<=250),
    created TIMESTAMPTZ NOT NULL, cancelled_at TIMESTAMPTZ,
    cancel_reason TEXT CHECK(cancel_reason IS NULL OR length(btrim(cancel_reason)) BETWEEN 1 AND 250),
    expected_on DATE, schedule_revision BIGINT NOT NULL CHECK(schedule_revision>=0),
    source_sequence BIGINT NOT NULL UNIQUE,
    CHECK((cancelled_at IS NULL) = (cancel_reason IS NULL)),
    CHECK(cancelled_at IS NULL OR cancelled_at>=created),
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,supplier) REFERENCES suppliers(company,id),
    FOREIGN KEY(company,product) REFERENCES products(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE TABLE purchase_order_receipts (
    company TEXT NOT NULL, purchase_order TEXT NOT NULL, receipt TEXT NOT NULL,
    PRIMARY KEY(company,receipt),
    FOREIGN KEY(company,purchase_order) REFERENCES purchase_orders(company,id),
    FOREIGN KEY(company,receipt) REFERENCES supplier_receipts(company,id)
);
CREATE INDEX purchase_order_receipts_order ON purchase_order_receipts(company,purchase_order);

CREATE TABLE purchase_documents (
    company TEXT NOT NULL, id TEXT NOT NULL, supplier TEXT NOT NULL, actor TEXT NOT NULL,
    note TEXT NOT NULL CHECK(length(note)<=250), created TIMESTAMPTZ NOT NULL,
    expected_on DATE, schedule_revision BIGINT NOT NULL CHECK(schedule_revision>=0),
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,supplier) REFERENCES suppliers(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE TABLE purchase_document_lines (
    company TEXT NOT NULL, document TEXT NOT NULL, order_id TEXT NOT NULL,
    line_no BIGINT NOT NULL CHECK(line_no>0),
    PRIMARY KEY(company,order_id),
    UNIQUE(company,document,line_no),
    FOREIGN KEY(company,document) REFERENCES purchase_documents(company,id),
    FOREIGN KEY(company,order_id) REFERENCES purchase_orders(company,id)
);

CREATE VIEW sales_purchase_order_check WITH (security_invoker=true) AS
    WITH receipts AS (
        SELECT l.company,l.purchase_order,SUM(r.qty) AS received,
               array_agg(l.receipt ORDER BY l.receipt COLLATE "C") AS receipts
        FROM purchase_order_receipts l JOIN supplier_receipts r ON r.company=l.company AND r.id=l.receipt
        GROUP BY l.company,l.purchase_order
    )
    SELECT o.company,o.id,o.supplier,o.product,o.qty,COALESCE(r.received,0) AS received,
           o.qty-COALESCE(r.received,0) AS remaining,
           COALESCE(r.receipts,ARRAY[]::text[]) AS receipts,
           l.document,l.line_no,o.expected_on,o.schedule_revision,
           CASE WHEN o.cancelled_at IS NOT NULL THEN 'cancelled'
                WHEN o.qty=r.received THEN 'complete' ELSE 'open' END AS status
    FROM purchase_orders o
    LEFT JOIN receipts r ON r.company=o.company AND r.purchase_order=o.id
    LEFT JOIN purchase_document_lines l ON l.company=o.company AND l.order_id=o.id;

CREATE VIEW sales_purchase_document_check WITH (security_invoker=true) AS
    SELECT d.company,d.id,d.supplier,d.expected_on,d.schedule_revision,
           array_agg(o.id ORDER BY o.line_no) AS lines,
           CASE WHEN bool_or(o.status='open') THEN 'open'
                WHEN bool_and(o.status='complete') THEN 'complete'
                WHEN bool_or(o.received>0) THEN 'closed_partial' ELSE 'cancelled' END AS status
    FROM purchase_documents d JOIN sales_purchase_order_check o ON o.company=d.company AND o.document=d.id
    GROUP BY d.company,d.id,d.supplier,d.expected_on,d.schedule_revision;

DO $policies$
DECLARE
    pilot_schema text := current_schema();
    table_name text;
    login_name name;
BEGIN
    FOREACH table_name IN ARRAY ARRAY['purchase_orders','purchase_order_receipts','purchase_documents','purchase_document_lines']
    LOOP
        EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',pilot_schema,table_name);
        EXECUTE format('CREATE POLICY tenant_scope ON %I.%I USING (company = (
            SELECT b.company FROM %I.tenant_bindings b
            WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
              AND b.company=pg_catalog.current_setting(%L,true)))',
            pilot_schema,table_name,pilot_schema,'madar.company');
        EXECUTE format('REVOKE ALL ON %I.%I FROM PUBLIC',pilot_schema,table_name);
    END LOOP;
    REVOKE ALL ON sales_purchase_order_check,sales_purchase_document_check FROM PUBLIC;
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT(company,id,supplier,product,qty,cancelled_at,expected_on,schedule_revision)
                       ON %I.purchase_orders TO %I',pilot_schema,login_name);
        EXECUTE format('GRANT SELECT(company,id,supplier,expected_on,schedule_revision)
                       ON %I.purchase_documents TO %I',pilot_schema,login_name);
        EXECUTE format('GRANT SELECT ON %I.purchase_order_receipts,%I.purchase_document_lines,
                       %I.sales_purchase_order_check,%I.sales_purchase_document_check TO %I',
                       pilot_schema,pilot_schema,pilot_schema,pilot_schema,login_name);
    END LOOP;
END;
$policies$;
