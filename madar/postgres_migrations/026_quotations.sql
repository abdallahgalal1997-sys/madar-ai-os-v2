CREATE TABLE quotations (
    company TEXT NOT NULL, id TEXT NOT NULL, number BIGINT NOT NULL CHECK (number>0),
    customer TEXT NOT NULL, product TEXT NOT NULL, actor TEXT NOT NULL,
    qty BIGINT NOT NULL CHECK (qty>0), unit_price BIGINT NOT NULL CHECK (unit_price>0),
    issued_date DATE NOT NULL, valid_until DATE,
    status TEXT NOT NULL CHECK (status IN ('issued','converted','void')), order_id TEXT,
    PRIMARY KEY(company,id), UNIQUE(company,number), UNIQUE(company,order_id),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id),
    FOREIGN KEY(company,product) REFERENCES products(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id),
    FOREIGN KEY(company,order_id) REFERENCES orders(company,id),
    CHECK ((status='converted') = (order_id IS NOT NULL))
);
CREATE INDEX quotations_customer ON quotations(company,customer,number);
ALTER TABLE quotations ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_scope ON quotations FOR SELECT USING (
    company = (SELECT b.company FROM tenant_bindings b
                WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                  AND b.company = pg_catalog.current_setting('madar.company', true))
);
REVOKE ALL ON quotations FROM PUBLIC;
DO $grants$
DECLARE
    login_name name;
    pilot_schema text := current_schema();
BEGIN
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT(company,id,number,customer,product,qty,unit_price,issued_date,valid_until,status,order_id)'
                       ' ON %I.quotations TO %I',pilot_schema,login_name);
    END LOOP;
END;
$grants$;
