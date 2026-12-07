CREATE TABLE company_account_names (
    company TEXT NOT NULL REFERENCES companies(id),
    account TEXT NOT NULL REFERENCES operating_accounts(code),
    display_name TEXT CHECK (display_name IS NULL OR length(btrim(display_name)) BETWEEN 1 AND 80),
    revision BIGINT NOT NULL CHECK (revision>0),
    PRIMARY KEY(company,account)
);

CREATE VIEW sales_ledger_journal WITH (security_invoker=true) AS
    SELECT j.company,j.source_sequence AS seq,j.ref,j.kind,j.debit,j.credit,j.amount,
           COALESCE(j.posted_at,a.posted_at,e.reviewed_at,h.reviewed_at,cr.created,
                    si.created,sp.created,sr.created,sf.created) AS posted_at,
           COALESCE(c.name,s.name) AS customer
    FROM journal j
    LEFT JOIN sales_account_entries a
           ON a.company=j.company AND a.source_sequence=j.source_sequence
    LEFT JOIN customers c ON c.company=a.company AND c.id=a.customer
    LEFT JOIN expenses e ON j.kind='expense' AND e.company=j.company AND e.id=j.ref
    LEFT JOIN cash_handovers h ON j.kind='handover' AND h.company=j.company AND h.id=j.ref
    LEFT JOIN cash_count_reviews cr ON j.kind IN ('cash_shortage','cash_surplus')
           AND cr.company=j.company AND cr.count_id=j.ref
    LEFT JOIN supplier_invoices si ON j.kind='supplier_invoice' AND si.company=j.company AND si.receipt=j.ref
    LEFT JOIN supplier_payments sp ON j.kind='supplier_payment' AND sp.company=j.company AND sp.id=j.ref
    LEFT JOIN supplier_returns sr ON j.kind='supplier_return' AND sr.company=j.company AND sr.id=j.ref
    LEFT JOIN supplier_refunds sf ON j.kind='supplier_refund' AND sf.company=j.company AND sf.id=j.ref
    LEFT JOIN supplier_receipts r ON r.company=j.company AND r.id=COALESCE(si.receipt,sr.receipt)
    LEFT JOIN suppliers s ON s.company=j.company AND s.id=COALESCE(r.supplier,sp.supplier,sf.supplier);

ALTER TABLE company_account_names ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON company_account_names USING (
    company = (SELECT b.company FROM tenant_bindings b
                WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                  AND b.company = pg_catalog.current_setting('madar.company', true))
);
REVOKE ALL ON company_account_names,sales_ledger_journal FROM PUBLIC;
DO $grants$
DECLARE
    login_name name;
    pilot_schema text := current_schema();
BEGIN
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT ON %I.company_account_names,%I.sales_ledger_journal TO %I',
                       pilot_schema,pilot_schema,login_name);
        EXECUTE format('GRANT SELECT(created) ON %I.cash_count_reviews TO %I',pilot_schema,login_name);
        EXECUTE format('GRANT SELECT(receipt,created) ON %I.supplier_returns TO %I',pilot_schema,login_name);
    END LOOP;
END;
$grants$;
