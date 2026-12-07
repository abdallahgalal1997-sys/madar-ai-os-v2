CREATE TABLE supplier_returns (
    company TEXT NOT NULL, id TEXT NOT NULL, receipt TEXT NOT NULL, actor TEXT NOT NULL,
    qty BIGINT NOT NULL CHECK(qty>0),
    amount BIGINT NOT NULL CHECK(amount BETWEEN 1 AND 10000000000000),
    credit_ref TEXT NOT NULL CHECK(length(btrim(credit_ref)) BETWEEN 1 AND 120),
    created TIMESTAMPTZ NOT NULL, source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,receipt) REFERENCES supplier_invoice_receipts(company,receipt),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE INDEX supplier_returns_receipt ON supplier_returns(company,receipt);

CREATE TABLE unbilled_supplier_returns (
    company TEXT NOT NULL, id TEXT NOT NULL, receipt TEXT NOT NULL, actor TEXT NOT NULL,
    qty BIGINT NOT NULL CHECK(qty>0),
    reason TEXT NOT NULL CHECK(length(btrim(reason)) BETWEEN 1 AND 250),
    created TIMESTAMPTZ NOT NULL, source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,receipt) REFERENCES supplier_receipts(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id)
);
CREATE INDEX unbilled_supplier_returns_receipt ON unbilled_supplier_returns(company,receipt);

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
    OR (kind='supplier_return' AND debit='AP' AND credit='PURCHASES_CLEARING')
);

CREATE VIEW sales_supplier_return_check WITH (security_invoker=true) AS
    SELECT t.company,t.id,t.receipt,r.supplier,r.product,'billed'::text AS state,t.qty,
           t.amount,j.amount AS posted_amount,b.invoice_receipt
    FROM supplier_returns t
    JOIN supplier_receipts r ON r.company=t.company AND r.id=t.receipt
    JOIN supplier_invoice_receipts b ON b.company=t.company AND b.receipt=t.receipt
    LEFT JOIN journal j ON j.company=t.company AND j.kind='supplier_return' AND j.ref=t.id
    UNION ALL
    SELECT t.company,t.id,t.receipt,r.supplier,r.product,'unbilled',t.qty,
           NULL::bigint,NULL::bigint,NULL::text
    FROM unbilled_supplier_returns t JOIN supplier_receipts r ON r.company=t.company AND r.id=t.receipt;

CREATE OR REPLACE VIEW sales_purchase_receipt_check WITH (security_invoker=true) AS
    WITH returned AS (
        SELECT company,receipt,SUM(qty) FILTER (WHERE state='unbilled') AS unbilled,
               SUM(qty) FILTER (WHERE state='billed') AS billed
        FROM sales_supplier_return_check GROUP BY company,receipt
    )
    SELECT r.company,r.id,r.supplier,r.product,r.qty,r.unit_cost,
           r.qty::numeric*r.unit_cost AS receipt_value,b.invoice_receipt,
           COALESCE(t.unbilled,0) AS unbilled_returned,COALESCE(t.billed,0) AS billed_returned,
           r.qty-COALESCE(t.unbilled,0) AS invoiceable_qty,
           r.qty-COALESCE(t.unbilled,0)-COALESCE(t.billed,0) AS remaining_qty
    FROM supplier_receipts r
    LEFT JOIN supplier_invoice_receipts b ON b.company=r.company AND b.receipt=r.id
    LEFT JOIN returned t ON t.company=r.company AND t.receipt=r.id;

CREATE OR REPLACE VIEW sales_supplier_invoice_check WITH (security_invoker=true) AS
    SELECT i.company,i.receipt,anchor.supplier,i.amount,j.amount AS posted_amount,
           j.credit AS posted_credit,COUNT(b.receipt) AS receipt_count,
           COALESCE(SUM(r.invoiceable_qty),0) AS qty,COALESCE(SUM(r.invoiceable_qty*r.unit_cost),0) AS receipt_value
    FROM supplier_invoices i
    JOIN supplier_receipts anchor ON anchor.company=i.company AND anchor.id=i.receipt
    LEFT JOIN supplier_invoice_receipts b ON b.company=i.company AND b.invoice_receipt=i.receipt
    LEFT JOIN sales_purchase_receipt_check r ON r.company=b.company AND r.id=b.receipt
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
        SELECT company,product,SUM(remaining_qty) AS qty FROM sales_purchase_receipt_check GROUP BY company,product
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

CREATE OR REPLACE VIEW sales_supplier_payment_check WITH (security_invoker=true) AS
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
        UNION ALL
        SELECT t.company,t.supplier,j.source_sequence,-j.amount
        FROM sales_supplier_return_check t JOIN journal j
          ON j.company=t.company AND j.kind='supplier_return' AND j.ref=t.id WHERE t.state='billed'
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

DO $policies$
DECLARE
    pilot_schema text := current_schema();
    target_table text;
    login_name name;
BEGIN
    FOREACH target_table IN ARRAY ARRAY['supplier_returns','unbilled_supplier_returns']
    LOOP
        EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',pilot_schema,target_table);
        EXECUTE format('CREATE POLICY tenant_scope ON %I.%I USING (company = (
            SELECT b.company FROM %I.tenant_bindings b
            WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
              AND b.company=pg_catalog.current_setting(%L,true)))',
            pilot_schema,target_table,pilot_schema,'madar.company');
        EXECUTE format('REVOKE ALL ON %I.%I FROM PUBLIC',pilot_schema,target_table);
    END LOOP;
    REVOKE ALL ON sales_supplier_return_check FROM PUBLIC;
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT(company,id,receipt,qty,amount) ON %I.supplier_returns TO %I',
                       pilot_schema,login_name);
        EXECUTE format('GRANT SELECT(company,id,receipt,qty) ON %I.unbilled_supplier_returns TO %I',
                       pilot_schema,login_name);
        EXECUTE format('GRANT SELECT ON %I.sales_supplier_return_check TO %I',pilot_schema,login_name);
    END LOOP;
END;
$policies$;
