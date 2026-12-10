CREATE TABLE suppliers (
    company TEXT NOT NULL REFERENCES companies(id),
    id TEXT NOT NULL,
    name TEXT NOT NULL CHECK(length(btrim(name)) BETWEEN 1 AND 120),
    phone TEXT NOT NULL CHECK(length(phone)<=50),
    PRIMARY KEY(company,id)
);
CREATE UNIQUE INDEX suppliers_company_name ON suppliers(
    company, (translate(name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz') COLLATE "C")
);

CREATE TABLE supplier_receipts (
    company TEXT NOT NULL, id TEXT NOT NULL, supplier TEXT NOT NULL, product TEXT NOT NULL, actor TEXT NOT NULL,
    qty BIGINT NOT NULL CHECK(qty>0),
    unit_cost BIGINT NOT NULL CHECK(unit_cost BETWEEN 0 AND 1000000000),
    supplier_ref TEXT NOT NULL CHECK(length(supplier_ref)<=120),
    created TIMESTAMPTZ NOT NULL, source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,supplier) REFERENCES suppliers(company,id),
    FOREIGN KEY(company,product) REFERENCES products(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE INDEX supplier_receipts_product ON supplier_receipts(company,product);
CREATE INDEX supplier_receipts_supplier ON supplier_receipts(company,supplier);

CREATE TABLE supplier_invoices (
    company TEXT NOT NULL, receipt TEXT NOT NULL, actor TEXT NOT NULL,
    amount BIGINT NOT NULL CHECK(amount BETWEEN 1 AND 10000000000000),
    invoice_ref TEXT NOT NULL CHECK(length(btrim(invoice_ref)) BETWEEN 1 AND 120),
    created TIMESTAMPTZ NOT NULL, source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,receipt),
    FOREIGN KEY(company,receipt) REFERENCES supplier_receipts(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);

CREATE TABLE supplier_invoice_receipts (
    company TEXT NOT NULL, receipt TEXT NOT NULL, invoice_receipt TEXT NOT NULL,
    PRIMARY KEY(company,receipt),
    FOREIGN KEY(company,receipt) REFERENCES supplier_receipts(company,id),
    FOREIGN KEY(company,invoice_receipt) REFERENCES supplier_invoices(company,receipt)
);
CREATE INDEX supplier_invoice_receipts_invoice ON supplier_invoice_receipts(company,invoice_receipt);

ALTER TABLE journal DROP CONSTRAINT journal_accounts_by_kind;
ALTER TABLE journal ADD CONSTRAINT journal_accounts_by_kind CHECK (
       (kind='invoice' AND debit='AR' AND credit='SALES')
    OR (kind='receipt' AND debit IN ('CASH','REP_CUSTODY') AND credit='AR')
    OR (kind='sale_return' AND debit='SALES_RETURNS' AND credit='AR')
    OR (kind='customer_refund' AND debit='AR' AND credit='CASH')
    OR (kind='handover' AND debit='CASH' AND credit='REP_CUSTODY')
    OR (kind='expense' AND debit='OPERATING_EXPENSE' AND credit IN ('CASH','REP_CUSTODY'))
    OR (kind='supplier_invoice' AND debit='PURCHASES_CLEARING' AND credit='AP')
);

CREATE VIEW sales_purchase_receipt_check WITH (security_invoker=true) AS
    SELECT r.company,r.id,r.supplier,r.product,r.qty,r.unit_cost,
           r.qty::numeric*r.unit_cost AS receipt_value,b.invoice_receipt
    FROM supplier_receipts r LEFT JOIN supplier_invoice_receipts b
      ON b.company=r.company AND b.receipt=r.id;

CREATE VIEW sales_supplier_invoice_check WITH (security_invoker=true) AS
    SELECT i.company,i.receipt,anchor.supplier,i.amount,j.amount AS posted_amount,
           j.credit AS posted_credit,COUNT(b.receipt) AS receipt_count,
           COALESCE(SUM(r.qty),0) AS qty,COALESCE(SUM(r.qty::numeric*r.unit_cost),0) AS receipt_value
    FROM supplier_invoices i
    JOIN supplier_receipts anchor ON anchor.company=i.company AND anchor.id=i.receipt
    LEFT JOIN supplier_invoice_receipts b ON b.company=i.company AND b.invoice_receipt=i.receipt
    LEFT JOIN supplier_receipts r ON r.company=b.company AND r.id=b.receipt
    LEFT JOIN journal j ON j.company=i.company AND j.kind='supplier_invoice' AND j.ref=i.receipt
    GROUP BY i.company,i.receipt,anchor.supplier,i.amount,j.amount,j.credit;

CREATE OR REPLACE VIEW sales_stock_check WITH (security_invoker=true) AS
    WITH sold AS (
        SELECT o.company,o.product,SUM(m.qty) AS qty
        FROM moves m JOIN orders o ON o.company=m.company AND o.id=m.order_id GROUP BY o.company,o.product
    ), returned AS (
        SELECT o.company,o.product,SUM(r.sellable_qty) AS qty
        FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id GROUP BY o.company,o.product
    ), purchased AS (
        SELECT company,product,SUM(qty) AS qty FROM supplier_receipts GROUP BY company,product
    ), pending AS (
        SELECT company,product,SUM(qty) AS qty FROM orders
        WHERE status='waiting' AND stage IN ('preparing','ready','shipped') GROUP BY company,product
    )
    SELECT p.company,p.id,o.quantity+COALESCE(s.qty,0)+COALESCE(t.qty,0)+COALESCE(v.qty,0) AS stock,
           COALESCE(r.qty,0) AS reserved
    FROM products p JOIN inventory_openings o ON o.company=p.company AND o.product=p.id
    LEFT JOIN sold s ON s.company=p.company AND s.product=p.id
    LEFT JOIN returned t ON t.company=p.company AND t.product=p.id
    LEFT JOIN purchased v ON v.company=p.company AND v.product=p.id
    LEFT JOIN pending r ON r.company=p.company AND r.product=p.id;

DO $policies$
DECLARE
    pilot_schema text := current_schema();
    target_table text;
    login_name name;
BEGIN
    FOREACH target_table IN ARRAY ARRAY['suppliers','supplier_receipts','supplier_invoices','supplier_invoice_receipts']
    LOOP
        EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',pilot_schema,target_table);
        EXECUTE format('CREATE POLICY tenant_scope ON %I.%I USING (company = (
            SELECT b.company FROM %I.tenant_bindings b
            WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
              AND b.company=pg_catalog.current_setting(%L,true)))',
            pilot_schema,target_table,pilot_schema,'madar.company');
        EXECUTE format('REVOKE ALL ON %I.%I FROM PUBLIC',pilot_schema,target_table);
    END LOOP;
    REVOKE ALL ON sales_purchase_receipt_check,sales_supplier_invoice_check FROM PUBLIC;
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT(company,id,name) ON %I.suppliers TO %I',pilot_schema,login_name);
        EXECUTE format('GRANT SELECT(company,id,supplier,product,qty,unit_cost,created) ON %I.supplier_receipts TO %I',
                       pilot_schema,login_name);
        EXECUTE format('GRANT SELECT(company,receipt,amount,created) ON %I.supplier_invoices TO %I',
                       pilot_schema,login_name);
        EXECUTE format('GRANT SELECT ON %I.supplier_invoice_receipts,%I.sales_purchase_receipt_check,
                       %I.sales_supplier_invoice_check TO %I',pilot_schema,pilot_schema,pilot_schema,login_name);
    END LOOP;
END;
$policies$;
