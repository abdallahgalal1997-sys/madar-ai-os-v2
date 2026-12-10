CREATE TABLE weekly_plans (
    company TEXT NOT NULL, id TEXT NOT NULL, rep TEXT NOT NULL, week DATE NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('draft','submitted','approved')),
    review_note TEXT,
    PRIMARY KEY(company,id), UNIQUE(company,rep,week),
    FOREIGN KEY(company,rep) REFERENCES members(company,user_id)
);

CREATE TABLE plan_items (
    company TEXT NOT NULL, id TEXT NOT NULL, plan TEXT NOT NULL, customer TEXT NOT NULL,
    visit_date DATE NOT NULL,
    PRIMARY KEY(company,id), UNIQUE(company,plan,customer,visit_date),
    FOREIGN KEY(company,plan) REFERENCES weekly_plans(company,id),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id)
);

CREATE TABLE visits (
    company TEXT NOT NULL, id TEXT NOT NULL, rep TEXT NOT NULL, customer TEXT NOT NULL,
    plan_item TEXT, notes TEXT NOT NULL CHECK (length(notes)<=250), visit_date DATE NOT NULL,
    created TIMESTAMPTZ NOT NULL, source_sequence BIGINT NOT NULL UNIQUE,
    PRIMARY KEY(company,id), UNIQUE(company,plan_item),
    FOREIGN KEY(company,rep) REFERENCES members(company,user_id),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id),
    FOREIGN KEY(company,plan_item) REFERENCES plan_items(company,id)
);
CREATE INDEX field_visits_date ON visits(company,visit_date,rep,customer);

CREATE TABLE followup_policies (
    company TEXT PRIMARY KEY REFERENCES companies(id),
    enabled INTEGER NOT NULL CHECK (enabled IN (0,1))
);

CREATE TABLE customer_followups (
    company TEXT NOT NULL, id TEXT NOT NULL, customer TEXT NOT NULL, actor TEXT NOT NULL,
    due_date DATE NOT NULL, reason TEXT NOT NULL CHECK (reason IN ('general','collection','visit')),
    note TEXT NOT NULL CHECK (length(btrim(note)) BETWEEN 1 AND 250),
    source TEXT NOT NULL CHECK (source IN ('manual','missed_visit')),
    plan_item TEXT, created TIMESTAMPTZ NOT NULL, completed_at TIMESTAMPTZ, completed_by TEXT,
    outcome TEXT,
    PRIMARY KEY(company,id), UNIQUE(company,plan_item),
    FOREIGN KEY(company,customer) REFERENCES customers(company,id),
    FOREIGN KEY(company,actor) REFERENCES members(company,user_id),
    FOREIGN KEY(company,completed_by) REFERENCES members(company,user_id),
    FOREIGN KEY(company,plan_item) REFERENCES plan_items(company,id),
    CHECK ((source='missed_visit') = (plan_item IS NOT NULL)),
    CHECK ((completed_at IS NULL AND completed_by IS NULL AND outcome IS NULL)
        OR (completed_at IS NOT NULL AND completed_by IS NOT NULL AND outcome IS NOT NULL
            AND length(btrim(outcome)) BETWEEN 1 AND 250))
);
CREATE INDEX customer_followups_scope ON customer_followups(company,customer,completed_at,due_date);

CREATE VIEW sales_missed_followup_candidates WITH (security_invoker=true) AS
    SELECT i.company,i.id,i.customer,c.name AS customer_name,i.visit_date,CASE WHEN i.visit_date<DATE '9999-12-31' THEN i.visit_date+1 END AS due_date,
           p.rep AS plan_rep,c.rep AS customer_rep
    FROM plan_items i JOIN weekly_plans p ON p.company=i.company AND p.id=i.plan
    JOIN customers c ON c.company=i.company AND c.id=i.customer
    WHERE p.status='approved'
      AND NOT EXISTS (SELECT 1 FROM customer_followups f WHERE f.company=i.company AND f.plan_item=i.id)
      AND NOT EXISTS (SELECT 1 FROM visits v WHERE v.company=i.company AND v.rep=p.rep
                        AND v.customer=i.customer AND v.visit_date=i.visit_date);

DO $fieldwork$
DECLARE
    pilot_schema text := current_schema();
    relation text;
    login_name name;
BEGIN
    FOREACH relation IN ARRAY ARRAY['weekly_plans','plan_items','visits','followup_policies','customer_followups']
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
    REVOKE ALL ON weekly_plans,plan_items,visits,followup_policies,customer_followups,sales_missed_followup_candidates
        FROM PUBLIC;
    FOR login_name IN SELECT r.rolname FROM tenant_bindings b JOIN pg_catalog.pg_roles r ON r.oid=b.principal
    LOOP
        EXECUTE format('GRANT SELECT ON %I.weekly_plans,%I.plan_items,%I.visits,%I.followup_policies,'
                       '%I.customer_followups,%I.sales_missed_followup_candidates TO %I',
                       pilot_schema,pilot_schema,pilot_schema,pilot_schema,pilot_schema,pilot_schema,login_name);
    END LOOP;
END;
$fieldwork$;
