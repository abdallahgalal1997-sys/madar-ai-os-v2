CREATE TABLE notification_reads (
    company TEXT NOT NULL, user_id TEXT NOT NULL, event_id BIGINT NOT NULL,
    read_at TEXT NOT NULL,
    PRIMARY KEY(company,user_id,event_id),
    FOREIGN KEY(company,user_id) REFERENCES members(company,user_id),
    FOREIGN KEY(company,event_id) REFERENCES audit(company,id)
);

ALTER TABLE notification_reads ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON notification_reads FOR SELECT USING (
    company = (SELECT b.company FROM tenant_bindings b
                WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                  AND b.company = pg_catalog.current_setting('madar.company', true))
    AND user_id = pg_catalog.current_setting('madar.notification_user', true)
);
REVOKE ALL ON notification_reads FROM PUBLIC;

DO $grants$
DECLARE
    login_name name;
    pilot_schema text := current_schema();
BEGIN
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT ON %I.notification_reads TO %I',pilot_schema,login_name);
    END LOOP;
END;
$grants$;
