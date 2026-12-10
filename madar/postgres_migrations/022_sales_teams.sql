CREATE TABLE sales_teams (
    company TEXT NOT NULL REFERENCES companies(id),
    id TEXT NOT NULL,
    name TEXT NOT NULL CHECK (length(btrim(name)) BETWEEN 1 AND 100),
    PRIMARY KEY(company,id)
);
-- Preserve SQLite NOCASE equivalence without folding non-ASCII characters.
CREATE UNIQUE INDEX sales_teams_company_name ON sales_teams
    (company, (translate(name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz') COLLATE "C"));

CREATE TABLE sales_team_members (
    company TEXT NOT NULL,
    rep TEXT NOT NULL,
    team TEXT NOT NULL,
    PRIMARY KEY(company,rep),
    FOREIGN KEY(company,rep) REFERENCES members(company,user_id),
    FOREIGN KEY(company,team) REFERENCES sales_teams(company,id)
);
CREATE INDEX sales_team_members_team ON sales_team_members(company,team);

CREATE TABLE order_sales_teams (
    company TEXT NOT NULL,
    order_id TEXT NOT NULL,
    team TEXT NOT NULL,
    PRIMARY KEY(company,order_id),
    FOREIGN KEY(company,order_id) REFERENCES orders(company,id),
    FOREIGN KEY(company,team) REFERENCES sales_teams(company,id)
);
CREATE INDEX order_sales_teams_team ON order_sales_teams(company,team);

CREATE VIEW sales_item_movements WITH (security_invoker=true) AS
    SELECT o.company,o.product,t.team,c.rep,a.created AS moved_at,
           o.qty AS sold,0::bigint AS returned,0::bigint AS sellable,0::bigint AS damaged
    FROM orders o JOIN customers c ON c.company=o.company AND c.id=o.customer
    JOIN moves m ON m.company=o.company AND m.order_id=o.id
    JOIN audit a ON a.id=(SELECT MIN(id) FROM audit WHERE company=o.company
                         AND action='invoice.posted' AND subject=o.id)
    LEFT JOIN order_sales_teams t ON t.company=o.company AND t.order_id=o.id
    UNION ALL
    SELECT o.company,o.product,t.team,c.rep,r.received_at,0,r.qty,r.sellable_qty,r.qty-r.sellable_qty
    FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
    JOIN customers c ON c.company=o.company AND c.id=o.customer
    LEFT JOIN order_sales_teams t ON t.company=o.company AND t.order_id=o.id
    WHERE r.status='received';

DO $teams$
DECLARE
    pilot_schema text := current_schema();
    relation text;
    login_name name;
BEGIN
    FOREACH relation IN ARRAY ARRAY['sales_teams','sales_team_members','order_sales_teams']
    LOOP
        EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY',pilot_schema,relation);
        EXECUTE format($policy$
            CREATE POLICY tenant_scope ON %I.%I USING (
                company = (SELECT b.company FROM %I.tenant_bindings b
                           WHERE b.principal = (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                             AND b.company = pg_catalog.current_setting('madar.company', true))
            )
        $policy$,pilot_schema,relation,pilot_schema);
    END LOOP;
    REVOKE ALL ON sales_teams,sales_team_members,order_sales_teams,sales_item_movements FROM PUBLIC;
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT ON %I.sales_teams,%I.sales_team_members,%I.order_sales_teams,%I.sales_item_movements TO %I',
                       pilot_schema,pilot_schema,pilot_schema,pilot_schema,login_name);
        EXECUTE format('GRANT SELECT(id) ON %I.audit TO %I',pilot_schema,login_name);
    END LOOP;
END;
$teams$;
