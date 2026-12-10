CREATE TABLE expense_categories (
    company TEXT NOT NULL REFERENCES companies(id), id TEXT NOT NULL,
    name TEXT NOT NULL CHECK(length(btrim(name)) BETWEEN 1 AND 100),
    parent TEXT, PRIMARY KEY(company,id),
    FOREIGN KEY(company,parent) REFERENCES expense_categories(company,id) DEFERRABLE INITIALLY DEFERRED
);
CREATE UNIQUE INDEX expense_category_siblings ON expense_categories(
    company, COALESCE(parent,''), (translate(name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz') COLLATE "C")
);
CREATE TABLE expenses (
    company TEXT NOT NULL, id TEXT NOT NULL, category TEXT NOT NULL, actor TEXT NOT NULL,
    source TEXT NOT NULL CHECK(source IN ('cash','custody')),
    amount BIGINT NOT NULL CHECK(amount BETWEEN 1 AND 10000000000000),
    note TEXT NOT NULL CHECK(length(btrim(note)) BETWEEN 1 AND 250),
    status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected')),
    created TIMESTAMPTZ NOT NULL, reviewed_by TEXT, reviewed_at TIMESTAMPTZ,
    source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,category) REFERENCES expense_categories(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id),
    FOREIGN KEY(company,reviewed_by) REFERENCES members(company,user_id),
    CHECK((status='pending' AND reviewed_by IS NULL AND reviewed_at IS NULL)
       OR (status<>'pending' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)),
    CHECK(source='custody' OR status='approved')
);
CREATE INDEX expenses_actor ON expenses(company,actor,source,status);

ALTER TABLE journal DROP CONSTRAINT journal_accounts_by_kind;
ALTER TABLE journal ADD CONSTRAINT journal_accounts_by_kind CHECK (
       (kind='invoice' AND debit='AR' AND credit='SALES')
    OR (kind='receipt' AND debit IN ('CASH','REP_CUSTODY') AND credit='AR')
    OR (kind='sale_return' AND debit='SALES_RETURNS' AND credit='AR')
    OR (kind='customer_refund' AND debit='AR' AND credit='CASH')
    OR (kind='handover' AND debit='CASH' AND credit='REP_CUSTODY')
    OR (kind='expense' AND debit='OPERATING_EXPENSE' AND credit IN ('CASH','REP_CUSTODY'))
);

CREATE OR REPLACE VIEW sales_custody_check WITH (security_invoker=true) AS
    WITH movements AS (
        SELECT r.company,r.actor AS rep,j.amount AS collected,0::BIGINT AS spent,0::BIGINT AS pending
        FROM receipts r JOIN journal j ON j.company=r.company AND j.kind='receipt' AND j.ref=r.id
        WHERE j.debit='REP_CUSTODY'
        UNION ALL
        SELECT h.company,h.rep,0,COALESCE(j.amount,0),CASE WHEN h.status='pending' THEN h.amount ELSE 0 END
        FROM cash_handovers h LEFT JOIN journal j ON j.company=h.company AND j.kind='handover' AND j.ref=h.id
        UNION ALL
        SELECT e.company,e.actor,0,COALESCE(j.amount,0),CASE WHEN e.status='pending' THEN e.amount ELSE 0 END
        FROM expenses e LEFT JOIN journal j ON j.company=e.company AND j.kind='expense' AND j.ref=e.id
        WHERE e.source='custody'
    ), positions AS (
        SELECT company,rep,SUM(collected-spent) AS custody,SUM(pending) AS pending
        FROM movements GROUP BY company,rep
    )
    SELECT m.company,m.user_id AS rep,COALESCE(p.custody,0) AS custody,COALESCE(p.pending,0) AS pending
    FROM members m LEFT JOIN positions p ON p.company=m.company AND p.rep=m.user_id WHERE m.role='rep';

ALTER TABLE expenses ENABLE ROW LEVEL SECURITY;
ALTER TABLE expense_categories ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON expenses USING (
    company = (SELECT b.company FROM tenant_bindings b
                WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                  AND b.company = pg_catalog.current_setting('madar.company', true))
);
CREATE POLICY tenant_scope ON expense_categories USING (
    company = (SELECT b.company FROM tenant_bindings b
                WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                  AND b.company = pg_catalog.current_setting('madar.company', true))
);

REVOKE ALL ON expenses, expense_categories FROM PUBLIC;
DO $grants$
DECLARE
    login_name name;
    pilot_schema text := current_schema();
BEGIN
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT (company,id,category,actor,source,amount,status,created,reviewed_by,reviewed_at)
                        ON %I.expenses TO %I', pilot_schema, login_name);
        EXECUTE format('GRANT SELECT ON %I.expense_categories TO %I', pilot_schema, login_name);
    END LOOP;
END;
$grants$;
