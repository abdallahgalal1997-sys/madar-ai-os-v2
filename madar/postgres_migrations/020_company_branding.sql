CREATE TABLE company_branding (
    company TEXT PRIMARY KEY REFERENCES companies(id),
    display_name TEXT NOT NULL CHECK (length(display_name)<=120),
    footer TEXT NOT NULL CHECK (length(footer)<=200),
    accent TEXT NOT NULL CHECK (accent IN ('teal','blue','slate')),
    logo_type TEXT CHECK (logo_type IN ('image/png','image/jpeg')),
    logo BYTEA CHECK (octet_length(logo) BETWEEN 1 AND 524288),
    revision BIGINT NOT NULL CHECK (revision>0),
    CHECK ((logo_type IS NULL) = (logo IS NULL))
);

ALTER TABLE company_branding ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON company_branding USING (
    company = (SELECT b.company FROM tenant_bindings b
                WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                  AND b.company = pg_catalog.current_setting('madar.company', true))
);
REVOKE ALL ON company_branding FROM PUBLIC;

DO $grants$
DECLARE
    login_name name;
    pilot_schema text := current_schema();
BEGIN
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT ON %I.company_branding TO %I',pilot_schema,login_name);
    END LOOP;
END;
$grants$;
