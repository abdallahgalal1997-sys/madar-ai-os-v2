CREATE TABLE customer_contacts (
    company TEXT NOT NULL,
    customer TEXT NOT NULL,
    phone TEXT NOT NULL CHECK (length(phone)<=16),
    address TEXT NOT NULL CHECK (length(address)<=250),
    revision BIGINT NOT NULL CHECK (revision>0),
    PRIMARY KEY(company,customer),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id)
);

ALTER TABLE customer_contacts ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON customer_contacts FOR SELECT USING (
    company = (SELECT b.company FROM tenant_bindings b
                WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                  AND b.company = pg_catalog.current_setting('madar.company', true))
    AND customer = pg_catalog.current_setting('madar.contact_customer', true)
);
REVOKE ALL ON customer_contacts FROM PUBLIC;

DO $grants$
DECLARE
    login_name name;
    pilot_schema text := current_schema();
BEGIN
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT ON %I.customer_contacts TO %I',pilot_schema,login_name);
    END LOOP;
END;
$grants$;
