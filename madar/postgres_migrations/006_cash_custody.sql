CREATE TABLE cash_handovers (
    company TEXT NOT NULL, id TEXT NOT NULL, rep TEXT NOT NULL,
    amount BIGINT NOT NULL CHECK (amount BETWEEN 1 AND 10000000000000),
    status TEXT NOT NULL CHECK (status IN ('pending','approved','rejected')),
    created TIMESTAMPTZ NOT NULL, reviewed_by TEXT, reviewed_at TIMESTAMPTZ,
    source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id),
    FOREIGN KEY(company,rep) REFERENCES members(company,user_id),
    FOREIGN KEY(company,reviewed_by) REFERENCES members(company,user_id),
    CHECK((status='pending' AND reviewed_by IS NULL AND reviewed_at IS NULL)
       OR (status<>'pending' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL))
);
CREATE INDEX cash_handovers_rep ON cash_handovers(company,rep,status);

ALTER TABLE journal DROP CONSTRAINT journal_accounts_by_kind;
ALTER TABLE journal ADD CONSTRAINT journal_accounts_by_kind CHECK (
       (kind='invoice' AND debit='AR' AND credit='SALES')
    OR (kind='receipt' AND debit IN ('CASH','REP_CUSTODY') AND credit='AR')
    OR (kind='sale_return' AND debit='SALES_RETURNS' AND credit='AR')
    OR (kind='customer_refund' AND debit='AR' AND credit='CASH')
    OR (kind='handover' AND debit='CASH' AND credit='REP_CUSTODY')
);

CREATE VIEW sales_custody_check WITH (security_invoker=true) AS
    WITH movements AS (
        SELECT r.company,r.actor AS rep,j.amount AS collected,0::BIGINT AS delivered,0::BIGINT AS pending
        FROM receipts r JOIN journal j ON j.company=r.company AND j.kind='receipt' AND j.ref=r.id
        WHERE j.debit='REP_CUSTODY'
        UNION ALL
        SELECT h.company,h.rep,0,COALESCE(j.amount,0),CASE WHEN h.status='pending' THEN h.amount ELSE 0 END
        FROM cash_handovers h LEFT JOIN journal j ON j.company=h.company AND j.kind='handover' AND j.ref=h.id
    ), positions AS (
        SELECT company,rep,SUM(collected-delivered) AS custody,SUM(pending) AS pending
        FROM movements GROUP BY company,rep
    )
    SELECT m.company,m.user_id AS rep,COALESCE(p.custody,0) AS custody,COALESCE(p.pending,0) AS pending
    FROM members m LEFT JOIN positions p ON p.company=m.company AND p.rep=m.user_id WHERE m.role='rep';

ALTER TABLE cash_handovers ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON cash_handovers USING (
    company = (SELECT b.company FROM tenant_bindings b
                WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                  AND b.company = pg_catalog.current_setting('madar.company', true))
);

REVOKE ALL ON cash_handovers, sales_custody_check FROM PUBLIC;
DO $grants$
DECLARE
    login_name name;
    pilot_schema text := current_schema();
BEGIN
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT ON %I.cash_handovers, %I.sales_custody_check TO %I',
                       pilot_schema, pilot_schema, login_name);
    END LOOP;
END;
$grants$;
