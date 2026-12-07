CREATE TABLE workflow_drafts (
    company TEXT PRIMARY KEY REFERENCES companies(id),
    id TEXT NOT NULL UNIQUE,
    base_version BIGINT NOT NULL,
    approval INTEGER NOT NULL CHECK (approval IN (0,1)),
    fulfillment INTEGER NOT NULL CHECK (fulfillment IN (0,1)),
    actor TEXT NOT NULL REFERENCES users(id),
    FOREIGN KEY (company,base_version) REFERENCES flows(company,version)
);

CREATE VIEW sales_order_workflow_check WITH (security_invoker=true) AS
    SELECT o.company,o.id,o.version,o.stage,f.approval,f.fulfillment,o.source_sequence
    FROM orders o
    JOIN flows f ON f.company=o.company AND f.version=o.version
    WHERE o.status='waiting' AND (o.stage IS NULL OR o.stage<>'cancelled');

ALTER TABLE workflow_drafts ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON workflow_drafts USING (
    company = (SELECT b.company FROM tenant_bindings b
                WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                  AND b.company = pg_catalog.current_setting('madar.company', true))
);
REVOKE ALL ON workflow_drafts,sales_order_workflow_check FROM PUBLIC;

DO $grants$
DECLARE
    login_name name;
    pilot_schema text := current_schema();
BEGIN
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT(company,id,base_version,approval,fulfillment) ON %I.workflow_drafts TO %I',
                       pilot_schema,login_name);
        EXECUTE format('GRANT SELECT ON %I.sales_order_workflow_check TO %I',pilot_schema,login_name);
    END LOOP;
END;
$grants$;
