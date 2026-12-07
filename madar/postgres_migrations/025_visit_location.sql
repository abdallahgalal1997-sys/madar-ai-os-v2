CREATE TABLE visit_location_policies (
    company TEXT PRIMARY KEY REFERENCES companies(id),
    required INTEGER NOT NULL CHECK(required IN (0,1))
);
CREATE TABLE customer_visit_sites (
    company TEXT NOT NULL, customer TEXT NOT NULL, first_visit TEXT NOT NULL,
    latitude DOUBLE PRECISION NOT NULL CHECK(latitude BETWEEN -90 AND 90),
    longitude DOUBLE PRECISION NOT NULL CHECK(longitude BETWEEN -180 AND 180),
    PRIMARY KEY(company,customer),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id),
    FOREIGN KEY(company,first_visit) REFERENCES visits(company,id)
);
CREATE TABLE visit_location_checks (
    company TEXT NOT NULL, visit TEXT NOT NULL,
    distance DOUBLE PRECISION NOT NULL CHECK(distance BETWEEN 0 AND 100),
    accuracy DOUBLE PRECISION NOT NULL CHECK(accuracy>0 AND accuracy<=50),
    PRIMARY KEY(company,visit),
    FOREIGN KEY(company,visit) REFERENCES visits(company,id)
);

DO $location$
DECLARE
    pilot_schema text := current_schema();
    relation text;
    login_name name;
BEGIN
    FOREACH relation IN ARRAY ARRAY['visit_location_policies','customer_visit_sites','visit_location_checks']
    LOOP
        EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',pilot_schema,relation);
        EXECUTE format($policy$
            CREATE POLICY tenant_scope ON %I.%I FOR SELECT USING (
                company = (SELECT b.company FROM %I.tenant_bindings b
                           WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                             AND b.company = pg_catalog.current_setting('madar.company', true))
            )
        $policy$,pilot_schema,relation,pilot_schema);
    END LOOP;
    REVOKE ALL ON visit_location_policies,customer_visit_sites,visit_location_checks FROM PUBLIC;
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT ON %I.visit_location_policies TO %I',pilot_schema,login_name);
        EXECUTE format('GRANT SELECT(company,visit,distance) ON %I.visit_location_checks TO %I',pilot_schema,login_name);
    END LOOP;
END;
$location$;
