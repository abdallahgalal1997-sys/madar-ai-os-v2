CREATE TABLE tenant_bindings (
    principal OID PRIMARY KEY,
    company TEXT NOT NULL REFERENCES companies(id)
);
ALTER TABLE tenant_bindings ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_binding ON tenant_bindings FOR SELECT USING (
    principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname = SESSION_USER)
);

DO $policies$
DECLARE
    pilot_schema text := current_schema();
    relation text;
    scope_column text;
    tenant_scope text;
BEGIN
    EXECUTE format('REVOKE ALL ON SCHEMA %I FROM PUBLIC', pilot_schema);
    EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA %I FROM PUBLIC', pilot_schema);
    EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA %I FROM PUBLIC', pilot_schema);
    FOREACH relation IN ARRAY ARRAY[
        'companies','members','flows','customers','products','inventory_openings',
        'product_reference_costs','orders','order_reference_costs','order_delivery_details',
        'moves','receipts','journal','audit'
    ]
    LOOP
        scope_column := CASE WHEN relation = 'companies' THEN 'id' ELSE 'company' END;
        tenant_scope := format(
            '%I = (SELECT b.company FROM %I.tenant_bindings b
                     WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname = SESSION_USER)
                       AND b.company = pg_catalog.current_setting(%L, true))',
            scope_column, pilot_schema, 'madar.company'
        );
        EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY', pilot_schema, relation);
        EXECUTE format('CREATE POLICY tenant_scope ON %I.%I USING (%s) WITH CHECK (%s)',
                       pilot_schema, relation, tenant_scope, tenant_scope);
    END LOOP;
END;
$policies$;

ALTER VIEW sales_account_entries SET (security_invoker = true);
ALTER VIEW sales_stock_check SET (security_invoker = true);
